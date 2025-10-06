import requests
import json

pathM = "/Users/csmohmmadsh/Desktop/GP/Agentic Document Extraction/OriginalAttachPath-1.png"

url = "https://api.va.landing.ai/v1/tools/agentic-document-analysis"

files = {
    "image": open(pathM, "rb")
}

headers = {
    "Authorization": "Basic cHQ3a2xyMG05Y3o0dXdkaXJwYWYyOks4T1JqWnlYekFmbTAxTkhVcVpNbEhPbHBoNTRKTGVT"
}

response = requests.post(url, files=files, headers=headers)
# response.raise_for_status()

# Save response to JSON file
with open("../results/ImageResponse.json", "w", encoding="utf-8") as f:
    json.dump(response.json(), f, ensure_ascii=False, indent=4)
print("✅ JSON response saved to response.json")

# Print Output
with open('response.json', 'r', encoding='utf-8') as f:
        data = json.load(f)

chunks = data["data"]["chunks"]

for i, chunk in enumerate(chunks):
    print(f"Chunk {i + 1}:")
    print(chunk["text"])
    print("-" * 40)

