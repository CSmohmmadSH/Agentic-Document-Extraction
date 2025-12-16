import io
import json
import os
import re
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from flask import (
    Flask,
    abort,
    render_template,
    request,
    send_file,
)
from PIL import Image
import requests

# ------------------------------------------------------
# Config & globals
# ------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
RESULTS_DIR = BASE_DIR / "results"
RESULTS_DIR.mkdir(exist_ok=True)

# Load env vars from .env (LandingAI key)
load_dotenv(BASE_DIR / ".env")  # reads .env and puts values into os.environ

API_URL = "https://api.va.landing.ai/v1/ade/parse"
API_KEY = os.environ.get("LANDINGAI_API_KEY")
HEADERS = {"Authorization": f"Bearer {API_KEY}"} if API_KEY else None

app = Flask(__name__)

# Very simple in-memory storage (for demo)
JOBS: list[dict] = []
SETTINGS = {
    "keep_figs_tables_only": True,
    "auto_save_results": True,
}


# ------------------------------------------------------
# Helper functions (adapted from PDFcode.py)
# ------------------------------------------------------
def safe_get_page(c: dict):
    try:
        pg = c.get("grounding", {}).get("page", None)
        return pg if isinstance(pg, int) else None
    except Exception:
        return None


def guess_title(c: dict):
    text = (c.get("markdown") or "").strip()
    first_line = text.splitlines()[0].strip() if text else ""

    if c.get("type") == "table" and ("Table" in first_line or "table" in first_line):
        return first_line

    m = re.search(r"Title\s*:\s*\"?(.+?)\"?\s*(?:\n|$)", text, flags=re.IGNORECASE)
    if m:
        return m.group(1).strip()

    m2 = re.search(r"(Figure\s+[0-9]+(?:\.[0-9]+)?\s+[^\n]+)", text, flags=re.IGNORECASE)
    if m2:
        return m2.group(1).strip()

    kind = c.get("type", "chunk").title()
    return f"{kind} {c.get('id','')}"


def html_table_to_markdown(html: str) -> str | None:
    if not isinstance(html, str) or "<table" not in html.lower():
        return None
    try:
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(html, "html.parser")
        table = soup.find("table")
        if not table:
            return None

        headers = []
        thead = table.find("thead")
        if thead:
            hdr_trs = thead.find_all("tr")
        else:
            hdr_trs = table.find_all("tr", limit=1)

        for tr in hdr_trs:
            ths = [th.get_text(strip=True) for th in tr.find_all(["th"])]
            if ths:
                headers = ths
                break

        rows = []
        for tr in table.find_all("tr"):
            cells = tr.find_all(["td", "th"])
            if not cells:
                continue
            row = [c.get_text(strip=True) for c in cells]
            if headers and row == headers:
                continue
            rows.append(row)

        if not headers and rows:
            headers = [f"Col {i + 1}" for i in range(len(rows[0]))]

        n = len(headers)
        norm_rows = [r[:n] + [""] * (n - len(r)) for r in rows]

        md = []
        md.append("| " + " | ".join(headers) + " |")
        md.append("| " + " | ".join(["---"] * len(headers)) + " |")
        for r in norm_rows:
            md.append("| " + " | ".join(r) + " |")
        return "\n".join(md)
    except Exception:
        return "```html\n" + html.strip() + "\n```"


def build_markdown_report(chunks):
    """Build a concise Markdown report for figures/tables."""
    parts = ["# العناصر المستخرجة (جداول / صور)\n"]
    for c in chunks:
        kind = c.get("type", "chunk").title()
        page = safe_get_page(c)
        title = guess_title(c)
        text = (c.get("markdown") or "").strip()

        header = f"## {kind}: {title}"
        meta = []
        if page is not None:
            meta.append(f"**الصفحة:** {page}")
        meta.append(f"**رقم المقطع:** `{c.get('id','')}`")
        meta_line = " | ".join(meta)

        parts.append(header)
        parts.append(meta_line)

        if c.get("type") == "table":
            if "<table" in text.lower():
                md_table = html_table_to_markdown(text)
                parts.append(md_table or text)
            else:
                parts.append("```text\n" + text + "\n```")
        else:
            parts.append(text)

        parts.append("\n---\n")

    return "\n".join(parts).strip() + "\n"


