"""The corpus checks count a target file once, however its path is written."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

CHECKS = Path(__file__).resolve().parents[1] / "proofreader" / "corpus-checks"


def verse(a, b):
    return "\\twolineshloka\n{%s}\n{%s}\n\n" % (a, b)


@pytest.fixture
def root(tmp_path):
    (tmp_path / "ref").mkdir()
    (tmp_path / "new").mkdir()
    (tmp_path / "ref" / "a.tex").write_text(verse("सह राघवौ वनं गतौ", "सह राघवौ वनं गतौ") * 30, encoding="utf-8")
    # रघावौ twice in the target: at the limit (a word seen at most twice), so counting the file twice hides it
    (tmp_path / "new" / "t.tex").write_text(verse("सह रघावौ वनं गतौ", "सह रघावौ वनं गतौ"), encoding="utf-8")
    return tmp_path


def run(root, check, target, cwd=None):
    out = root / "out.tsv"
    env = dict(os.environ, PROOF_ROOT=str(root))
    subprocess.run([sys.executable, str(CHECKS / f"{check}.py"), str(out), target],
                   check=True, capture_output=True, env=env, cwd=cwd or root)
    return out.read_text(encoding="utf-8")


def test_neardup_same_for_every_way_of_naming_the_file(root):
    rel = run(root, "neardup", "new/t.tex")
    assert "रघावौ\t2\tराघवौ" in rel
    assert run(root, "neardup", str(root / "new" / "t.tex")) == rel
    assert run(root, "neardup", "./new/t.tex") == rel
    assert run(root, "neardup", "t.tex", cwd=root / "new") == rel


@pytest.mark.parametrize("check", ["freeword", "repha"])
def test_runs_without_puja_vidhanam_checked_out(root, check):
    run(root, check, "new/t.tex")
