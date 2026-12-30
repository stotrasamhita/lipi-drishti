"""The picker for Grantha training lines: gold may mend a known misreading, never the print's own wording."""
import subprocess
import sys
from pathlib import Path

import pytest

sanscript = pytest.importorskip("indic_transliteration.sanscript")
PICK = Path(__file__).resolve().parents[1] / "grantha" / "training" / "pick.py"


def pick(tmp_path, page, gold, reading, score=0.05):
    lines, out = tmp_path / "lines", tmp_path / "out"
    lines.mkdir()
    name = f"b{page:04d}-01"
    (lines / f"{name}.png").write_bytes(b"")
    g = sanscript.transliterate(reading, "devanagari", "grantha")
    (tmp_path / "m.tsv").write_text(f"{name}\t{score}\t001\t{gold}\t{g}\n", encoding="utf8")
    subprocess.run([sys.executable, str(PICK), str(tmp_path / "m.tsv"), str(lines), str(out)], check=True, capture_output=True)
    return {k: (out / k / f"{name}.dev.txt").read_text(encoding="utf8") for k in ("train", "test") if (out / k / f"{name}.dev.txt").exists()}


def test_known_misreading_is_mended(tmp_path):
    assert pick(tmp_path, 253, "षष्टिः पुत्रसहस्राणि सगरस्य महात्मनः", "षष्टिः पुत्तसहस्राणि सगरस्य महात्मनः॥") == {
        "train": "षष्टिः पुत्रसहस्राणि सगरस्य महात्मनः॥"}


@pytest.mark.parametrize("gold, reading", [
    ("सव्रीड इव संवृत्तश्चिन्ताशोकपरायणः", "सव्रील इव संवृत्तश्चिन्ताशोकपरायणः॥"),
    ("पितॄणां गतिमन्विच्छन्येन चाश्वोऽपवाहितः", "पितॄणां गतिमन्विच्छन्येन चाश्वोऽपहारितः॥"),
])
def test_other_wording_is_dropped(tmp_path, gold, reading):
    assert pick(tmp_path, 334, gold, reading) == {}


def test_every_tenth_page_is_kept_for_testing(tmp_path):
    s = "मारीचस्य वधं चैव वैदेह्या हरणं तथा"
    assert list(pick(tmp_path, 60, s, s, 0.0)) == ["test"]
