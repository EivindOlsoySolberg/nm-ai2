import base64
import pytest

from app.domain.models import FilePayload
from app.files.ingestion import decode_attachments, summarize_attachments
from app.domain.errors import AttachmentProcessingError

def test_decode_attachments_simple_text():
    """Tests decoding of a simple base64-encoded text file."""
    # 1. Setup
    text_content = "Hello, world!"
    b64_content = base64.b64encode(text_content.encode("utf-8")).decode("ascii")
    
    files = [
        FilePayload(
            filename="hello.txt",
            content_base64=b64_content,
            mime_type="text/plain",
        )
    ]

    # 2. Execute
    attachments = decode_attachments(files)

    # 3. Assert
    assert len(attachments) == 1
    att = attachments[0]
    assert att.filename == "hello.txt"
    assert att.mime_type == "text/plain"
    assert att.content == text_content.encode("utf-8")
    assert att.extracted_text == "Hello, world!"
    assert att.data_url is None

def test_decode_attachments_image():
    """Tests processing of an image file, ensuring a data_url is created."""
    # 1. Setup
    # A 1x1 transparent PNG pixel
    png_content = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=")
    b64_content = base64.b64encode(png_content).decode("ascii")
    
    files = [
        FilePayload(
            filename="pixel.png",
            content_base64=b64_content,
            mime_type="image/png",
        )
    ]

    # 2. Execute
    attachments = decode_attachments(files)

    # 3. Assert
    assert len(attachments) == 1
    att = attachments[0]
    assert att.filename == "pixel.png"
    assert att.mime_type == "image/png"
    assert att.content == png_content
    assert att.extracted_text is None
    assert att.data_url == f"data:image/png;base64,{b64_content}"

def test_decode_attachments_invalid_base64():
    """Tests that malformed base64 content raises an AttachmentProcessingError."""
    # 1. Setup
    files = [
        FilePayload(
            filename="bad.txt",
            content_base64="this-is-not-base64",
            mime_type="text/plain",
        )
    ]

    # 2. Execute & Assert
    with pytest.raises(AttachmentProcessingError, match="Could not decode attachment bad.txt"):
        decode_attachments(files)

def test_summarize_attachments():
    """Tests the summarization of multiple decoded attachments."""
    # 1. Setup
    text_payload = FilePayload(
        filename="info.txt",
        content_base64=base64.b64encode(b"Some important info.").decode("ascii"),
        mime_type="text/plain",
    )
    # A 1x1 transparent GIF pixel
    image_payload = FilePayload(
        filename="spacer.gif",
        content_base64="R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7",
        mime_type="image/gif",
    )
    attachments = decode_attachments([text_payload, image_payload])

    # 2. Execute
    summary = summarize_attachments(attachments)

    # 3. Assert
    assert "Attachment info.txt (text/plain):" in summary
    assert "Some important info." in summary
    assert "Attachment spacer.gif (image/gif) included with no local text extraction." in summary
