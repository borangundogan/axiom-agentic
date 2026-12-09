"""Installable command-line entry point."""

import argparse
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
from uuid import UUID

from pydantic import TypeAdapter, ValidationError

from .context import add_context_options, configured_context
from .engine import MemoryEngine
from .models import (
    Digest, Filters, Lifecycle, MemoryExport, MemoryInput, MemoryType, SessionUpdate, SourceReference,
    Verification,
)
from .semantic import add_retrieval_options, configured_ranker
from .storage import (
    AxiomError, MAX_NOTE_BYTES, MAX_SESSION_BYTES, atomic_write, initialize, load_settings,
    read_limited,
)


def _project(command, *, required=False):
    command.add_argument("--project", required=required, help="project slug (or configured default)")


def _filters(command):
    _project(command)
    command.add_argument("--domain")
    command.add_argument("--type", dest="memory_type", choices=list(MemoryType))
    command.add_argument("--limit", type=int)


def _input(command):
    command.add_argument("--title", required=True)
    command.add_argument("--domain", required=True)
    body = command.add_mutually_exclusive_group(required=True)
    body.add_argument("--text")
    body.add_argument("--file", type=Path, help="read the Markdown body from a UTF-8 file")
    command.add_argument("--tag", action="append", default=[])
    command.add_argument("--note", action="append", default=[], help="vault-relative source note")
    command.add_argument("--url", action="append", default=[], help="HTTP(S) source URL")
    command.add_argument("--related", type=UUID, action="append", default=[])
    command.add_argument("--supersedes", type=UUID)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="axiom", description="Local, project-scoped agent memory")
    parser.add_argument("--config", type=Path, help="local configuration path (or AXIOM_CONFIG)")
    commands = parser.add_subparsers(dest="command", required=True)

    init = commands.add_parser("init", help="initialize AXIOM in an explicitly selected vault")
    vault = init.add_mutually_exclusive_group(required=True)
    vault.add_argument("--dev", action="store_true", help="make a disposable synthetic vault")
    vault.add_argument("--vault", type=Path, help="path to a vault approved for AXIOM initialization")
    init.add_argument("--index-note", help="existing Markdown index path, relative to the vault")
    init.add_argument("--state-root", type=Path, help="parent for external derived SQLite state")
    init.add_argument("--default-project")

    status = commands.add_parser("status", help="show the vault, config, and project record counts")
    _project(status)
    commands.add_parser("navigation", help="show the index reference and whether its target exists")

    add = commands.add_parser("add", help="create a manually recorded memory")
    _project(add)
    _input(add)
    add.add_argument("--type", dest="memory_type", choices=list(MemoryType), required=True)
    add.add_argument("--agent", default="human")
    add.add_argument("--verification", choices=list(Verification), default=Verification.UNVERIFIED)
    add.add_argument("--draft", action="store_true")

    handoff = commands.add_parser("handoff", help="record a working-memory handoff in draft")
    _project(handoff)
    _input(handoff)
    handoff.add_argument("--agent", required=True)

    for name in ("search", "list", "context"):
        command = commands.add_parser(name, help={
            "search": "search a project's memories", "list": "list a project's memories",
            "context": "render a bounded active-memory context package",
        }[name])
        _filters(command)
        if name != "list":
            command.add_argument("query", nargs="?", default="")
            add_retrieval_options(command)
        if name == "context":
            command.add_argument("--task", help="task keywords (alternative to positional query)")
            command.add_argument("--budget", type=int, help="estimated token budget")
            add_context_options(command, local=True)
            command.add_argument("--legacy-manifest", type=Path, help="local file of approved legacy sources")
            command.add_argument("--legacy-audience", choices=["local", "hosted"],
                                 help="use hosted only with individually approved sources")
            command.add_argument("--glossary", type=Path, help="local project glossary for query expansion")
        else:
            command.add_argument("--status", choices=[*list(Lifecycle), "all"], default="active")

    for name in ("get", "history"):
        command = commands.add_parser(name, help=f"show a memory's {'revisions' if name == 'history' else 'record'}")
        _project(command)
        command.add_argument("id", type=UUID)
        if name == "get":
            command.add_argument("--with-sha256", action="store_true", help="include the digest of the displayed revision")

    edit = commands.add_parser("edit", help="revise a record using its current revision number")
    _project(edit)
    edit.add_argument("id", type=UUID)
    edit.add_argument("--revision", type=int, required=True)
    edit.add_argument("--title")
    edit.add_argument("--domain")
    edit.add_argument("--verification", choices=list(Verification))
    edit.add_argument("--status", choices=["draft", "active", "archived"])
    body = edit.add_mutually_exclusive_group()
    body.add_argument("--text")
    body.add_argument("--file", type=Path)

    importer = commands.add_parser("import", help="validate and stage a portable session update")
    _project(importer, required=True)
    importer.add_argument("file", type=Path)

    review = commands.add_parser("review", help="list or review draft memories")
    _project(review)
    review.add_argument("id", type=UUID, nargs="?")
    action = review.add_mutually_exclusive_group()
    action.add_argument("--approve", action="store_true")
    action.add_argument("--reject", action="store_true")
    review.add_argument("--verification", choices=list(Verification))
    review.add_argument("--reviewer", default="human")
    review.add_argument("--revision", type=int, help="current revision of the draft being reviewed")
    review.add_argument("--sha256", help="require the digest from the reviewed snapshot")
    review.add_argument("--limit", type=int, default=30)

    export = commands.add_parser("export", help="write a project-scoped memory snapshot as JSON")
    _project(export, required=True)
    export.add_argument("--status", choices=[*list(Lifecycle), "all"], default="active")
    export.add_argument("--output", type=Path, help="new file outside the vault, defaults to stdout")
    reindex = commands.add_parser("reindex", help="rebuild the derived index and report invalid notes")
    _project(reindex)
    return parser


