# import json
# import re
# import requests
# from pathlib import Path
#
# # --- Config ---
# # Resolve project root (one level up from this script: .../Agentic Document Extraction)
# BASE_DIR = Path(__file__).resolve().parents[1]
# PDFS_DIR = BASE_DIR / "pdfs"
#
# # Ask user for PDF file path
# print("=" * 60)
# print("PDF Document Extraction Tool")
# print("=" * 60)
# pdf_input = input("Enter the path to your PDF file: ").strip()
#
# # Remove quotes if user wrapped path in quotes
# pdf_input = pdf_input.strip('"').strip("'")
#
# # Convert to Path object
# pdf_path = Path(pdf_input)
#
# # If relative path provided, resolve it relative to PDFS_DIR
# if not pdf_path.is_absolute():
#     pdf_path = PDFS_DIR / pdf_path
#
# api_url = "https://api.va.landing.ai/v1/tools/agentic-document-analysis"
# # Save outputs to project root for consistency
# out_all = BASE_DIR / "PDFresponse.json"
# out_fig_tab = BASE_DIR / "PDFresponse_figures_tables.json"
# out_fig_tab_txt = BASE_DIR / "PDFresponse_figures_tables.txt"
# out_fig_tab_md = BASE_DIR / "PDFresponse_figures_tables.md"
#
# # TIP: store API key in env var instead of hardcoding (shown as-is for parity with your snippet)
# headers = {"Authorization": "Basic cHQ3a2xyMG05Y3o0dXdkaXJwYWYyOks4T1JqWnlYekFmbTAxTkhVcVpNbEhPbHBoNTRKTGVT"}
#
# # --- Helpers ---
# def safe_get_page(c):
#     try:
#         return c.get("grounding", [{}])[0].get("box", None) is not None and c["grounding"][0].get("page")
#     except Exception:
#         return None
#
# def guess_title(c):
#     """Heuristic title extraction for nicer Markdown headings."""
#     text = (c.get("text") or "").strip()
#     # If the first line looks like a title (common for tables)
#     first_line = text.splitlines()[0].strip() if text else ""
#     if c.get("chunk_type") == "table" and ("Table" in first_line or "table" in first_line):
#         return first_line
#
#     # Look for Title: "..."
#     m = re.search(r'Title\s*:\s*"?(.+?)"?\s*(?:\n|$)', text, flags=re.IGNORECASE)
#     if m:
#         return m.group(1).strip()
#
#     # Otherwise try to grab something that looks like "Figure X.Y ...."
#     m2 = re.search(r'(Figure\s+[0-9]+(?:\.[0-9]+)?\s+[^\n]+)', text, flags=re.IGNORECASE)
#     if m2:
#         return m2.group(1).strip()
#
#     # Fallback
#     kind = c.get("chunk_type", "chunk").title()
#     return f"{kind} {c.get('chunk_id','')}"
#
# def html_table_to_markdown(html: str) -> str:
#     """
#     Convert an HTML <table> to GitHub-flavored Markdown.
#     Uses BeautifulSoup if available; falls back to fenced code if not.
#     """
#     if "<table" not in html.lower():
#         return None
#     try:
#         from bs4 import BeautifulSoup  # optional dependency
#         soup = BeautifulSoup(html, "html.parser")
#         table = soup.find("table")
#         if not table:
#             return None
#
#         # Extract header rows (thead or first tr with th)
#         headers = []
#         thead = table.find("thead")
#         if thead:
#             hdr_trs = thead.find_all("tr")
#         else:
#             hdr_trs = table.find_all("tr", limit=1)
#
#         # Find header cells
#         for tr in hdr_trs:
#             ths = [th.get_text(strip=True) for th in tr.find_all(["th"])]
#             if ths:
#                 headers = ths
#                 break
#
#         # Rows
#         rows = []
#         for tr in table.find_all("tr"):
#             cells = tr.find_all(["td", "th"])
#             if not cells:
#                 continue
#             row = [c.get_text(strip=True) for c in cells]
#             # Skip header duplication
#             if headers and row == headers:
#                 continue
#             rows.append(row)
#
#         # If no headers, synthesize from first row length
#         if not headers and rows:
#             headers = [f"Col {i+1}" for i in range(len(rows[0]))]
#
#         # Normalize row lengths to headers
#         n = len(headers)
#         norm_rows = [r[:n] + [""] * (n - len(r)) for r in rows]
#
#         # Build markdown
#         md = []
#         md.append("| " + " | ".join(headers) + " |")
#         md.append("| " + " | ".join(["---"] * len(headers)) + " |")
#         for r in norm_rows:
#             md.append("| " + " | ".join(r) + " |")
#         return "\n".join(md)
#     except Exception:
#         # Fallback: keep HTML in a fenced block
#         return "```html\n" + html.strip() + "\n```"
#
# def build_markdown_report(chunks):
#     """
#     Create a human-friendly Markdown report with sections for each figure/table.
#     Attempts to convert HTML tables to Markdown.
#     """
#     parts = ["# Figures & Tables Extracted\n"]
#     for idx, c in enumerate(chunks, 1):
#         kind = c.get("chunk_type", "chunk").title()
#         page = safe_get_page(c)
#         title = guess_title(c)
#         text = (c.get("text") or "").strip()
#
#         header = f"## {kind}: {title}"
#         meta = []
#         if page is not None:
#             meta.append(f"**Page:** {page}")
#         meta.append(f"**Chunk ID:** `{c.get('chunk_id','')}`")
#         meta_line = " | ".join(meta)
#
#         parts.append(header)
#         parts.append(meta_line)
#
#         if kind.lower() == "table":
#             # Try to detect/convert <table> HTML
#             if "<table" in text.lower():
#                 md_table = html_table_to_markdown(text)
#                 if md_table:
#                     parts.append(md_table)
#                 else:
#                     parts.append(text)  # fallback raw
#             else:
#                 # It might be a plain-text table; just show it in a fenced block
#                 parts.append("```text\n" + text + "\n```")
#         else:
#             # Figure text usually has summary / description
#             parts.append(text)
#
#         parts.append("\n---\n")
#
#     return "\n".join(parts).strip() + "\n"
#
# # --- Call API & save full response ---
# # Validate PDF path early with a clear message
# if not pdf_path.is_file():
#     raise FileNotFoundError(
#         f"PDF not found at: {pdf_path}\n"
#         f"Please check the path and try again."
#     )
#
# print(f"\n✅ Found PDF: {pdf_path}")
# print(f"Processing document...\n")
#
# with pdf_path.open("rb") as f:
#     resp = requests.post(api_url, files={"pdf": f}, headers=headers, timeout=120)
# resp.raise_for_status()
#
# data = resp.json()
# out_all.write_text(json.dumps(data, ensure_ascii=False, indent=4), encoding="utf-8")
# print(f"✅ Full JSON saved to {out_all}")
#
# # --- Filter chunks: only figures & tables ---
# chunks = data.get("data", {}).get("chunks", [])
# keep_types = {"figure", "table"}
#
# filtered = [
#     {
#         "chunk_id": c.get("chunk_id"),
#         "chunk_type": c.get("chunk_type"),
#         "text": c.get("text"),
#         "grounding": c.get("grounding"),
#         "page": safe_get_page(c),
#     }
#     for c in chunks
#     if c.get("chunk_type") in keep_types
# ]
#
# # Save filtered JSON
# payload = {
#     "metadata": data.get("metadata", {}),
#     "errors": data.get("errors", []),
#     "data": {
#         "figures_tables_only": True,
#         "kept_types": sorted(list(keep_types)),
#         "total_chunks": len(chunks),
#         "kept_count": len(filtered),
#         "chunks": filtered,
#     },
# }
# out_fig_tab.write_text(json.dumps(payload, ensure_ascii=False, indent=4), encoding="utf-8")
# print(f"✅ Figures/Tables JSON → {out_fig_tab}")
#
# # Save plain text
# texts_only = [ (c.get("text") or "").strip() for c in filtered if c.get("text") ]
# sep = "\n\n" + ("-" * 80) + "\n\n"
# out_fig_tab_txt.write_text("\n\n" + sep.join(texts_only), encoding="utf-8")
# print(f"✅ Figures/Tables TEXT → {out_fig_tab_txt}")
#
# # Save Markdown (with HTML table → Markdown conversion when possible)
# md_report = build_markdown_report(filtered)
# out_fig_tab_md.write_text(md_report, encoding="utf-8")
# print(f"✅ Figures/Tables Markdown → {out_fig_tab_md}")
#
# print("\n" + "=" * 60)
# print("Processing complete!")
# print("=" * 60)
#
# # # Optional preview
# # for i, c in enumerate(filtered, 1):
# #     kind = c["chunk_type"]
# #     snippet = (c.get("text") or "").strip()
# #     print(f"\n--- Kept #{i} [{kind}] id={c['chunk_id']} ---")
# #     print(snippet[:400] + ("..." if len(snippet) > 400 else ""))
import json
import re
import requests
from pathlib import Path

