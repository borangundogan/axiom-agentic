from pathlib import Path

import pytest

from axiom.engine import MemoryEngine
from axiom.models import MemoryInput
from axiom.storage import initialize


@pytest.fixture
def local(tmp_path: Path):
    vault = tmp_path / "vault"
    vault.mkdir()
    (vault / "000 - Index.md").write_text("# Synthetic index\n\n[[Research]]\n")
    (vault / "Research.md").write_text("# Synthetic research\n\n[[000 - Index]]\n")
    config = tmp_path / "settings.json"
    settings = initialize(vault, config, index_note="000 - Index.md", default_project="demo")
    return MemoryEngine(settings), config


@pytest.fixture
def record():
    def build(title="Alpha plan", content="Use calibrated sampling for the baseline.", **options):
        return MemoryInput.model_validate({
            "title": title, "content": content, "memory_type": "decision", "domain": "research",
            **options,
        })

    return build
