from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

from pydantic import ValidationError
import pytest

from axiom.context import estimated_tokens
from axiom.legacy import MAX_LEGACY_BYTES
from axiom.models import Filters, Verification
from axiom.storage import AxiomError


@pytest.fixture
def legacy(local, tmp_path):
    engine, config = local
    note = engine.vault / "Sources" / "Study.md"
    note.parent.mkdir()
    note.write_text(
        "---\nsecret: protocolvaultmetadata\n---\n"
        "# First\nunapprovedcanary attribution data\n"
        "## Methods\ncalibration curves and perturbation tests\n![[unapprovednote]]\n"
        "## Results\noutsideheadingcanary attribution results\n", encoding="utf-8",
    )
    manifest = tmp_path / "allowlist.json"

    def approve(**fields):
        entry = {
            "path": note.relative_to(engine.vault).as_posix(), "heading": "Methods",
            "sha256": sha256(note.read_bytes()).hexdigest(), **fields,
        }
        manifest.write_text(json.dumps({
            "schema_version": 1, "vault_id": str(engine.settings.vault_id),
            "project": "demo", "notes": [entry],
        }), encoding="utf-8")
        return manifest

    return engine, config, note, approve


def test_legacy_is_opt_in_section_scoped_and_ephemeral(legacy):
    engine, _, note, approve = legacy
    manifest = approve()
    original = note.read_bytes()
    note.chmod(0o400)
    (note.parent / "Unapproved.md").write_text("straybodycanary")
    filters = Filters(project="demo")
    assert "calibration curves" not in engine.build_context(filters, "calibration")
    context = engine.build_context(filters, "calibration", legacy_manifest=manifest)
    assert "calibration curves" in context and "Sources/Study.md" in context
    assert "section Methods" in context and "lines 7–8" in context
    assert sha256(original).hexdigest() in context
    assert "unapprovedcanary" not in context and "outsideheadingcanary" not in context
    assert "protocolvaultmetadata" not in context and "![[unapprovednote]]" not in context
    assert not engine.search_memory(filters, "calibration")
    assert "straybodycanary" not in engine.build_context(
        filters, "straybodycanary", legacy_manifest=manifest,
    )
    assert [(p.name, p.read_bytes().find(b"calibration curves")) for p in engine.state.glob("*")] == [
        ("demo.sqlite3", -1)
    ]
    assert note.read_bytes() == original
    assert note.stat().st_mode & 0o777 == 0o400


def test_hosted_mode_requires_per_note_approval(legacy):
    engine, _, note, approve = legacy
    manifest = approve()
    filters = Filters(project="demo")
    note.rename(note.with_suffix(".backup"))
    assert "calibration curves" not in engine.build_context(
        filters, "calibration", legacy_manifest=manifest, legacy_audience="hosted",
    )
    note.with_suffix(".backup").rename(note)
    approved = engine.build_context(
        filters, "calibration", legacy_manifest=approve(allow_hosted=True), legacy_audience="hosted",
    )
    assert "calibration curves" in approved


def test_manifest_cannot_cross_project_or_vault(legacy):
    engine, _, _, approve = legacy
    manifest = approve()
    with pytest.raises(AxiomError, match="different vault or project"):
        engine.build_context(Filters(project="other"), "calibration", legacy_manifest=manifest)
    data = json.loads(manifest.read_text())
    data["vault_id"] = "df76e295-486d-4c44-8f39-de82505b981e"
    manifest.write_text(json.dumps(data))
    with pytest.raises(AxiomError, match="different vault or project"):
        engine.build_context(Filters(project="demo"), "calibration", legacy_manifest=manifest)


def test_refuses_traversal_symlinks_and_oversized_input(legacy, tmp_path):
    engine, _, note, approve = legacy
    filters = Filters(project="demo")
    with pytest.raises(ValidationError, match="vault-relative"):
        engine.build_context(filters, "calibration", legacy_manifest=approve(path="../outside.md"))
    manifest = approve()
    source = tmp_path / "outside.md"
    note.rename(source)
    note.symlink_to(source)
    with pytest.raises(AxiomError, match="opened safely"):
        engine.build_context(filters, "calibration", legacy_manifest=manifest)
    note.unlink()
    folder = note.parent
    folder.rmdir()
    folder.symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(AxiomError, match="opened safely"):
        engine.build_context(filters, "calibration", legacy_manifest=manifest)
    folder.unlink()
    folder.mkdir()
    note.write_bytes(b"x" * (MAX_LEGACY_BYTES + 1))
    with pytest.raises(AxiomError, match="size limit"):
        engine.build_context(filters, "calibration", legacy_manifest=approve())


def test_changed_and_renamed_notes_are_excluded(legacy):
    engine, _, note, approve = legacy
    manifest = approve()
    filters = Filters(project="demo")
    note.write_bytes(note.read_bytes() + b"\nStale draft edited after approval.\n")
    with pytest.raises(AxiomError, match="changed"):
        engine.build_context(filters, "calibration", legacy_manifest=manifest)
    note.rename(note.with_suffix(".renamed"))
    with pytest.raises(AxiomError, match="opened safely"):
        engine.build_context(filters, "calibration", legacy_manifest=manifest)


def test_ambiguous_heading_is_refused_and_fenced_heading_is_ignored(legacy):
    engine, _, note, approve = legacy
    filters = Filters(project="demo")
    note.write_bytes(note.read_bytes() + b"\n```md\n## Methods\n```\n")
    assert "calibration curves" in engine.build_context(
        filters, "calibration", legacy_manifest=approve(),
    )
    note.write_bytes(note.read_bytes() + b"\n## Methods\nanother calibration section\n")
    with pytest.raises(AxiomError, match="ambiguous"):
        engine.build_context(filters, "calibration", legacy_manifest=approve())


def test_context_budget_and_glossary_paraphrase(legacy, tmp_path):
    engine, _, _, approve = legacy
    filters = Filters(project="demo")
    manifest = approve()
    glossary = tmp_path / "glossary.json"
    glossary.write_text(json.dumps({
        "schema_version": 1, "project": "demo",
        "entries": [{"phrase": "confidence reliability", "alternatives": ["calibration"]}],
    }))
    assert "calibration curves" not in engine.build_context(
        filters, "confidence reliability", legacy_manifest=manifest,
    )
    result = engine.build_context(
        filters, "confidence reliability", legacy_manifest=manifest, glossary=glossary, budget=220,
    )
    assert "calibration curves" in result
    assert estimated_tokens(result) <= 220
    assert "calibration curves" not in engine.build_context(
        filters, "!?", legacy_manifest=manifest, glossary=glossary,
    )


def test_cli_combines_managed_and_legacy_without_stale_decision(legacy, record, tmp_path: Path):
    engine, config, _, approve = legacy
    before = engine.create_memory("demo", record("Old calibration", "old protocol canary"))
    engine.create_memory("demo", record(
        "Calibration decision", "use the revised protocol", supersedes=before.memory.id,
    ), verification=Verification.CONFIRMED)
    result = subprocess.run(
        [Path(sys.executable).parent / "axiom", "--config", config, "context", "--project", "demo",
         "--task", "calibration", "--legacy-manifest", approve()],
        check=True, text=True, capture_output=True, cwd=tmp_path, env=os.environ,
    )
    assert "use the revised protocol" in result.stdout and "calibration curves" in result.stdout
    assert "old protocol canary" not in result.stdout
