import fitz
import pytest


@pytest.fixture
def build_pdf(tmp_path):
    """Return a builder that writes a synthetic PDF and returns its path.

    pages: list of page specs. Each page spec is a list of item dicts:
        {"text": str, "size": float = 11, "bold": bool = False}
    An empty list [] produces a page with no text (for degrade tests).
    """
    def _build(name, pages):
        path = tmp_path / name
        doc = fitz.open()
        for spec in pages:
            page = doc.new_page()
            y = 72.0
            for item in spec:
                size = item.get("size", 11)
                fontname = "hebo" if item.get("bold") else "helv"
                page.insert_text((72, y), item["text"], fontsize=size, fontname=fontname)
                y += size * 1.6
        doc.save(str(path))
        doc.close()
        return str(path)

    return _build