# --- Config ---
# Resolve project root (one level up from this script: .../Agentic Document Extraction)
BASE_DIR = Path(__file__).resolve().parents[1]
PDFS_DIR = BASE_DIR / "pdfs"

# Ask user for PDF file path
print("=" * 60)
print("PDF Document Extraction Tool (ADE Parse)")
print("=" * 60)
pdf_input = input("Enter the path to your PDF file: ").strip()

# Remove quotes if user wrapped path in quotes
pdf_input = pdf_input.strip('"').strip("'")

# Convert to Path object
pdf_path = Path(pdf_input)

# If relative path provided, resolve it relative to PDFS_DIR
if not pdf_path.is_absolute():
    pdf_path = PDFS_DIR / pdf_path

api_url = "https://api.va.landing.ai/v1/ade/parse"

# Save outputs to project root for consistency
out_all = BASE_DIR / "PDFresponse.json"
out_fig_tab = BASE_DIR / "PDFresponse_figures_tables.json"
out_fig_tab_txt = BASE_DIR / "PDFresponse_figures_tables.txt"
out_fig_tab_md = BASE_DIR / "PDFresponse_figures_tables.md"

# TIP: store API key in env var instead of hardcoding; shown inline here for parity with your snippet
# New API uses Bearer auth (not Basic) and the file field is 'document'
headers = {
    "Authorization": "Bearer cHQ3a2xyMG05Y3o0dXdkaXJwYWYyOks4T1JqWnlYekFmbTAxTkhVcVpNbEhPbHBoNTRKTGVT"
    # e.g., os.environ["LANDINGAI_API_KEY"]
}

