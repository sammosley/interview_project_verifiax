import pytest
from task_automation.pdf_extractor import extract
from tests.conftest import PDF_PATH

pytestmark = pytest.mark.skipif(PDF_PATH is None, reason="PDF not available")


def test_returns_parsed_document():
    doc = extract(PDF_PATH)
    assert doc is not None
    assert doc.module_name


def test_sections_present():
    doc = extract(PDF_PATH)
    numbers = {s.number for s in doc.sections}
    for expected in ("1.1", "1.2", "1.3", "1.4", "1.5"):
        assert expected in numbers, f"Missing section {expected}"


def test_sha256_is_64_hex():
    doc = extract(PDF_PATH)
    assert len(doc.sha256) == 64
    int(doc.sha256, 16)  # raises if not hex


def test_module_name_nonempty():
    doc = extract(PDF_PATH)
    assert doc.module_name.strip()


def test_hash_is_deterministic():
    doc1 = extract(PDF_PATH)
    doc2 = extract(PDF_PATH)
    assert doc1.sha256 == doc2.sha256
