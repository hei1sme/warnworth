"""README and report must hold exactly the numbers in results/."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "study"))


def test_documents_match_results():
    if not (ROOT / "docs/src").exists():
        pytest.skip("not a source checkout")
    import write_docs

    for path, text in write_docs.build().items():
        assert "{{" not in text
        assert path.read_text(encoding="utf-8") == text, f"{path.name} is stale: run python study/write_docs.py"
