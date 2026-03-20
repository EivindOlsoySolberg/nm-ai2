import base64
from io import BytesIO
from typing import Iterable, List

from pypdf import PdfReader

from app.domain.errors import AttachmentProcessingError
from app.domain.models import AttachmentEnvelope, FilePayload


TEXT_TYPES = {"text/plain", "text/csv", "application/json"}
IMAGE_PREFIX = "image/"


def _decode_text(content: bytes) -> str:
    for encoding in ("utf-8", "latin-1"):
        try:
            return content.decode(encoding).strip()
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="ignore").strip()


def _decode_pdf(content: bytes) -> str:
    reader = PdfReader(BytesIO(content))
    chunks = []
    for page in reader.pages:
        chunks.append((page.extract_text() or "").strip())
    return "\n".join(chunk for chunk in chunks if chunk)


def decode_attachments(files: Iterable[FilePayload]) -> List[AttachmentEnvelope]:
    attachments: List[AttachmentEnvelope] = []
    for file in files:
        try:
            content = base64.b64decode(file.content_base64)
        except Exception as exc:
            raise AttachmentProcessingError(
                "Could not decode attachment {0}".format(file.filename)
            ) from exc

        extracted_text = None
        data_url = None
        if file.mime_type in TEXT_TYPES:
            extracted_text = _decode_text(content)
        elif file.mime_type == "application/pdf":
            extracted_text = _decode_pdf(content)
        elif file.mime_type.startswith(IMAGE_PREFIX):
            encoded = base64.b64encode(content).decode("ascii")
            data_url = "data:{0};base64,{1}".format(file.mime_type, encoded)

        attachments.append(
            AttachmentEnvelope(
                filename=file.filename,
                mime_type=file.mime_type,
                content=content,
                extracted_text=extracted_text or None,
                data_url=data_url,
            )
        )
    return attachments


def summarize_attachments(attachments: Iterable[AttachmentEnvelope]) -> str:
    summaries = []
    for attachment in attachments:
        if attachment.extracted_text:
            summaries.append(
                "Attachment {0} ({1}):\n{2}".format(
                    attachment.filename, attachment.mime_type, attachment.extracted_text.strip()
                )
            )
        else:
            summaries.append(
                "Attachment {0} ({1}) included with no local text extraction.".format(
                    attachment.filename, attachment.mime_type
                )
            )
    return "\n\n".join(chunk for chunk in summaries if chunk).strip()