def clean_markdown_for_display(md: str) -> str:
    """
    Make the full-page markdown nicer for display in the UI:
    - remove <a id='...'></a> anchors
    - unwrap <:: ... ::> blocks to keep only the inner text
    """
    if not md:
        return ""

    # Remove anchor tags completely
    md = re.sub(r"<a id='[^']*'></a>\s*", "", md)

    # Replace <:: ... ::> with the inner text
    md = re.sub(r"<::(.*?)::>", r"\1", md, flags=re.DOTALL)

    return md.strip()


def image_to_pdf_bytes(file_storage) -> bytes:
    img = Image.open(file_storage.stream)
    if img.mode in ("RGBA", "P"):
        img = img.convert("RGB")
    pdf_bytes = io.BytesIO()
    img.save(pdf_bytes, format="PDF")
    pdf_bytes.seek(0)
    return pdf_bytes.getvalue()


def call_dpt_with_pdf(pdf_bytes: bytes, filename: str) -> dict:
    if HEADERS is None or not API_KEY:
        raise RuntimeError(
            "لم يتم العثور على مفتاح LandingAI في المتغير LANDINGAI_API_KEY داخل .env"
        )

    files = {
        "document": (filename, pdf_bytes, "application/pdf"),
    }
    
    # -----------------------------------------------------------
    # UPDATE: Set model to 'dpt-2-latest' for the new DPT-2 engine
    # -----------------------------------------------------------
    data_payload = {
        "model": "dpt-2-latest" 
    }

    resp = requests.post(
        API_URL,
        files=files,
        data=data_payload,  # Changed from empty dict to include model
        headers=HEADERS,
        timeout=120,
    )
    resp.raise_for_status()
    return resp.json()


