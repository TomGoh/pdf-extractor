import fitz
import pytest
from pdf_extractor.ingest import ingest, IngestResult, IngestError


def test_ingest_returns_metadata_and_page_count(build_pdf):
    path = build_pdf("two.pdf", [[{"text": "p1"}], [{"text": "p2"}]])
    result = ingest(path)
    assert isinstance(result, IngestResult)
    assert result.page_count == 2
    assert result.path == path
    assert len(result.doc_hash) == 64  # sha256 hex
    assert isinstance(result.metadata, dict)


def test_ingest_missing_file_fails_fast(tmp_path):
    with pytest.raises(IngestError):
        ingest(str(tmp_path / "does-not-exist.pdf"))


def test_ingest_encrypted_file_fails_fast(tmp_path):
    path = str(tmp_path / "locked.pdf")
    doc = fitz.open()
    doc.new_page().insert_text((72, 72), "secret")
    doc.save(path, encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="pw", owner_pw="pw")
    doc.close()
    with pytest.raises(IngestError):
        ingest(path)