# --- Helpers ---
def safe_get_page(c: dict):
    """Return the 1-based page number if present, else None (ADE Parse schema)."""
    try:
        pg = c.get("grounding", {}).get("page", None)
        return pg if isinstance(pg, int) else None
    except Exception:
        return None

def guess_title(c: dict):
    """Heuristic title extraction for nicer Markdown headings."""
    text = (c.get("markdown") or "").strip()
    first_line = text.splitlines()[0].strip() if text else ""
    if c.get("type") == "table" and ("Table" in first_line or "table" in first_line):
        return first_line

    m = re.search(r'Title\s*:\s*"?(.+?)"?\s*(?:\n|$)', text, flags=re.IGNORECASE)
    if m:
        return m.group(1).strip()

    m2 = re.search(r'(Figure\s+[0-9]+(?:\.[0-9]+)?\s+[^\n]+)', text, flags=re.IGNORECASE)
    if m2:
        return m2.group(1).strip()

    kind = c.get("type", "chunk").title()
    return f"{kind} {c.get('id','')}"

def html_table_to_markdown(html: str) -> str:
    """
    Convert an HTML <table> to GitHub-flavored Markdown.
    Uses BeautifulSoup if available; falls back to fenced code if not.
    """
    if not isinstance(html, str) or "<table" not in html.lower():
        return None
    try:
        from bs4 import BeautifulSoup  # optional dependency
        soup = BeautifulSoup(html, "html.parser")
        table = soup.find("table")
        if not table:
            return None

        # Extract header rows (thead or first tr with th)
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

        # Rows
        rows = []
        for tr in table.find_all("tr"):
            cells = tr.find_all(["td", "th"])
            if not cells:
                continue
            row = [c.get_text(strip=True) for c in cells]
            if headers and row == headers:
                continue
            rows.append(row)

        # If no headers, synthesize from first row length
        if not headers and rows:
            headers = [f"Col {i+1}" for i in range(len(rows[0]))]

        # Normalize row lengths to headers
        n = len(headers)
        norm_rows = [r[:n] + [""] * (n - len(r)) for r in rows]

        # Build markdown
        md = []
        md.append("| " + " | ".join(headers) + " |")
        md.append("| " + " | ".join(["---"] * len(headers)) + " |")
        for r in norm_rows:
            md.append("| " + " | ".join(r) + " |")
        return "\n".join(md)
    except Exception:
        # Fallback: keep HTML in a fenced block
        return "```html\n" + html.strip() + "\n```"

