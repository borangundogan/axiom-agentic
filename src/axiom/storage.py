"""Filesystem boundary for the AXIOM-owned portion of an Obsidian vault."""

from collections.abc import Iterator
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import stat
import tempfile
from uuid import UUID, uuid4

import yaml
from pydantic import TypeAdapter

from .models import Memory, NotePath, Settings

NAMESPACE = "AXIOM"
MARKER = ".axiom.json"
MAX_NOTE_BYTES = 500_000
MAX_SESSION_BYTES = 2_000_000


class AxiomError(ValueError):
    """An expected operator-facing error."""


def checked_path(root: Path, *parts: str) -> Path:
    path = root
    for part in parts:
        if part in {"", ".", ".."} or Path(part).name != part or "\\" in part or "\0" in part:
            raise AxiomError("invalid path component")
        path = path / part
        if path.is_symlink():
            raise AxiomError(f"symbolic link refused: {path.name}")
    return path


def read_limited(path: Path, limit: int) -> str:
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(path, flags), "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise AxiomError("expected a regular file")
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise AxiomError(f"file exceeds {limit:,} bytes")
    return data.decode("utf-8")


def sync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic_write(path: Path, text: str, *, replace: bool = True) -> None:
    fd, temporary = tempfile.mkstemp(prefix=".axiom-", dir=path.parent)
    temp_path = Path(temporary)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(text.encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        if replace:
            os.replace(temp_path, path)
        else:
            os.link(temp_path, path, follow_symlinks=False)
        sync_directory(path.parent)
    finally:
        temp_path.unlink(missing_ok=True)


class FrontmatterLoader(yaml.SafeLoader):
    def compose_node(self, parent, index):
        if self.check_event(yaml.AliasEvent):
            raise AxiomError("YAML aliases are unsupported")
        return super().compose_node(parent, index)

    def construct_mapping(self, node, deep=False):
        result = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, str) or key in result:
                raise AxiomError("YAML keys must be unique strings")
            result[key] = self.construct_object(value_node, deep=deep)
        return result


def encode_memory(memory: Memory) -> str:
    metadata = memory.model_dump(mode="json", exclude={"content"}, exclude_none=True)
    frontmatter = yaml.safe_dump(metadata, sort_keys=False, allow_unicode=True)
    return f"---\n{frontmatter}---\n\n{memory.content}\n"


def decode_memory(text: str) -> Memory:
    lines = text.split("\n")
    if lines[0].rstrip("\r") != "---":
        raise AxiomError("missing YAML frontmatter")
    boundary = next((i for i, line in enumerate(lines[1:], 1) if line.rstrip("\r") == "---"), None)
    if boundary is None:
        raise AxiomError("missing end of YAML frontmatter")
    data = yaml.load("\n".join(lines[1:boundary]), Loader=FrontmatterLoader)
    if not isinstance(data, dict) or "content" in data:
        raise AxiomError("expected record metadata in YAML and content in the Markdown body")
    return Memory.model_validate({**data, "content": "\n".join(lines[boundary + 1:])})


def navigation_path(vault: Path, name: str) -> Path:
    safe = TypeAdapter(NotePath).validate_python(name)
    return checked_path(vault, *Path(safe).parts)


def marker_id(vault: Path) -> UUID:
    marker = checked_path(vault, NAMESPACE, MARKER)
    try:
        data = json.loads(read_limited(marker, 2_048))
        if data.get("schema_version") != 1:
            raise AxiomError("unsupported vault marker version")
        return UUID(data["vault_id"])
    except (OSError, KeyError, AttributeError, TypeError, ValueError) as err:
        raise AxiomError("the vault has no valid AXIOM ownership marker") from err


def initialize(vault: Path, config: Path, *, state_root: Path | None = None,
               index_note: str | None = None, default_project: str | None = None) -> Settings:
    vault = vault.expanduser().resolve(strict=True)
    config = config.expanduser().absolute()
    state_root = (state_root or config.parent / "state").expanduser().resolve()
    if not vault.is_dir() or config.resolve().is_relative_to(vault):
        raise AxiomError("use an existing vault directory and an external config file")
    namespace = checked_path(vault, NAMESPACE)
    if config.exists() or config.is_symlink():
        settings = load_settings(config)
        if settings.vault != vault or marker_id(vault) != settings.vault_id:
            raise AxiomError("config already belongs to a different vault")
        if index_note is not None and settings.index_note != index_note:
            raise AxiomError("update index_note explicitly in the local config")
        if default_project is not None and settings.default_project != default_project:
            raise AxiomError("update default_project explicitly in the local config")
        if state_root / str(settings.vault_id) != settings.state:
            raise AxiomError("config already uses a different state directory")
        return settings

    vault_id = marker_id(vault) if namespace.exists() else uuid4()
    settings = Settings(vault=vault, state=state_root / str(vault_id), vault_id=vault_id,
                        index_note=index_note, default_project=default_project)
    if index_note and not navigation_path(vault, index_note).is_file():
        raise AxiomError("configured index note does not exist")
    config.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not namespace.exists():
        namespace.mkdir(mode=0o700)
        try:
            link = f"\nOpen the existing [[{index_note}]].\n" if index_note else ""
            atomic_write(namespace / "Start Here.md", f"# AXIOM\n{link}", replace=False)
            ownership = json.dumps({"schema_version": 1, "vault_id": str(vault_id)})
            atomic_write(namespace / MARKER, ownership + "\n", replace=False)
        except (OSError, AxiomError):
            for name in (MARKER, "Start Here.md"):
                (namespace / name).unlink(missing_ok=True)
            namespace.rmdir()
            raise
    elif marker_id(vault) != vault_id:
        raise AxiomError("the AXIOM namespace changed during initialization")
    atomic_write(config, settings.model_dump_json(indent=2) + "\n", replace=False)
    return settings


def load_settings(config: Path) -> Settings:
    settings = Settings.model_validate_json(read_limited(config.expanduser(), 32_000))
    if settings.vault.resolve() != settings.vault or settings.state.resolve() != settings.state:
        raise AxiomError("vault and state must use their resolved paths")
    return settings


@contextmanager
def _exclusive_lock(lock: Path) -> Iterator[None]:
    flags = os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(lock, flags, 0o600), "r+") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise AxiomError("expected a regular lock file")
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield


@contextmanager
def vault_lock(vault: Path, expected_id: UUID) -> Iterator[None]:
    if marker_id(vault) != expected_id:
        raise AxiomError("vault does not match the configured ownership marker")
    with _exclusive_lock(checked_path(vault, NAMESPACE, ".lock")):
        if marker_id(vault) != expected_id:
            raise AxiomError("vault changed while acquiring the lock")
        yield


@contextmanager
def service_lock(state: Path) -> Iterator[None]:
    """Keep cooperating service state in an owner-only directory outside the vault."""
    state.mkdir(parents=True, mode=0o700, exist_ok=True)
    if state.resolve() != state:
        raise AxiomError("service state must use its resolved path")
    info = state.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise AxiomError("service state must be private to the current user")
    with _exclusive_lock(checked_path(state, ".lock")):
        yield
