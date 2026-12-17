import pytest
from pydantic import ValidationError

from app.api.voucher_documents import MAX_SIZE, UploadFinalize, UploadIntent


def test_upload_intent_accepts_supported_size_metadata():
    payload = UploadIntent(
        file_name="factura.pdf",
        content_type="application/pdf",
        size_bytes=MAX_SIZE,
    )
    assert payload.size_bytes == 10 * 1024 * 1024


def test_upload_intent_rejects_files_larger_than_ten_mib():
    with pytest.raises(ValidationError):
        UploadIntent(
            file_name="factura.pdf",
            content_type="application/pdf",
            size_bytes=MAX_SIZE + 1,
        )


def test_upload_finalize_rejects_zero_byte_file():
    with pytest.raises(ValidationError):
        UploadFinalize(
            object_key="business/voucher/documento.pdf",
            file_name="documento.pdf",
            content_type="application/pdf",
            size_bytes=0,
        )