def build_markdown_report(chunks):
    """
    Create a human-friendly Markdown report with sections for each figure/table.
    Attempts to convert HTML tables embedded in Markdown to Markdown tables.
    """
    parts = ["# Figures & Tables Extracted\n"]
    for idx, c in enumerate(chunks, 1):
        kind = c.get("type", "chunk").title()
        page = safe_get_page(c)
        title = guess_title(c)
        text = (c.get("markdown") or "").strip()

        header = f"## {kind}: {title}"
        meta = []
        if page is not None:
            meta.append(f"**Page:** {page}")
        meta.append(f"**Chunk ID:** `{c.get('id','')}`")
        meta_line = " | ".join(meta)

        parts.append(header)
        parts.append(meta_line)

        if c.get("type") == "table":
            # Try to detect/convert <table> HTML in the markdown content
            if "<table" in text.lower():
                md_table = html_table_to_markdown(text)
                if md_table:
                    parts.append(md_table)
                else:
                    parts.append(text)  # fallback raw
            else:
                parts.append("```text\n" + text + "\n```")
        else:
            parts.append(text)

        parts.append("\n---\n")

    return "\n".join(parts).strip() + "\n"

# --- Call API & save full response ---
# Validate PDF path early with a clear message
if not pdf_path.is_file():
    raise FileNotFoundError(
        f"PDF not found at: {pdf_path}\n"
        f"Please check the path and try again."
    )

print(f"\n✅ Found PDF: {pdf_path}")
print(f"Processing document via ADE Parse...\n")

with pdf_path.open("rb") as f:
    # Optional: include 'model': 'dpt-2-latest' to target the newest parser model
    resp = requests.post(
        api_url,
        files={"document": f},
        data={},  # e.g., {"model": "dpt-2-latest"} if you want to pin the model
        headers=headers,
        timeout=120,
    )

resp.raise_for_status()
data = resp.json()

# Save the full raw response
out_all.write_text(json.dumps(data, ensure_ascii=False, indent=4), encoding="utf-8")
print(f"✅ Full JSON saved to {out_all}")

# --- Filter chunks: only figures & tables (ADE Parse schema) ---
chunks = data.get("chunks", []) or []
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

# Save filtered JSON
payload = {
    "metadata": data.get("metadata", {}),
    "figures_tables_only": True,
    "kept_types": sorted(list(keep_types)),
    "total_chunks": len(chunks),
    "kept_count": len(filtered),
    "chunks": filtered,
}
out_fig_tab.write_text(json.dumps(payload, ensure_ascii=False, indent=4), encoding="utf-8")
print(f"✅ Figures/Tables JSON → {out_fig_tab}")

# Save plain text
texts_only = [ (c.get("markdown") or "").strip() for c in filtered if c.get("markdown") ]
sep = "\n\n" + ("-" * 80) + "\n\n"
out_fig_tab_txt.write_text("\n\n" + sep.join(texts_only), encoding="utf-8")
print(f"✅ Figures/Tables TEXT → {out_fig_tab_txt}")

# Save Markdown (with HTML <table> → Markdown conversion when possible)
md_report = build_markdown_report(filtered)
out_fig_tab_md.write_text(md_report, encoding="utf-8")
print(f"✅ Figures/Tables Markdown → {out_fig_tab_md}")

print("\n" + "=" * 60)
print("Processing complete!")
print("=" * 60)

# # Optional preview
# for i, c in enumerate(filtered, 1):
#     kind = c["type"]
#     snippet = (c.get("markdown") or "").strip()
#     print(f"\n--- Kept #{i} [{kind}] id={c['id']} ---")
#     print(snippet[:400] + ('...' if len(snippet) > 400 else ''))