def _config_path(argument: Path | None) -> Path:
    config_root = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    configured = os.environ.get("AXIOM_CONFIG")
    return (argument or (Path(configured) if configured else config_root / "axiom" / "config.json")).expanduser()


def _status_filter(value: str) -> Lifecycle | None:
    return None if value == "all" else Lifecycle(value)


def _dump(hit):
    payload = {"path": hit.path, "memory": hit.memory.model_dump(mode="json")}
    if hit.spans:
        payload["spans"] = [{"start": span.start, "end": span.end, "sha256": span.digest} for span in hit.spans]
    return payload


def _json(data) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def _body(args):
    return read_limited(args.file, MAX_NOTE_BYTES) if args.file else args.text


def _memory_input(args) -> MemoryInput:
    sources = []
    for value in args.note:
        target, separator, fragment = value.partition("#")
        sources.append(SourceReference(kind="note", target=target, fragment=fragment if separator else None))
    sources.extend(SourceReference(kind="url", target=url) for url in args.url)
    return MemoryInput(
        title=args.title, content=_body(args), domain=args.domain,
        memory_type=MemoryType.WORKING if args.command == "handoff" else args.memory_type,
        tags=args.tag, source_references=sources, related_memory_ids=args.related,
        supersedes=args.supersedes,
    )


