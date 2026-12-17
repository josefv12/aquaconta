import pytest
from pydantic import ValidationError

from app.api.voucher_documents import MAX_SIZE, UploadFinalize, UploadIntent, _matches_file_signature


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


@pytest.mark.parametrize(
    ("content_type", "header"),
    [
        ("application/pdf", b"%PDF-1.7"),
        ("image/jpeg", bytes([0xFF, 0xD8, 0xFF, 0xE0])),
        ("image/png", bytes([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A])),
        ("image/webp", b"RIFF1234WEBP"),
    ],
)
def test_file_signature_matches_declared_type(content_type, header):
    assert _matches_file_signature(content_type, header)


@pytest.mark.parametrize(
    ("content_type", "header"),
    [
        ("application/pdf", b"MZ executable"),
        ("image/jpeg", b"not-a-jpeg"),
        ("image/png", b"GIF89a"),
        ("image/webp", b"RIFF1234WAVE"),
    ],
)
def test_file_signature_rejects_mismatched_content(content_type, header):
    assert not _matches_file_signature(content_type, header)
