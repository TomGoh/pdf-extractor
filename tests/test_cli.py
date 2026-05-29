from pathlib import Path

from pdf_extractor.cli import main


def test_cli_writes_markdown_and_log_returns_zero(build_pdf):
    pdf = build_pdf("c.pdf", [[{"text": "Title", "size": 20}, {"text": "body text", "size": 11}]])
    rc = main([pdf])
    assert rc == 0
    assert Path(pdf).with_suffix(".md").exists()
    assert Path(pdf).with_suffix(".log").exists()


def test_cli_log_file_has_debug_detail_even_when_quiet(build_pdf):
    # No -v → console quiet, but the file must still capture full DEBUG (per-block lines).
    pdf = build_pdf("c2.pdf", [[{"text": "Title", "size": 20}, {"text": "body text", "size": 11}]])
    assert main([pdf]) == 0
    contents = Path(pdf).with_suffix(".log").read_text(encoding="utf-8")
    assert "ingested" in contents
    assert "#0" in contents  # a DEBUG per-block line


def test_cli_verbose_flags_accepted(build_pdf):
    pdf = build_pdf("c3.pdf", [[{"text": "x"}]])
    assert main(["-v", pdf]) == 0
    assert main(["-vv", pdf]) == 0


def test_cli_no_args_returns_2():
    assert main([]) == 2


def test_cli_too_many_positionals_returns_2(build_pdf):
    pdf = build_pdf("c4.pdf", [[{"text": "x"}]])
    assert main([pdf, pdf]) == 2


def test_cli_unknown_flag_returns_2(build_pdf):
    pdf = build_pdf("c5.pdf", [[{"text": "x"}]])
    assert main(["--bogus", pdf]) == 2


def test_cli_missing_file_returns_1(tmp_path):
    assert main([str(tmp_path / "nope.pdf")]) == 1
