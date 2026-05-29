from pdf_extractor.extract import extract_page, PageResult


def test_extract_page_produces_blocks_with_text_raw(build_pdf):
    path = build_pdf("body.pdf", [[{"text": "Hello world", "size": 11}]])
    result = extract_page(path, 0)
    assert isinstance(result, PageResult)
    assert result.page_index == 0
    assert any("Hello world" in b.text_raw for b in result.blocks)
    assert all(b.page_index == 0 for b in result.blocks)


def test_extract_page_detects_heading_by_larger_font(build_pdf):
    path = build_pdf("head.pdf", [[
        {"text": "Big Title", "size": 24},
        {"text": "ordinary body text here", "size": 11},
        {"text": "more ordinary body text", "size": 11},
    ]])
    result = extract_page(path, 0)
    types = {b.text_raw.split()[0]: b.type for b in result.blocks if b.text_raw.strip()}
    assert types.get("Big") == "heading"
    assert types.get("ordinary") == "paragraph"


def test_extract_page_reading_order_is_sequential(build_pdf):
    path = build_pdf("order.pdf", [[
        {"text": "first line"},
        {"text": "second line"},
        {"text": "third line"},
    ]])
    result = extract_page(path, 0)
    orders = [b.reading_order for b in result.blocks]
    assert orders == sorted(orders)
    assert orders == list(range(len(orders)))


def test_extract_empty_page_yields_warning_not_crash(build_pdf):
    path = build_pdf("empty.pdf", [[]])
    result = extract_page(path, 0)
    assert result.blocks == []
    assert any(w.kind == "empty_page" and w.page_index == 0 for w in result.warnings)