def process_uploaded_file(file_storage):
    """Main pipeline for one uploaded file (PDF or image)."""
    suffix = Path(file_storage.filename).suffix.lower()
    is_pdf = suffix == ".pdf"

    if is_pdf:
        pdf_bytes = file_storage.read()
        pdf_name = file_storage.filename
        source_type = "PDF"
    else:
        pdf_bytes = image_to_pdf_bytes(file_storage)
        pdf_name = Path(file_storage.filename).stem + ".pdf"
        source_type = "صورة → PDF"

    # Call ADE Parse
    data = call_dpt_with_pdf(pdf_bytes, pdf_name)

    # 1) Full-page markdown exactly like you see in JSON
    splits = data.get("splits") or []
    if splits and isinstance(splits, list):
        full_markdown_raw = splits[0].get("markdown") or ""
    else:
        full_markdown_raw = data.get("markdown") or ""

    full_markdown_clean = clean_markdown_for_display(full_markdown_raw)

    # 2) Chunk-level info (for figures/tables / etc.)
    chunks = data.get("chunks", []) or []
    if SETTINGS["keep_figs_tables_only"]:
        keep_types = {"figure", "table"}
        filtered = [
            {
                "id": c.get("id"),
                "type": c.get("type"),
                "markdown": c.get("markdown"),
                "grounding": c.get("grounding"),
                "page": safe_get_page(c),
            }
            for c in chunks
            if c.get("type") in keep_types
        ]
    else:
        filtered = [
            {
                "id": c.get("id"),
                "type": c.get("type"),
                "markdown": c.get("markdown"),
                "grounding": c.get("grounding"),
                "page": safe_get_page(c),
            }
            for c in chunks
        ]

    # 3) Reports
    md_report = build_markdown_report(filtered)
    texts_only = [
        (c.get("markdown") or "").strip()
        for c in filtered
        if c.get("markdown")
    ]
    sep = "\n\n" + ("-" * 80) + "\n\n"
    text_blob = "\n\n" + sep.join(texts_only)

    # 4) Job object
    job_id = len(JOBS) + 1
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    job = {
        "id": job_id,
        "filename": file_storage.filename,
        "internal_pdf_name": pdf_name,
        "source_type": source_type,
        "uploaded_at": timestamp,
        "num_chunks": len(chunks),
        "kept_chunks": len(filtered),
        "raw": data,
        "filtered": filtered,
        "md_report": md_report,
        "text_blob": text_blob,
        # full-page markdown:
        "full_markdown": full_markdown_clean,   # for UI
        "full_markdown_raw": full_markdown_raw  # as returned by API
    }

    # 5) Optional saving to disk
    if SETTINGS["auto_save_results"]:
        safe_ts = timestamp.replace(":", "-").replace(" ", "_")
        base_name = f"{safe_ts}_{job_id}"

        # full raw JSON
        (RESULTS_DIR / f"{base_name}_raw.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        # filtered JSON (figures/tables)
        payload = {
            "metadata": data.get("metadata", {}),
            "total_chunks": len(chunks),
            "kept_count": len(filtered),
            "chunks": filtered,
        }
        (RESULTS_DIR / f"{base_name}_filtered.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        # markdown report for figures/tables
        (RESULTS_DIR / f"{base_name}_report.md").write_text(
            md_report,
            encoding="utf-8",
        )

    return job


# ------------------------------------------------------
# Routes
# ------------------------------------------------------
@app.route("/", methods=["GET", "POST"])
def index():
    message = None
    error = None

    if request.method == "POST":
        form_name = request.form.get("form_name")

        # Upload form
        if form_name == "upload":
            file = request.files.get("document")
            if not file or file.filename == "":
                error = "الرجاء اختيار ملف."
            else:
                try:
                    job = process_uploaded_file(file)
                    JOBS.append(job)
                    message = "تمت المعالجة بنجاح."
                except Exception as exc:
                    error = f"حدث خطأ أثناء المعالجة: {exc}"

        # Settings form
        elif form_name == "settings":
            SETTINGS["keep_figs_tables_only"] = bool(
                request.form.get("keep_figs_tables_only")
            )
            SETTINGS["auto_save_results"] = bool(
                request.form.get("auto_save_results")
            )
            message = "تم حفظ الإعدادات."

    current_job = JOBS[-1] if JOBS else None

    return render_template(
        "index.html",
        jobs=JOBS,
        current_job=current_job,
        settings=SETTINGS,
        message=message,
        error=error,
        api_missing=(HEADERS is None or not API_KEY),
    )


@app.route("/download/<int:job_id>/<kind>")
def download(job_id, kind):
    job = next((j for j in JOBS if j["id"] == job_id), None)
    if not job:
        abort(404)

    if kind == "full_json":
        data = json.dumps(job["raw"], ensure_ascii=False, indent=2).encode("utf-8")
        filename = "ade_full_response.json"
        mimetype = "application/json"

    elif kind == "fig_json":
        payload = {
            "metadata": job["raw"].get("metadata", {}),
            "total_chunks": job["num_chunks"],
            "kept_count": job["kept_chunks"],
            "chunks": job["filtered"],
        }
        data = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        filename = "ade_figures_tables.json"
        mimetype = "application/json"

    elif kind == "text":
        data = job["text_blob"].encode("utf-8")
        filename = "ade_figures_tables.txt"
        mimetype = "text/plain"

    elif kind == "markdown":
        # figures/tables markdown report (same as before)
        data = job["md_report"].encode("utf-8")
        filename = "ade_figures_tables.md"
        mimetype = "text/markdown"

    elif kind == "full_markdown":
        # optional: download the cleaned full-page markdown
        data = job["full_markdown"].encode("utf-8")
        filename = "ade_full_markdown_clean.md"
        mimetype = "text/markdown"

    else:
        abort(400)

    return send_file(
        io.BytesIO(data),
        as_attachment=True,
        download_name=filename,
        mimetype=mimetype,
    )


if __name__ == "__main__":
    # Run local dev server
    app.run(debug=True)