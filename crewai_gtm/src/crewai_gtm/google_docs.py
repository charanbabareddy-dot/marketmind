"""
GOOGLE DOCS EXPORT (+ PDF option)
---------------------------------
Uses the same Google Cloud project as n8n, with an OAuth client of type
"Desktop app" saved as credentials.json in the project folder.

First run: a browser window opens, you allow access, and token.json is saved.
Later runs reuse token.json, so no login is needed.
Both files are secrets and are listed in .gitignore.
"""

import io
import logging
from pathlib import Path

log = logging.getLogger("crewai_gtm")

# drive.file = this app can only see files it created itself (safest scope)
SCOPES = ["https://www.googleapis.com/auth/documents",
          "https://www.googleapis.com/auth/drive.file"]

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CREDENTIALS = PROJECT_ROOT / "credentials.json"
TOKEN = PROJECT_ROOT / "token.json"


def _get_creds():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    creds = Credentials.from_authorized_user_file(str(TOKEN), SCOPES) if TOKEN.exists() else None
    if creds and creds.valid:
        return creds
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    else:
        flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS), SCOPES)
        creds = flow.run_local_server(port=0)  # opens the browser once
    TOKEN.write_text(creds.to_json())
    return creds


def export_to_google_docs(title: str, text: str, pdf_path: Path | None = None) -> str:
    """Create a Google Doc with the report. Optionally save a PDF copy.
    Returns the doc URL, or '' if credentials.json is missing."""
    if not CREDENTIALS.exists():
        log.warning("credentials.json not found: skipping Google Docs export")
        return ""

    from googleapiclient.discovery import build
    from googleapiclient.http import MediaIoBaseDownload

    creds = _get_creds()
    docs = build("docs", "v1", credentials=creds)
    drive = build("drive", "v3", credentials=creds)

    # 1. Create an empty doc, 2. insert the report text at the start
    doc_id = docs.documents().create(body={"title": title}).execute()["documentId"]
    docs.documents().batchUpdate(documentId=doc_id, body={"requests": [
        {"insertText": {"location": {"index": 1}, "text": text}}]}).execute()
    url = f"https://docs.google.com/document/d/{doc_id}/edit"
    log.info("Google Doc created: %s", url)

    # 3. PDF option: export the same doc as PDF through the Drive API
    if pdf_path:
        request = drive.files().export_media(fileId=doc_id, mimeType="application/pdf")
        buffer = io.BytesIO()
        downloader = MediaIoBaseDownload(buffer, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()
        pdf_path.write_bytes(buffer.getvalue())
        log.info("PDF saved: %s", pdf_path)

    # 4. Post-write validation (PDF risk "formatting drift"): read the doc back
    body = docs.documents().get(documentId=doc_id).execute()["body"]["content"]
    written = "".join(r.get("textRun", {}).get("content", "")
                      for el in body for r in el.get("paragraph", {}).get("elements", []))
    if "6. RUN METRICS" not in written:
        log.warning("Post-write validation failed: metrics section missing in the doc")
    return url