def _run(args) -> str:
    config = _config_path(args.config)
    if args.command == "init":
        vault = args.vault
        note = args.index_note
        if args.dev:
            if config.exists() or config.is_symlink():
                raise AxiomError("select a new config path for the disposable vault")
            if note:
                raise AxiomError("the disposable vault supplies its own example index")
            vault = Path(tempfile.mkdtemp(prefix="axiom-dev-"))
            note = "000 - Index.md"
            atomic_write(vault / note, "# Example knowledge index\n", replace=False)
        settings = initialize(vault, config, state_root=args.state_root, index_note=note,
                              default_project=args.default_project)
        return _json({"config": str(config.absolute()), **settings.model_dump(mode="json")})

    ranker = (configured_ranker(args.retrieval_mode, args.embedding_model, args.min_similarity,
                               answerability=args.answerability_gate, pool=args.candidate_pool)
              if args.command in {"search", "context"} else None)
    engine = MemoryEngine(load_settings(config), ranker=ranker)
    settings = engine.settings
    if args.command == "navigation":
        return _json(engine.navigation())
    project = args.project or settings.default_project
    if args.command == "status":
        report = {"config": str(config.absolute()), **settings.model_dump(mode="json")}
        if project is not None:
            hits = engine.export_memories(project, lifecycle=None)
            report["project"] = project
            report["project_counts"] = {
                status.value: sum(hit.memory.lifecycle == status for hit in hits) for status in Lifecycle
            }
        return _json(report)
    if not project:
        raise AxiomError("select --project or set default_project in your local config")

    command = args.command
    if command == "add":
        return _json(_dump(engine.create_memory(
            project, _memory_input(args), agent=args.agent, verification=args.verification,
            lifecycle=Lifecycle.DRAFT if args.draft else Lifecycle.ACTIVE,
        )))
    if command == "handoff":
        return _json(_dump(engine.create_handoff(project, _memory_input(args), agent=args.agent)))
    if command in {"search", "list", "context"}:
        filters = Filters(
            project=project, domain=args.domain, memory_type=args.memory_type,
            limit=settings.retrieval_limit if args.limit is None else args.limit,
            lifecycle=Lifecycle.ACTIVE if command == "context" else _status_filter(args.status),
        )
        if command == "context":
            if args.query and args.task:
                raise AxiomError("use a positional query or --task")
            if args.legacy_audience and not args.legacy_manifest:
                raise AxiomError("--legacy-audience requires --legacy-manifest")
            return engine.build_context(
                filters, args.task or args.query, budget=args.budget,
                legacy_manifest=args.legacy_manifest, legacy_audience=args.legacy_audience or "local",
                glossary=args.glossary,
                compact=args.compact_context,
                options=configured_context(args, ranker),
            )
        hits = engine.list_memories(filters) if command == "list" else engine.search_memory(filters, args.query)
        return _json([_dump(hit) for hit in hits])
    if command == "get":
        if args.with_sha256:
            hit, digest = engine.review_snapshot(project, args.id)
            return _json({**_dump(hit), "sha256": digest})
        return _json(_dump(engine.get_memory(project, args.id)))
    if command == "history":
        return _json([row.model_dump(mode="json") for row in engine.history(project, args.id)])
    if command == "edit":
        changes = {
            field: value for field, value in {
                "title": args.title, "domain": args.domain, "verification": args.verification,
                "lifecycle": args.status, "content": _body(args),
            }.items() if value is not None
        }
        return _json(_dump(engine.update_memory(project, args.id, expected_revision=args.revision, **changes)))
    if command == "import":
        bundle = SessionUpdate.model_validate_json(read_limited(args.file, MAX_SESSION_BYTES))
        if bundle.project != project:
            raise AxiomError("session project differs from the selected project")
        return _json([_dump(hit) for hit in engine.import_session(bundle)])
    if command == "review":
        if args.id is None:
            if args.approve or args.reject or args.verification or args.revision or args.sha256 is not None:
                raise AxiomError("provide a memory ID to review")
            drafts = engine.list_memories(Filters(project=project, lifecycle=Lifecycle.DRAFT, limit=args.limit))
            return _json([_dump(hit) for hit in drafts])
        if not (args.approve or args.reject) or args.revision is None:
            raise AxiomError("select --approve or --reject and pass the current --revision")
        return _json(_dump(engine.review(
            project, args.id, approve=args.approve, reviewer=args.reviewer,
            expected_revision=args.revision,
            expected_sha256=TypeAdapter(Digest).validate_python(args.sha256) if args.sha256 is not None else None,
            verification=Verification(args.verification) if args.verification else None,
        )))
    if command == "export":
        hits = engine.export_memories(project, lifecycle=_status_filter(args.status))
        snapshot = MemoryExport.model_validate({
            "project": project, "records": [_dump(hit) for hit in hits],
        }).model_dump_json(indent=2) + "\n"
        if args.output:
            output = args.output.expanduser().resolve()
            if output.is_relative_to(settings.vault) or output.is_relative_to(settings.state):
                raise AxiomError("write exports outside the vault and derived state")
            atomic_write(output, snapshot, replace=False)
            return _json({"exported": len(hits), "path": str(output)})
        return snapshot
    return _json(engine.rebuild_index(project).model_dump(mode="json"))


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        sys.stdout.write(_run(args))
    except ValidationError as error:
        for item in error.errors(include_input=False, include_url=False, include_context=False):
            location = ".".join(str(key) for key in item["loc"])
            print(f"axiom: {location or 'validation'}: {item['msg']}", file=sys.stderr)
        return 2
    except (AxiomError, OSError, UnicodeError, sqlite3.Error) as error:
        print(f"axiom: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
