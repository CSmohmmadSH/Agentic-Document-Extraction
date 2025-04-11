

# from agentic_doc.parse import parse_documents

# Parse a local file
# results = parse_documents(["/Users/csmohmmadsh/Desktop/GP/Agentic Document Extraction/OriginalAttachPath.pdf"])
# parsed_doc = results[0]
# print(parsed_doc.markdown)  # Get the extracted data as markdown
# print(parsed_doc.chunks)  # Get the extracted data as structured chunks of content

# # Parse a document from a URL
# results = parse_documents(["https://example.com/document.pdf"])
# parsed_doc = results[0]
# print(parsed_doc.markdown)

import requests
import json

pathM = "/Users/csmohmmadsh/Desktop/GP/Agentic Document Extraction/OriginalAttachPath.pdf"

url = "https://api.va.landing.ai/v1/tools/agentic-document-analysis"
files = {
    "pdf": open(pathM, "rb")
}

headers = {
    "Authorization": "Basic cHQ3a2xyMG05Y3o0dXdkaXJwYWYyOks4T1JqWnlYekFmbTAxTkhVcVpNbEhPbHBoNTRKTGVT"
}

response = requests.post(url, files=files, headers=headers)

# Save response to JSON file
with open('response.json', 'w', encoding='utf-8') as f:
    json.dump(response.json(), f, ensure_ascii=False, indent=4)

print("JSON response saved to response.json")
