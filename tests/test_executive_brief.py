import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / "docs" / "Executive-Brief-EN.pdf"


def _pages() -> int:
    out = subprocess.run(["pdfinfo", str(PDF)], capture_output=True, text=True, check=True).stdout
    return int(next(line.split()[1] for line in out.splitlines() if line.startswith("Pages:")))


def _text() -> str:
    return subprocess.run(["pdftotext", str(PDF), "-"], capture_output=True, text=True,
                          check=True).stdout


def test_six_pages():
    assert _pages() == 6


def test_capacity_numbers():
    text = _text()
    assert "858" in text
    assert "1.8" in text
    assert "49.7" in text
    assert "5,100" in text


def test_quality_numbers():
    text = _text()
    assert "97.9%" in text
    assert "5,218" in text
    assert "20.9" in text
    assert "95.3%" in text


def test_cross_industry_and_boundaries():
    text = _text()
    assert "Food packaging" in text
    assert "20.5" in text
    assert "13.2" in text
    assert "283 tests" in text
