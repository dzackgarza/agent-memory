from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import tomllib
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from importlib import resources
from pathlib import Path

import tomli_w
import yaml

from agent_memory.models import (
    GlobalNoteMetadata,
    InspectExportFormat,
    InspectExportProfile,
    InspectLinkDirection,
    InspectOutputFormat,
    InspectPathKind,
    InspectStatsGroup,
    MemoryScope,
    MemoryType,
    MetadataValue,
    ProjectConfig,
    ProjectConfigFile,
    ProjectNoteMetadata,
    PromotedNoteMetadata,
    SearchScope,
)
from slugify import slugify

type JsonValue = None | bool | int | float | str | list[JsonValue] | dict[str, JsonValue]
JsonObject = dict[str, JsonValue]
IndexEntry = tuple[str, str, str]
ProjectRecord = dict[str, str]


@dataclass(frozen=True)
class DependencyCheck:
    name: str
    command: tuple[str, ...]
    install_instructions: str


OKF_VERSION = "0.1"
MARKDOWN_LINK_PATTERN = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
AGENTS_SECTION_START = "<!-- agent-memory:start -->"
AGENTS_SECTION_END = "<!-- agent-memory:end -->"
ZK_NOTEBOOK_DB_IGNORE = ".zk/notebook.db"
VAULT_GIT_USER_NAME = "agent-memory"
VAULT_GIT_USER_EMAIL = "agent-memory@localhost"
ROOT_INDEX_ENTRIES: tuple[IndexEntry, ...] = (("Global", "global/index.md", "Global memory shared across projects."),)
SYNC_REMOTE = "origin"
SYNC_REMOTE_BRANCH = "main"
SYNC_CONFLICT_PREFIX = "agent-memory/sync-conflict/"
SYNC_PR_TITLE = "Resolve agent-memory vault sync conflicts"
SYNC_STATE_FILE = "state.json"
SYSTEMD_USER_DIR = Path("~/.config/systemd/user").expanduser()
SYNC_BODY_TEMPLATE = """Failed command: {command}
Base: {base}
Remote: {remote}

stdout:
{stdout}

stderr:
{stderr}
"""

MEMORY_TYPE_DIRECTORIES: dict[MemoryType, str] = {
    MemoryType.DECISION: "decisions",
    MemoryType.TRAP: "traps",
    MemoryType.ADVICE: "advice",
    MemoryType.CONTEXT: "context",
    MemoryType.REFERENCE: "references",
    MemoryType.PLAN: "plans",
}

# The directory names for every memory type, in MemoryType enum order. This is the
# single source for both the global vault layout and the per-project layout.
MEMORY_TYPE_DIRECTORY_NAMES: tuple[str, ...] = tuple(MEMORY_TYPE_DIRECTORIES[memory_type] for memory_type in MemoryType)

# Canonical ordering of `agent-memory inspect` subcommands. The CLI layer drives command
# registration from this tuple and inspect_schema advertises it, so the command set has
# exactly one source of truth in the inner layer the CLI depends on.
INSPECT_COMMAND_NAMES: tuple[str, ...] = (
    "overview",
    "schema",
    "paths",
    "tree",
    "links",
    "outline",
    "stats",
    "recent",
    "export",
)


def index_descriptions(scope: MemoryScope) -> dict[str, str]:
    scope_word = scope.value.capitalize()
    return {MEMORY_TYPE_DIRECTORIES[memory_type]: f"{scope_word} {memory_type.value} memories." for memory_type in MemoryType}


VAULT_DIRECTORIES: tuple[Path, ...] = (
    *(Path("global") / name for name in MEMORY_TYPE_DIRECTORY_NAMES),
    Path("projects"),
    Path("inbox/unsorted"),
    Path("inbox/project"),
    Path("inbox/global"),
    Path("templates"),
    Path("_meta"),
)
BASIC_DEPENDENCIES: tuple[DependencyCheck, ...] = (
    DependencyCheck(
        "git",
        ("git", "--version"),
        "run `just setup` from the agent-memory checkout; manual install: install Git from your OS package manager.",
    ),
    DependencyCheck(
        "iwe",
        ("iwe", "--version"),
        "run `just setup` from the agent-memory checkout; manual install: run `cargo install iwe iwes iwec`.",
    ),
    DependencyCheck(
        "rg",
        ("rg", "--version"),
        "run `just setup` from the agent-memory checkout; manual install: run `cargo install ripgrep`.",
    ),
    DependencyCheck(
        "npx",
        ("npx", "--version"),
        "run `just setup` from the agent-memory checkout; manual install: install Node.js with npm/npx.",
    ),
    DependencyCheck(
        "@probelabs/probe",
        ("npx", "-y", "@probelabs/probe@latest", "--version"),
        "run `just setup` from the agent-memory checkout; manual install: run `npx -y @probelabs/probe@latest --version`.",
    ),
    DependencyCheck(
        "zk",
        ("zk", "--version"),
        "run `just setup` from the agent-memory checkout; manual install: install zk v0.15.5 to a directory on PATH.",
    ),
)
SYNC_DEPENDENCIES: tuple[DependencyCheck, ...] = (
    DependencyCheck(
        "git",
        ("git", "--version"),
        "run `just setup` from the agent-memory checkout; manual install: install Git from your OS package manager.",
    ),
    DependencyCheck(
        "systemctl",
        ("systemctl", "--version"),
        "run `just setup` from the agent-memory checkout; manual install: install systemd user support.",
    ),
    DependencyCheck(
        "gh",
        ("gh", "--version"),
        "run `just setup` from the agent-memory checkout; manual install: install GitHub CLI.",
    ),
)


@dataclass(frozen=True)
class StarterConfig:
    default_vault: Path
    default_vault_remote: str
    default_vault_branch: str
    global_scopes: tuple[str, ...]
    search_max_results: int
    search_max_tokens: int
    default_sync_interval: str
    sync_systemd_unit_name: str
    sync_systemd_timer_name: str
    sync_state_dir: Path


class ProjectNotInitializedError(RuntimeError):
    """Raised when a project command runs before project memory setup is done."""

    GUIDANCE = (
        "No project memory config found. Run `agent-memory maintain init-global --vault "
        "{default_vault}` once if the global vault does not exist, then run "
        "`agent-memory init project --vault <path-to-global-vault>` from this repository."
    )

    def __init__(self, default_vault: Path) -> None:
        super().__init__(self.GUIDANCE.format(default_vault=default_vault))


class DependencyError(RuntimeError):
    """Raised when a required external dependency is missing or failing."""

    def __init__(
        self,
        name: str,
        command: tuple[str, ...],
        install_instructions: str,
        stdout: str | None,
        stderr: str | None,
    ) -> None:
        self.name = name
        self.command = command
        self.install_instructions = install_instructions
        self.stdout = stdout
        self.stderr = stderr
        if stdout is None and stderr is None:
            message = f"Missing required dependency: {name}.\nInstall instructions: {install_instructions}"
        else:
            assert stdout is not None and stderr is not None, "dependency failure carries both stdout and stderr"
            message = "\n".join(
                [
                    f"Dependency check failed: {name}.",
                    f"Command: {' '.join(command)}",
                    f"Install instructions: {install_instructions}",
                    f"stdout: {stdout.strip()}",
                    f"stderr: {stderr.strip()}",
                ]
            )
        super().__init__(message)


@dataclass(frozen=True)
class SyncState:
    config_vault: Path
    timestamp: str
    status: str
    command: str
    base: str
    remote: str
    branch: str
    conflict_branch: str | None = None
    conflict_pr: str | None = None
    output_stdout: str | None = None
    output_stderr: str | None = None
    error: str | None = None


def starter_config() -> StarterConfig:
    payload = tomllib.loads(resources.files("agent_memory.defaults").joinpath("global.toml").read_text(encoding="utf-8"))
    default_vault = payload["default_vault"]
    default_vault_remote = payload["default_vault_remote"]
    default_vault_branch = payload["default_vault_branch"]
    global_scopes = payload["global_scopes"]
    search_max_results = payload["search_max_results"]
    search_max_tokens = payload["search_max_tokens"]
    default_sync_interval = payload["default_sync_interval"]
    sync_systemd_unit_name = payload["sync_systemd_unit_name"]
    sync_systemd_timer_name = payload["sync_systemd_timer_name"]
    sync_state_dir = payload["sync_state_dir"]
    assert isinstance(default_vault, str), "starter config default_vault must be a string"
    assert isinstance(default_vault_remote, str), "starter config default_vault_remote must be a string"
    assert isinstance(default_vault_branch, str), "starter config default_vault_branch must be a string"
    assert default_vault_branch.strip(), "starter config default_vault_branch must be nonempty"
    assert isinstance(global_scopes, list), "starter config global_scopes must be a list"
    assert all(isinstance(scope, str) for scope in global_scopes), "starter config global_scopes entries must be strings"
    assert isinstance(search_max_results, int), "starter config search_max_results must be an integer"
    assert isinstance(search_max_tokens, int), "starter config search_max_tokens must be an integer"
    assert isinstance(default_sync_interval, str), "starter config default_sync_interval must be a string"
    assert default_sync_interval.strip(), "starter config default_sync_interval must be nonempty"
    assert isinstance(sync_systemd_unit_name, str), "starter config sync_systemd_unit_name must be a string"
    assert sync_systemd_unit_name.strip(), "starter config sync_systemd_unit_name must be nonempty"
    assert isinstance(sync_systemd_timer_name, str), "starter config sync_systemd_timer_name must be a string"
    assert sync_systemd_timer_name.strip(), "starter config sync_systemd_timer_name must be nonempty"
    assert isinstance(sync_state_dir, str), "starter config sync_state_dir must be a string"
    assert search_max_results > 0, "starter config search_max_results must be positive"
    assert search_max_tokens > 0, "starter config search_max_tokens must be positive"
    return StarterConfig(
        default_vault=Path(default_vault).expanduser(),
        default_vault_remote=default_vault_remote,
        default_vault_branch=default_vault_branch,
        global_scopes=tuple(global_scopes),
        search_max_results=search_max_results,
        search_max_tokens=search_max_tokens,
        default_sync_interval=default_sync_interval,
        sync_systemd_unit_name=sync_systemd_unit_name,
        sync_systemd_timer_name=sync_systemd_timer_name,
        sync_state_dir=Path(sync_state_dir).expanduser(),
    )


def default_metadata_schema() -> JsonObject:
    payload = tomllib.loads(resources.files("agent_memory.defaults").joinpath("metadata_schema.toml").read_text(encoding="utf-8"))
    fields = payload["fields"]
    assert isinstance(fields, dict), "metadata schema config fields must be a table"
    schema: JsonObject = {}
    for name, entry in fields.items():
        assert isinstance(name, str), "metadata schema field names must be strings"
        assert isinstance(entry, dict), f"metadata schema field {name} must be a table"
        required = entry.get("required")
        field_type = entry.get("type")
        assert isinstance(required, bool), f"metadata schema field {name} required must be a boolean"
        assert isinstance(field_type, str), f"metadata schema field {name} type must be a string"
        record: JsonObject = {"required": required, "type": field_type}
        applies_to = entry.get("applies_to")
        if applies_to is not None:
            assert isinstance(applies_to, str), f"metadata schema field {name} applies_to must be a string"
            record["applies_to"] = applies_to
        schema[name] = record
    return schema


@dataclass(frozen=True)
class MemoryDocument:
    metadata: dict[str, MetadataValue]
    body: str


@dataclass(frozen=True)
class NoteRecord:
    key: str
    path: Path
    title: str
    memory_type: MemoryType
    scope: MemoryScope
    tags: tuple[str, ...]
    timestamp: str
    document: MemoryDocument


@dataclass(frozen=True)
class MemoryTransition:
    old_key: str
    new_key: str
    old_title: str
    new_title: str
    scope: MemoryScope
    memory_type: MemoryType
    source_path: Path
    destination_path: Path
    metadata: dict[str, MetadataValue]
    body: str
    description: str


@dataclass(frozen=True)
class LinkRecord:
    key: str
    path: Path
    title: str
    depth: int


LinkNeighborProvider = Callable[[ProjectConfig, str], tuple[str, ...]]


def init_global_vault(vault: Path) -> JsonObject:
    if not vault.exists():
        vault.mkdir(parents=True)
    else:
        assert vault.is_dir(), f"vault must be a directory: {vault}"
    if not (vault / ".git").is_dir():
        run_checked(["git", "init"], cwd=vault)
    run_checked(["git", "config", "--local", "init.defaultBranch", SYNC_REMOTE_BRANCH], cwd=vault)
    configure_vault_git(vault)
    set_vault_default_branch(vault, SYNC_REMOTE_BRANCH)
    configure_vault_remote(vault)
    write_expected_file(vault / ".gitignore", f"{ZK_NOTEBOOK_DB_IGNORE}\n")
    if not (vault / "index.md").exists():
        run_checked(["zk", "--no-input", "init", str(vault)], cwd=vault)
        run_checked(["iwe", "init"], cwd=vault)
        for relative_dir in VAULT_DIRECTORIES:
            (vault / relative_dir).mkdir(parents=True)
        write_new_file(
            vault / "index.md",
            render_memory(
                {"okf_version": OKF_VERSION},
                parent_index_body("Agent Memory Vault", ROOT_INDEX_ENTRIES),
            ),
        )
        write_new_file(
            vault / "global" / "index.md",
            render_memory(
                {"okf_version": OKF_VERSION},
                parent_index_body(
                    "Global Memory",
                    directory_index_entries(MEMORY_TYPE_DIRECTORY_NAMES, index_descriptions(MemoryScope.GLOBAL)),
                ),
            ),
        )
        write_section_indexes(vault / "global", MEMORY_TYPE_DIRECTORY_NAMES)
        write_new_file(vault / "_meta" / "projects.toml", tomli_w.dumps({"projects": []}))
        index_zk_notebook(vault)
        commit_vault_changes(vault, "Initialize agent-memory vault")
    return {"vault": str(vault)}


def set_vault_default_branch(vault: Path, branch: str) -> None:
    current = run_checked_optional(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=vault)
    if current.returncode != 0:
        run_checked(["git", "checkout", "-b", branch], cwd=vault)
        return
    current_branch = current.stdout.strip()
    if current_branch == "HEAD":
        run_checked(["git", "checkout", "-b", branch], cwd=vault)
        return
    if current_branch != branch:
        run_checked(["git", "branch", "-M", current_branch, branch], cwd=vault)


def configure_vault_remote(vault: Path) -> None:
    starter = starter_config()
    result = subprocess.run(
        ["git", "remote", "get-url", SYNC_REMOTE],
        cwd=vault,
        check=False,
        text=True,
        capture_output=True,
    )
    if result.returncode == 0:
        existing = result.stdout.strip()
        assert existing == starter.default_vault_remote, f"conflicting vault remote: {existing}"
        return
    if result.returncode not in (2, 128):
        raise RuntimeError(f"unexpected git remote get-url exit code for {SYNC_REMOTE}: {result.returncode}\nstdout: {result.stdout}\nstderr: {result.stderr}")
    run_checked(["git", "remote", "add", SYNC_REMOTE, starter.default_vault_remote], cwd=vault)


def init_project(vault: Path, cwd: Path) -> JsonObject:
    assert (vault / ".agents" / "memories" / "config.toml").is_file(), "vault must be initialized with agent-memory metadata"
    starter = starter_config()
    git_root = git_root_for(cwd)
    remote = git_remote(git_root)
    project_id = project_id_from_remote(remote)
    project_dir = vault / "projects" / project_id
    project_dir.mkdir(parents=True)
    write_new_file(
        project_dir / "index.md",
        render_memory(
            {"okf_version": OKF_VERSION},
            parent_index_body(
                project_id,
                directory_index_entries(
                    MEMORY_TYPE_DIRECTORY_NAMES,
                    index_descriptions(MemoryScope.PROJECT),
                ),
            ),
        ),
    )
    for directory in MEMORY_TYPE_DIRECTORY_NAMES:
        (project_dir / directory).mkdir()
    write_section_indexes(project_dir, MEMORY_TYPE_DIRECTORY_NAMES)
    append_index_link(
        vault / "index.md",
        project_id,
        f"projects/{project_id}/index.md",
        "Project memory bundle.",
    )

    config = ProjectConfig(
        vault=vault,
        project_id=project_id,
        project_root_strategy="git-root",
        global_scopes=starter.global_scopes,
        search_max_results=starter.search_max_results,
        search_max_tokens=starter.search_max_tokens,
    )
    write_new_file(git_root / ".agent-memory.toml", tomli_w.dumps(config.to_toml_payload()))
    write_agents_pointer(git_root, vault, project_id)
    append_project_record(
        vault / "_meta" / "projects.toml",
        {"project_id": project_id, "root": str(git_root), "remote": remote},
    )
    index_zk_notebook(vault)
    commit_vault_changes(vault, f"Register project {project_id}")
    return {
        "project_id": project_id,
        "vault": str(vault),
        "project_root": str(git_root),
    }


def add_memory(
    scope: MemoryScope,
    memory_type: MemoryType,
    title: str,
    content: str,
    cwd: Path,
) -> JsonObject:
    config = load_project_config(cwd)
    slug = memory_slug(title)
    directory = memory_directory(config, scope, memory_type)
    path = directory / f"{slug}.md"
    key = memory_key(config.vault, path)
    description = okf_description(content)
    metadata = note_metadata(config, scope, memory_type, title, description)
    body = f"# {title}\n\n{content}\n"
    write_new_memory(path, metadata, body)
    append_index_link(directory / "index.md", title, path.name, description)
    index_zk_notebook(config.vault)
    commit_vault_changes(config.vault, f"Record {scope.value} {memory_type.value} memory: {title}")
    return {"key": key, "path": str(path)}


def memory_transition(
    config: ProjectConfig,
    key: str,
    title: str | None,
    memory_type: MemoryType | None,
    content: str | None,
) -> MemoryTransition:
    source_path = config.vault / f"{key}.md"
    document = read_memory(source_path)
    old_title = metadata_string(document.metadata, "title")
    scope = MemoryScope(metadata_string(document.metadata, "scope"))
    old_type = MemoryType(metadata_string(document.metadata, "type"))
    new_title = title if title is not None else old_title
    new_type = memory_type if memory_type is not None else old_type
    body = updated_memory_body(document.body, new_title, content)
    description = okf_description(content if content is not None else body)
    metadata = note_metadata(config, scope, new_type, new_title, description)
    destination_path = memory_directory(config, scope, new_type) / f"{memory_slug(new_title)}.md"
    return MemoryTransition(
        old_key=key,
        new_key=memory_key(config.vault, destination_path),
        old_title=old_title,
        new_title=new_title,
        scope=scope,
        memory_type=new_type,
        source_path=source_path,
        destination_path=destination_path,
        metadata=metadata,
        body=body,
        description=description,
    )


def memory_slug(title: str) -> str:
    slug = slugify(title)
    assert slug, "title must produce a nonempty slug"
    return slug


def sync_memory_transition_indexes(transition: MemoryTransition) -> None:
    if transition.destination_path.parent == transition.source_path.parent:
        replace_index_link(
            transition.destination_path.parent / "index.md",
            transition.old_title,
            transition.new_title,
            transition.destination_path.name,
            transition.description,
        )
        return
    remove_index_link(transition.source_path.parent / "index.md", transition.old_title)
    append_index_link(
        transition.destination_path.parent / "index.md",
        transition.new_title,
        transition.destination_path.name,
        transition.description,
    )


def update_memory(
    key: str,
    title: str | None,
    memory_type: MemoryType | None,
    content: str | None,
    cwd: Path,
) -> JsonObject:
    assert title is not None or memory_type is not None or content is not None, "update requires at least one of --title, --type, or --content"
    config = load_project_config(cwd)
    transition = memory_transition(config, key, title, memory_type, content)
    if transition.new_key != transition.old_key:
        run_checked(["iwe", "rename", transition.old_key, transition.new_key], cwd=config.vault)
    write_memory(transition.destination_path, transition.metadata, transition.body)
    sync_memory_transition_indexes(transition)
    index_zk_notebook(config.vault)
    commit_vault_changes(
        config.vault,
        f"Update {transition.scope.value} {transition.memory_type.value} memory: {transition.new_title}",
    )
    return {"key": transition.new_key, "path": str(transition.destination_path)}


def delete_memory(key: str, cwd: Path) -> JsonObject:
    config = load_project_config(cwd)
    path = config.vault / f"{key}.md"
    document = read_memory(path)
    title = metadata_string(document.metadata, "title")
    remove_index_link(path.parent / "index.md", title)
    run_checked(["iwe", "delete", key, "-f", "keys"], cwd=config.vault)
    index_zk_notebook(config.vault)
    commit_vault_changes(config.vault, f"Delete memory: {title}")
    return {"deleted": key}


def search_memories(scope: SearchScope, query: str, cwd: Path) -> JsonObject:
    config = load_project_config(cwd)
    key_matches = key_search_records(config, scope, query)
    exact_matches = exact_content_records(config, scope, query)
    fuzzy_matches = fuzzy_content_records(config, scope, query)
    results = dedupe_records_by_key([*key_matches, *exact_matches, *fuzzy_matches])[: config.search_max_results]
    ranked_matches = search_content_ranked(scope, query, cwd)
    ranked_results = ranked_matches["results"]
    assert isinstance(ranked_results, list), "ranked search results must be a JSON list"
    return {
        "query": query,
        "scope": scope.value,
        "results": json_list(results),
        "key_matches": json_list(key_matches),
        "exact_content_matches": json_list(exact_matches),
        "fuzzy_content_matches": json_list(fuzzy_matches),
        "ranked_content_matches": ranked_results,
    }


def search_keys(scope: SearchScope, query: str, cwd: Path) -> JsonObject:
    config = load_project_config(cwd)
    return {
        "query": query,
        "scope": scope.value,
        "results": json_list(key_search_records(config, scope, query)),
    }


def search_content_exact(scope: SearchScope, query: str, cwd: Path) -> JsonObject:
    config = load_project_config(cwd)
    return {
        "query": query,
        "scope": scope.value,
        "results": json_list(exact_content_records(config, scope, query)),
    }


def search_metadata(
    scope: SearchScope,
    memory_type: MemoryType | None,
    tag: str | None,
    created_after: str | None,
    cwd: Path,
) -> JsonObject:
    config = load_project_config(cwd)
    created_after_datetime = parse_created_after(created_after)
    records = [
        metadata_search_record_json(record) for record in inspect_note_records(config, scope) if note_record_matches_metadata(record, memory_type, tag, created_after_datetime)
    ]
    return {
        "scope": scope.value,
        "results": json_list(records[: config.search_max_results]),
    }


def key_search_records(config: ProjectConfig, scope: SearchScope, query: str) -> list[JsonObject]:
    query_text = query.casefold()
    records: list[JsonObject] = []
    for record in inspect_note_records(config, scope):
        key_matches = query_text in record.key.casefold()
        title_matches = query_text in record.title.casefold()
        if key_matches or title_matches:
            json_record = note_record_json(record)
            json_record["source"] = "keys"
            records.append(json_record)
    return dedupe_records_by_key(records)[: config.search_max_results]


def exact_content_records(config: ProjectConfig, scope: SearchScope, query: str) -> list[JsonObject]:
    output = run_ripgrep_search(
        [
            "rg",
            "--line-number",
            "--with-filename",
            "--fixed-strings",
            query,
            *[str(root) for root in search_roots(config, scope)],
        ],
        cwd=config.vault,
    )
    records: list[JsonObject] = []
    for line in output.splitlines():
        path_text, line_number_text, text = line.split(":", 2)
        path = Path(path_text).resolve()
        records.append(
            {
                "key": memory_key(config.vault, path),
                "path": str(path),
                "line": int(line_number_text),
                "text": text,
                "source": "exact",
            }
        )
    return dedupe_records_by_key(records)[: config.search_max_results]


def zk_search_scope(config: ProjectConfig, scope: SearchScope, query: str) -> list[JsonObject]:
    results: list[JsonObject] = []
    for root in search_roots(config, scope):
        results.extend(
            zk_search_root(
                vault=config.vault,
                root=root,
                query=query,
                limit=config.search_max_results,
            )
        )
    return results


def fuzzy_content_records(config: ProjectConfig, scope: SearchScope, query: str) -> list[JsonObject]:
    return dedupe_records_by_key(zk_search_scope(config, scope, query))[: config.search_max_results]


def dedupe_records_by_key(records: Sequence[JsonObject]) -> list[JsonObject]:
    seen: set[str] = set()
    deduped: list[JsonObject] = []
    for record in records:
        key = record["key"]
        assert isinstance(key, str), "search records must include string keys"
        if key not in seen:
            seen.add(key)
            deduped.append(record)
    return deduped


def json_list(values: Sequence[JsonValue]) -> list[JsonValue]:
    # Widen a homogeneous JSON-value sequence to the list[JsonValue] shape required by
    # JsonObject slots. Sequence is covariant, so list[JsonObject] and list[str] inputs
    # satisfy Sequence[JsonValue]; the copy decouples the emitted payload from callers.
    return list(values)


def search_content_ranked(scope: SearchScope, query: str, cwd: Path) -> JsonObject:
    config = load_project_config(cwd)
    roots = search_roots(config, scope)
    per_root_tokens = config.search_max_tokens // len(roots)
    assert per_root_tokens > 0, "ranked content search token budget must cover every selected scope root"
    payloads = [
        probe_search_root(
            root=root,
            query=query,
            max_results=config.search_max_results,
            max_tokens=per_root_tokens,
            cwd=config.vault,
        )
        for root in roots
    ]
    return merge_probe_payloads(
        payloads,
        max_results=config.search_max_results,
        max_tokens=config.search_max_tokens,
    )


def search_content_fuzzy(scope: SearchScope, query: str, cwd: Path) -> JsonObject:
    config = load_project_config(cwd)
    records = zk_search_scope(config, scope, query)
    return {
        "query": query,
        "scope": scope.value,
        "results": json_list(records[: config.search_max_results]),
    }


def zk_search_root(vault: Path, root: Path, query: str, limit: int) -> list[JsonObject]:
    relative_root = root.relative_to(vault).as_posix()
    result = run_checked(
        [
            "zk",
            "--notebook-dir",
            str(vault),
            "--working-dir",
            str(vault),
            "list",
            relative_root,
            "--match",
            query,
            "--limit",
            str(limit),
            "--format",
            "jsonl",
            "--no-pager",
            "--quiet",
        ],
        cwd=vault,
    )
    records: list[JsonObject] = []
    for line in result.stdout.splitlines():
        records.append(zk_result_record(json.loads(line), vault=vault, root=root))
    return records


def zk_result_record(raw_record: JsonValue, vault: Path, root: Path) -> JsonObject:
    assert isinstance(raw_record, dict), "zk result must be a JSON object"
    abs_path_value = raw_record["absPath"]
    assert isinstance(abs_path_value, str), "zk result absPath must be a string"
    abs_path = Path(abs_path_value).resolve()
    abs_path.relative_to(root)
    title_value = raw_record["title"]
    assert isinstance(title_value, str), "zk result title must be a string"
    return {
        "key": memory_key(vault, abs_path),
        "path": str(abs_path),
        "title": title_value,
    }


def probe_search_root(
    root: Path,
    query: str,
    max_results: int,
    max_tokens: int,
    cwd: Path,
) -> JsonObject:
    result = run_checked(
        [
            "npx",
            "-y",
            "@probelabs/probe@latest",
            "search",
            query,
            str(root),
            "--format",
            "json",
            "--max-results",
            str(max_results),
            "--max-tokens",
            str(max_tokens),
        ],
        cwd=cwd,
    )
    decoded = json.loads(result.stdout)
    assert isinstance(decoded, dict), "probe search must emit a JSON object"
    return decoded


def merge_probe_payloads(
    payloads: Sequence[JsonObject],
    max_results: int,
    max_tokens: int,
) -> JsonObject:
    assert payloads, "probe payload merge requires at least one payload"
    results: list[JsonObject] = []
    skipped_files: list[JsonObject] = []
    total_bytes = 0
    total_tokens = 0
    versions: set[str] = set()
    for payload in payloads:
        results.extend(probe_results(payload))
        skipped_files.extend(probe_skipped_files(payload))
        limits = json_child(payload, "limits")
        total_bytes += json_int(limits, "total_bytes")
        total_tokens += json_int(limits, "total_tokens")
        version = payload["version"]
        assert isinstance(version, str), "probe version must be a string"
        versions.add(version)
    assert len(versions) == 1, "all probe payloads must come from the same Probe version"
    ranked_results = sorted(results, key=probe_score, reverse=True)[:max_results]
    return {
        "limits": {
            "max_bytes": None,
            "max_results": max_results,
            "max_tokens": max_tokens,
            "total_bytes": total_bytes,
            "total_tokens": total_tokens,
        },
        "results": json_list(ranked_results),
        "skipped_files": json_list(skipped_files),
        "summary": {
            "count": len(ranked_results),
            "total_bytes": total_bytes,
            "total_tokens": total_tokens,
        },
        "version": versions.pop(),
    }


def probe_results(payload: JsonObject) -> list[JsonObject]:
    raw_results = payload["results"]
    assert isinstance(raw_results, list), "probe results must be a list"
    results: list[JsonObject] = []
    for result in raw_results:
        assert isinstance(result, dict), "probe result entries must be JSON objects"
        results.append(result)
    return results


def probe_skipped_files(payload: JsonObject) -> list[JsonObject]:
    # Probe's JSON contract emits "skipped_files" only when it skips files under the
    # token budget; when nothing is skipped the key is omitted entirely. Absence is the
    # documented "no files skipped" outcome. A present key must be a real list of objects
    # or the payload is malformed and must fail loudly.
    raw_skipped = payload.get("skipped_files")
    if raw_skipped is None:
        assert "skipped_files" not in payload, "probe skipped_files must be a list, not null"
        return []
    assert isinstance(raw_skipped, list), "probe skipped files must be a list"
    skipped_files: list[JsonObject] = []
    for skipped_file in raw_skipped:
        assert isinstance(skipped_file, dict), "probe skipped-file entries must be JSON objects"
        skipped_files.append(skipped_file)
    return skipped_files


def probe_score(result: JsonObject) -> float:
    score = result["score"]
    assert isinstance(score, int | float), "probe result score must be numeric"
    assert not isinstance(score, bool), "probe result score must be numeric"
    return float(score)


def json_child(payload: JsonObject, key: str) -> JsonObject:
    child = payload[key]
    assert isinstance(child, dict), f"probe {key} must be a JSON object"
    return child


def json_int(payload: JsonObject, key: str) -> int:
    value = payload[key]
    assert isinstance(value, int), f"probe {key} must be an integer"
    assert not isinstance(value, bool), f"probe {key} must be an integer"
    return value


def retrieve_memory(key: str, cwd: Path) -> str:
    config = load_project_config(cwd)
    result = run_checked(["iwe", "retrieve", "-k", key], cwd=config.vault)
    return result.stdout


def squash_memory(key: str, depth: int, cwd: Path) -> str:
    assert depth > 0, f"squash depth must be positive: {depth}"
    config = load_project_config(cwd)
    result = run_checked(["iwe", "squash", key, "--depth", str(depth)], cwd=config.vault)
    return result.stdout


def split_memory(key: str, section: str, cwd: Path) -> JsonObject:
    config = load_project_config(cwd)
    source_document = read_memory(memory_path_for_key(config, key))
    source_title = metadata_string(source_document.metadata, "title")
    memory_type = MemoryType(metadata_string(source_document.metadata, "type"))
    scope = MemoryScope(metadata_string(source_document.metadata, "scope"))
    result = run_checked(["iwe", "extract", key, "--section", section, "-f", "keys"], cwd=config.vault)
    extracted_keys: list[str] = []
    for affected_key in result.stdout.splitlines():
        if affected_key == key:
            continue
        extracted_path = memory_path_for_key(config, affected_key)
        extracted_body = extracted_path.read_text(encoding="utf-8")
        title = first_heading_title(extracted_body)
        description = f"Extracted from {source_title}."
        write_memory(extracted_path, note_metadata(config, scope, memory_type, title, description), extracted_body)
        append_index_link(extracted_path.parent / "index.md", title, extracted_path.name, description)
        extracted_keys.append(affected_key)
    assert extracted_keys, "split must create at least one extracted memory"
    index_zk_notebook(config.vault)
    commit_vault_changes(config.vault, f"Split memory section: {section}")
    return {"key": key, "section": section, "output": result.stdout, "extracted": json_list(extracted_keys)}


def merge_memory(key: str, reference: str, cwd: Path) -> JsonObject:
    config = load_project_config(cwd)
    result = run_checked(["iwe", "inline", key, "--reference", reference, "-f", "keys"], cwd=config.vault)
    index_zk_notebook(config.vault)
    commit_vault_changes(config.vault, f"Merge memory reference: {reference}")
    return {"key": key, "reference": reference, "output": result.stdout}


def move_memory(key: str, destination: str, cwd: Path) -> JsonObject:
    config = load_project_config(cwd)
    assert destination.startswith("global/"), "move destination must be global"
    source_path = config.vault / f"{key}.md"
    assert source_path.is_file(), "memory to move must exist"
    destination_key = f"{destination}/{source_path.stem}"
    destination_path = config.vault / f"{destination_key}.md"
    assert destination_path.parent.is_dir(), "move destination directory must exist"

    source_document = read_memory(source_path)
    memory_type = MemoryType(metadata_string(source_document.metadata, "type"))
    title = metadata_string(source_document.metadata, "title")
    description = metadata_string(source_document.metadata, "description")
    run_checked(["iwe", "rename", key, destination_key], cwd=config.vault)

    moved_document = read_memory(destination_path)
    moved_metadata = PromotedNoteMetadata(
        type=memory_type,
        title=title,
        description=description,
        tags=okf_tags(MemoryScope.GLOBAL, memory_type, ("promoted",)),
        timestamp=okf_timestamp(),
        scope=MemoryScope.GLOBAL,
        origin_project_id=config.project_id,
    ).to_yaml_payload()
    write_memory(destination_path, moved_metadata, moved_document.body)
    append_index_link(
        destination_path.parent / "index.md",
        title,
        destination_path.name,
        description,
    )

    pointer_description = f"Promoted to {destination_key}."
    pointer_metadata = ProjectNoteMetadata(
        type=memory_type,
        title=title,
        description=pointer_description,
        tags=okf_tags(MemoryScope.PROJECT, memory_type, ("promotion-pointer",)),
        timestamp=okf_timestamp(),
        scope=MemoryScope.PROJECT,
        project_id=config.project_id,
    ).to_yaml_payload()
    pointer_body = f"# {title}\n\nPromoted to [[{destination_key}]].\n"
    assert source_path.parent.is_dir(), "project memory parent must be a directory"
    write_new_memory(source_path, pointer_metadata, pointer_body)
    replace_index_link(source_path.parent / "index.md", title, title, source_path.name, pointer_description)
    index_zk_notebook(config.vault)
    commit_vault_changes(config.vault, f"Move memory {key} to {destination_key}")
    return {"key": destination_key, "path": str(destination_path)}


def run_checked(args: Sequence[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, cwd=cwd, check=True, text=True, capture_output=True)


def run_checked_optional(args: Sequence[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, cwd=cwd, check=False, text=True, capture_output=True)


def check_dependency(dependency: DependencyCheck, cwd: Path) -> JsonObject:
    if shutil.which(dependency.command[0]) is None:
        raise DependencyError(
            dependency.name,
            dependency.command,
            dependency.install_instructions,
            None,
            None,
        )
    result = subprocess.run(dependency.command, cwd=cwd, check=False, text=True, capture_output=True)
    if result.returncode != 0:
        raise DependencyError(
            dependency.name,
            dependency.command,
            dependency.install_instructions,
            result.stdout,
            result.stderr,
        )
    return {"name": dependency.name, "command": list(dependency.command), "status": "ok"}


def basic_doctor(cwd: Path) -> JsonObject:
    dependencies = [check_dependency(dependency, cwd) for dependency in BASIC_DEPENDENCIES]
    return {
        "dependencies": json_list(dependencies),
        "tools": [dependency.name for dependency in BASIC_DEPENDENCIES],
    }


def systemd_unit_paths(starter: StarterConfig) -> tuple[Path, Path]:
    return (
        SYSTEMD_USER_DIR / f"{starter.sync_systemd_unit_name}.service",
        SYSTEMD_USER_DIR / f"{starter.sync_systemd_timer_name}.timer",
    )


def sync_state_file() -> Path:
    return starter_config().sync_state_dir / "state.json"


def command_result_error(stage: str, result: subprocess.CompletedProcess[str]) -> JsonObject:
    return {
        "stage": stage,
        "returncode": result.returncode,
        "stdout": result.stdout,
        "stderr": result.stderr,
    }


def missing_command_error(stage: str, command: str) -> JsonObject:
    return {
        "stage": stage,
        "returncode": None,
        "stdout": "",
        "stderr": f"missing required command: {command}",
    }


def systemd_timer_status(args: Sequence[str], stage: str, true_state: str, false_states: set[str]) -> JsonObject:
    result = run_checked_optional(args, cwd=Path.cwd())
    state = result.stdout.strip()
    if result.returncode == 0:
        return {"ok": True, "value": True, "state": state or true_state, "error": None}
    if state in false_states:
        return {"ok": True, "value": False, "state": state, "error": None}
    return {"ok": False, "value": None, "state": "error", "error": command_result_error(stage, result)}


def systemd_is_enabled(timer_name: str) -> JsonObject:
    return systemd_timer_status(
        ["systemctl", "--user", "is-enabled", f"{timer_name}.timer"],
        "systemd_is_enabled",
        "enabled",
        {"disabled"},
    )


def systemd_is_active(timer_name: str) -> JsonObject:
    return systemd_timer_status(
        ["systemctl", "--user", "is-active", f"{timer_name}.timer"],
        "systemd_is_active",
        "active",
        {"inactive"},
    )


def load_sync_state() -> dict[str, JsonObject]:
    state_file = sync_state_file()
    if not state_file.is_file():
        return {}
    loaded = json.loads(state_file.read_text(encoding="utf-8"))
    assert isinstance(loaded, dict), "sync state file must be a table"
    normalized: dict[str, JsonObject] = {}
    for vault_path, value in loaded.items():
        assert isinstance(vault_path, str), "sync state keys must be vault path strings"
        assert isinstance(value, dict), "sync state values must be objects"
        normalized[vault_path] = value
    return normalized


def write_sync_state(state: dict[str, JsonObject]) -> None:
    state_file = sync_state_file()
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps(state, indent=2), encoding="utf-8")


def set_sync_state(vault: Path, value: JsonObject) -> None:
    state = load_sync_state()
    state[str(vault.resolve())] = value
    write_sync_state(state)


def clear_sync_state(vault: Path) -> None:
    state = load_sync_state()
    state.pop(str(vault.expanduser().resolve()), None)
    write_sync_state(state)


def load_project_vault_or_none(cwd: Path) -> Path | None:
    try:
        return load_project_config(cwd).vault
    except ProjectNotInitializedError:
        return None


def status_sync(vault: Path | None) -> JsonObject:
    starter = starter_config()
    unit_path, timer_path = systemd_unit_paths(starter)
    record: JsonObject = {}
    if vault is not None:
        state = load_sync_state()
        state_key = str(vault.resolve())
        if state_key in state:
            record = state[state_key]
    details: JsonObject = {
        "unit": str(unit_path),
        "timer": str(timer_path),
        "vault": str(vault) if vault is not None else None,
        "origin": None,
        "branch": None,
        "clean": False,
        "installed": False,
        "enabled": False,
        "active": False,
        "interval": starter.default_sync_interval,
        "last_attempt_at": None,
        "last_success_at": None,
        "last_failure_at": None,
        "last_status": None,
        "conflict_branch": None,
        "conflict_pr": None,
        "last_error": None,
        "gh_auth": None,
        "systemd": None,
    }
    if vault is None:
        return details
    details["origin"] = sync_remote(vault)
    details["branch"] = git_branch(vault)
    details["clean"] = is_worktree_clean(vault)
    details["installed"] = unit_path.exists() and timer_path.exists()
    if details["installed"] is True:
        enabled = systemd_is_enabled(starter.sync_systemd_timer_name)
        active = systemd_is_active(starter.sync_systemd_timer_name)
    else:
        enabled = {"ok": True, "value": False, "state": "not_installed", "error": None}
        active = {"ok": True, "value": False, "state": "not_installed", "error": None}
    details["enabled"] = enabled["value"]
    details["active"] = active["value"]
    details["systemd"] = {"enabled": enabled, "active": active}
    for key in (
        "last_attempt_at",
        "last_success_at",
        "last_failure_at",
        "last_status",
        "conflict_branch",
        "conflict_pr",
        "last_error",
    ):
        details[key] = record.get(key)
    if details["branch"] is not None and str(details["branch"]).startswith(SYNC_CONFLICT_PREFIX):
        details["gh_auth"] = gh_auth_status()
    return details


def doctor(cwd: Path) -> JsonObject:
    basic = basic_doctor(cwd)
    config = load_project_config(cwd)
    git_root = git_root_for(cwd)
    assert (config.vault / ".zk" / "config.toml").is_file(), "vault must be initialized with zk"
    assert (config.vault / ".zk" / "templates" / "default.md").is_file(), "zk default template must exist"
    return {
        "vault": str(config.vault),
        "project_id": config.project_id,
        "project_root": str(git_root),
        "tools": basic["tools"],
        "dependencies": basic["dependencies"],
        "sync": status_sync(config.vault),
    }


def status(cwd: Path) -> JsonObject:
    basic = basic_doctor(cwd)
    vault = load_project_vault_or_none(cwd)
    return {
        "project_root": str(git_root_for(cwd)),
        "vault_initialized": vault is not None,
        "vault": str(vault) if vault is not None else None,
        "sync": status_sync(vault),
        "tools": basic["tools"],
        "dependencies": basic["dependencies"],
    }


def sync_install(vault: Path, interval: str, cwd: Path) -> JsonObject:
    assert _is_sync_interval(interval), f"invalid sync interval: {interval}"
    command = executable_path()
    check_dependency(SYNC_DEPENDENCIES[1], cwd)
    starter = starter_config()
    unit_path, timer_path = systemd_unit_paths(starter)
    assert not unit_path.exists(), f"systemd unit already exists: {unit_path}"
    assert not timer_path.exists(), f"systemd timer already exists: {timer_path}"
    resolved_vault = vault.expanduser().resolve()
    assert resolved_vault.is_dir(), f"vault does not exist: {resolved_vault}"
    assert not is_conflict_branch(resolved_vault), "cannot install sync while vault is on a conflict branch"
    unit_path.parent.mkdir(parents=True, exist_ok=True)
    timer_path.parent.mkdir(parents=True, exist_ok=True)
    unit_path.write_text(render_systemd_unit(starter.sync_systemd_unit_name, command, resolved_vault), encoding="utf-8")
    timer_path.write_text(render_systemd_timer(starter.sync_systemd_timer_name, starter.sync_systemd_unit_name, interval), encoding="utf-8")
    set_sync_state(resolved_vault, {"vault": str(resolved_vault), "interval": interval})
    run_checked(["systemctl", "--user", "daemon-reload"], cwd=cwd)
    return {"vault": str(resolved_vault), "unit": str(unit_path), "timer": str(timer_path), "interval": interval}


def sync_enable(cwd: Path) -> JsonObject:
    starter = starter_config()
    check_dependency(SYNC_DEPENDENCIES[1], cwd)
    run_checked(["systemctl", "--user", "enable", "--now", f"{starter.sync_systemd_timer_name}.timer"], cwd=cwd)
    return {"timer": f"{starter.sync_systemd_timer_name}.timer", "enabled": True}


def sync_disable(cwd: Path) -> JsonObject:
    starter = starter_config()
    check_dependency(SYNC_DEPENDENCIES[1], cwd)
    run_checked(["systemctl", "--user", "disable", "--now", f"{starter.sync_systemd_timer_name}.timer"], cwd=cwd)
    return {"timer": f"{starter.sync_systemd_timer_name}.timer", "enabled": False}


def sync_remove(vault: Path, cwd: Path) -> JsonObject:
    starter = starter_config()
    check_dependency(SYNC_DEPENDENCIES[1], cwd)
    unit_path, timer_path = systemd_unit_paths(starter)
    run_checked(["systemctl", "--user", "disable", "--now", f"{starter.sync_systemd_timer_name}.timer"], cwd=cwd)
    if timer_path.exists():
        timer_path.unlink()
    if unit_path.exists():
        unit_path.unlink()
    run_checked(["systemctl", "--user", "daemon-reload"], cwd=cwd)
    clear_sync_state(vault.expanduser())
    return {"installed": False, "unit": str(unit_path), "timer": str(timer_path), "vault": str(vault.expanduser())}


def sync_run(vault: Path, cwd: Path) -> JsonObject:
    target_vault = vault.expanduser().resolve()
    starter = starter_config()
    check_dependency(SYNC_DEPENDENCIES[0], cwd)
    assert target_vault.is_dir(), f"vault must be a directory: {target_vault}"
    assert is_vault_initialized(target_vault), "vault must be initialized"
    assert not is_vault_in_git_operation(target_vault), "vault has pending git operation state"
    assert not is_conflict_branch(target_vault), "vault is on an active sync-conflict branch"
    assert sync_branch_is_main(target_vault, starter.default_vault_branch), f"vault branch must be {starter.default_vault_branch}"
    remote = sync_remote(target_vault)
    branch = starter.default_vault_branch
    command = f"agent-memory sync run --vault {target_vault}"
    now = datetime.now(tz=UTC)
    had_commit = commit_if_dirty(target_vault)
    run_checked(["git", "fetch", "origin", branch], cwd=target_vault)
    rebase = run_checked_optional(["git", "rebase", f"{SYNC_REMOTE}/{branch}"], cwd=target_vault)
    if rebase.returncode == 0:
        push = run_checked_optional(["git", "push", remote, f"HEAD:{branch}"], cwd=target_vault)
        if push.returncode != 0:
            update_sync_state_on_failure(target_vault, command, branch, remote, now, push)
            raise RuntimeError(f"sync push failed: {push.stderr.strip() or push.stdout.strip()}")
        set_sync_state(
            target_vault,
            {
                "vault": str(target_vault),
                "interval": starter.default_sync_interval,
                "last_attempt_at": now.isoformat(),
                "last_success_at": now.isoformat(),
                "last_status": "success",
                "last_command": command,
                "conflict_branch": None,
                "conflict_pr": None,
                "remote": remote,
                "base": branch,
                "last_error": None,
            },
        )
        return {
            "status": "success",
            "vault": str(target_vault),
            "branch": branch,
            "remote": remote,
            "push_output": push.stdout.strip() if push.stdout else "",
            "had_commit": had_commit,
        }

    # Rebase conflict path: capture conflict context, create conflict branch, push and
    # open a PR against main.
    run_checked(["git", "rebase", "--abort"], cwd=target_vault)
    conflict_branch = f"{SYNC_CONFLICT_PREFIX}{now.strftime('%Y%m%dT%H%M%SZ')}"
    run_checked(["git", "checkout", "-B", conflict_branch], cwd=target_vault)
    conflict_push = run_checked_optional(["git", "push", remote, f"HEAD:{conflict_branch}"], cwd=target_vault)
    if conflict_push.returncode != 0:
        record_sync_failure(
            target_vault,
            command,
            branch,
            remote,
            now,
            "conflict_push_failed",
            command_result_error("conflict_branch_push", conflict_push),
            conflict_branch,
            None,
        )
        raise RuntimeError(f"sync conflict branch push failed: {conflict_push.stderr.strip() or conflict_push.stdout.strip()}")

    gh_error = gh_dependency_error(target_vault)
    if gh_error:
        record_sync_failure(target_vault, command, branch, remote, now, "conflict_pr_failed", gh_error, conflict_branch, None)
        raise RuntimeError(f"sync conflict PR creation unavailable: {gh_error['stderr']}")

    gh_auth = run_checked_optional(["gh", "auth", "status"], cwd=target_vault)
    if gh_auth.returncode != 0:
        record_sync_failure(
            target_vault,
            command,
            branch,
            remote,
            now,
            "conflict_pr_failed",
            command_result_error("gh_auth_status", gh_auth),
            conflict_branch,
            None,
        )
        raise RuntimeError(f"sync conflict PR auth failed: {gh_auth.stderr.strip() or gh_auth.stdout.strip()}")

    pr_result = create_conflict_pull_request(target_vault, conflict_branch, command, branch, remote, rebase.stdout, rebase.stderr)
    if pr_result.returncode != 0:
        record_sync_failure(
            target_vault,
            command,
            branch,
            remote,
            now,
            "conflict_pr_failed",
            command_result_error("gh_pr_create", pr_result),
            conflict_branch,
            None,
        )
        raise RuntimeError(f"sync conflict PR creation failed: {pr_result.stderr.strip() or pr_result.stdout.strip()}")
    pr_url = pr_result.stdout.strip()
    assert pr_url, "gh pr create returned an empty PR URL"
    set_sync_state(
        target_vault,
        {
            "vault": str(target_vault),
            "interval": starter.default_sync_interval,
            "last_attempt_at": now.isoformat(),
            "last_failure_at": now.isoformat(),
            "last_status": "conflict",
            "last_command": command,
            "remote": remote,
            "base": branch,
            "conflict_branch": conflict_branch,
            "conflict_pr": pr_url,
            "last_error": (rebase.stderr.strip() or rebase.stdout.strip()),
        },
    )
    raise RuntimeError(f"sync conflict detected on {target_vault}; created branch {conflict_branch}")


def create_conflict_pull_request(
    vault: Path,
    branch: str,
    command: str,
    base: str,
    remote: str,
    stdout: str,
    stderr: str,
) -> subprocess.CompletedProcess[str]:
    body = SYNC_BODY_TEMPLATE.format(
        command=command,
        base=base,
        remote=remote,
        stdout=stdout,
        stderr=stderr,
    )
    with tempfile.TemporaryDirectory() as directory:
        body_file = Path(directory) / "agent-memory-sync-conflict.md"
        body_file.write_text(body, encoding="utf-8")
        result = run_checked_optional(
            [
                "gh",
                "pr",
                "create",
                "--base",
                base,
                "--head",
                branch,
                "--title",
                SYNC_PR_TITLE,
                "--body-file",
                str(body_file),
            ],
            cwd=vault,
        )
    return result


def sync_remote(vault: Path) -> str:
    result = run_checked(["git", "remote", "get-url", SYNC_REMOTE], cwd=vault)
    return result.stdout.strip()


def is_vault_initialized(vault: Path) -> bool:
    return (vault / ".zk" / "config.toml").is_file()


def is_worktree_clean(vault: Path) -> bool:
    return not bool(run_checked(["git", "status", "--short"], cwd=vault).stdout.strip())


def is_vault_in_git_operation(vault: Path) -> bool:
    git_root = run_checked(["git", "rev-parse", "--show-toplevel"], cwd=vault).stdout.strip()
    lock_root = Path(git_root) / ".git"
    return (
        (lock_root / "MERGE_HEAD").is_file() or (lock_root / "CHERRY_PICK_HEAD").is_file() or (lock_root / "rebase-apply").is_file() or (lock_root / "rebase-merge").is_file()
    )


def sync_branch_is_main(vault: Path, expected: str) -> bool:
    return git_branch(vault) == expected


def git_branch(vault: Path) -> str:
    return run_checked(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=vault).stdout.strip()


def is_conflict_branch(vault: Path) -> bool:
    return git_branch(vault).startswith(SYNC_CONFLICT_PREFIX)


def commit_if_dirty(vault: Path) -> bool:
    if is_worktree_clean(vault):
        return False
    run_checked(["git", "add", "--all", "."], cwd=vault)
    run_checked(["git", "commit", "-m", "Sync local vault changes"], cwd=vault)
    return True


def update_sync_state_on_failure(
    vault: Path,
    command: str,
    base: str,
    remote: str,
    now: datetime,
    push: subprocess.CompletedProcess[str],
) -> None:
    set_sync_state(
        vault,
        {
            "vault": str(vault),
            "last_attempt_at": now.isoformat(),
            "last_failure_at": now.isoformat(),
            "last_status": "failed",
            "last_command": command,
            "remote": remote,
            "base": base,
            "conflict_branch": None,
            "conflict_pr": None,
            "last_error": command_result_error("push_main", push),
        },
    )


def record_sync_failure(
    vault: Path,
    command: str,
    base: str,
    remote: str,
    now: datetime,
    status_value: str,
    last_error: JsonObject,
    conflict_branch: JsonValue,
    conflict_pr: JsonValue,
) -> None:
    set_sync_state(
        vault,
        {
            "vault": str(vault),
            "last_attempt_at": now.isoformat(),
            "last_failure_at": now.isoformat(),
            "last_status": status_value,
            "last_command": command,
            "remote": remote,
            "base": base,
            "conflict_branch": conflict_branch,
            "conflict_pr": conflict_pr,
            "last_error": last_error,
        },
    )


def gh_dependency_error(cwd: Path) -> JsonObject:
    dependency = SYNC_DEPENDENCIES[2]
    if shutil.which(dependency.command[0]) is None:
        return missing_command_error("gh_dependency", dependency.command[0])
    result = run_checked_optional(dependency.command, cwd=cwd)
    if result.returncode != 0:
        return command_result_error("gh_dependency", result)
    return {}


def executable_path() -> str:
    executable = shutil.which("agent-memory")
    assert executable is not None, "agent-memory must be discoverable on PATH"
    return executable


def _is_sync_interval(value: str) -> bool:
    return bool(re.fullmatch(r"\d+[smhd]", value))


def render_systemd_unit(unit_name: str, command: str, vault: Path) -> str:
    return (
        "[Unit]\n"
        "Description=agent-memory vault auto-sync service\n"
        "\n"
        "[Service]\n"
        "Type=oneshot\n"
        f"ExecStart={command} sync run --vault {vault}\n"
        "\n"
        "[Install]\n"
        "WantedBy=default.target\n"
    )


def render_systemd_timer(timer_name: str, unit_name: str, interval: str) -> str:
    return (
        "[Unit]\n"
        "Description=agent-memory vault auto-sync timer\n"
        "\n"
        "[Timer]\n"
        "OnBootSec=2min\n"
        f"OnUnitActiveSec={interval}\n"
        "Persistent=true\n"
        f"Unit={unit_name}.service\n"
        "\n"
        "[Install]\n"
        "WantedBy=timers.target\n"
    )


def gh_auth_status() -> str:
    result = run_checked_optional(["gh", "auth", "status"], cwd=Path.cwd())
    return result.stdout.strip() if result.returncode == 0 else result.stderr.strip()


def commit_vault_changes(vault: Path, message: str) -> None:
    run_checked(["git", "add", "--all", "."], cwd=vault)
    run_checked(["git", "commit", "-m", message], cwd=vault)


def configure_vault_git(vault: Path) -> None:
    run_checked(["git", "config", "--local", "core.hooksPath", ""], cwd=vault)
    run_checked(["git", "config", "user.name", VAULT_GIT_USER_NAME], cwd=vault)
    run_checked(["git", "config", "user.email", VAULT_GIT_USER_EMAIL], cwd=vault)


def index_zk_notebook(vault: Path) -> None:
    run_checked(
        [
            "zk",
            "--notebook-dir",
            str(vault),
            "--working-dir",
            str(vault),
            "index",
            "--quiet",
        ],
        cwd=vault,
    )


def write_new_file(path: Path, content: str) -> None:
    assert not path.exists(), f"refusing to overwrite {path}"
    path.write_text(content, encoding="utf-8")


def write_expected_file(path: Path, content: str) -> None:
    if path.exists():
        assert path.read_text(encoding="utf-8") == content, f"refusing to overwrite {path}"
        return
    path.write_text(content, encoding="utf-8")


def agents_pointer_section(vault: Path, project_id: str) -> str:
    add_examples = "".join(f"agent-memory add --scope project --type {memory_type.value} --title <title> --content <content>\n" for memory_type in MemoryType)
    return (
        f"{AGENTS_SECTION_START}\n"
        "# Agent memory\n\n"
        f"This repository uses the central agent memory vault at `{vault}`.\n\n"
        f"Project memory key: `projects/{project_id}/index`.\n\n"
        "Before changing architecture, search both project and global memory:\n\n"
        "```bash\n"
        'agent-memory search --scope both "<task or subsystem>"\n'
        "```\n\n"
        "Record durable repo-specific lessons with:\n\n"
        "```bash\n"
        f"{add_examples}"
        "```\n\n"
        "Use `agent-memory retrieve <key>`, `agent-memory update <key>`, and `agent-memory delete <key>` for memory CRUD.\n\n"
        "Move reusable lessons during maintenance with:\n\n"
        "```bash\n"
        "agent-memory maintain move <key> --to global/advice\n"
        "```\n"
        f"{AGENTS_SECTION_END}\n"
    )


def write_agents_pointer(project_root: Path, vault: Path, project_id: str) -> None:
    agents_path = project_root / "AGENTS.md"
    section = agents_pointer_section(vault, project_id)
    if not agents_path.exists():
        write_new_file(agents_path, section)
        return

    existing = agents_path.read_text(encoding="utf-8")
    has_start = AGENTS_SECTION_START in existing
    has_end = AGENTS_SECTION_END in existing
    assert has_start == has_end, f"malformed agent-memory AGENTS section in {agents_path}"
    if has_start:
        prefix, marked = existing.split(AGENTS_SECTION_START, 1)
        _, suffix = marked.split(AGENTS_SECTION_END, 1)
        agents_path.write_text(f"{prefix}{section}{suffix}", encoding="utf-8")
        return

    separator = "\n\n" if existing.strip() else ""
    agents_path.write_text(f"{existing.rstrip()}{separator}{section}", encoding="utf-8")


def write_section_indexes(root: Path, sections: Sequence[str]) -> None:
    for section in sections:
        write_new_file(
            root / section / "index.md",
            render_memory({"okf_version": OKF_VERSION}, leaf_index_body(section_title(section))),
        )


def parent_index_body(title: str, entries: Sequence[IndexEntry]) -> str:
    assert entries, "parent index must include at least one child"
    links = "\n\n".join(okf_index_entry(*entry) for entry in entries)
    return f"# {title}\n\n# Subdirectories\n\n{links}\n"


def leaf_index_body(title: str) -> str:
    return f"# {title}\n\n# Concepts\n"


def section_title(section: str) -> str:
    return section.replace("-", " ").title()


def directory_index_entries(
    children: Sequence[str],
    descriptions: dict[str, str],
) -> list[IndexEntry]:
    return [(section_title(child), f"{child}/index.md", descriptions[child]) for child in children]


def okf_index_entry(title: str, target: str, description: str) -> str:
    assert target.endswith(".md"), "OKF index links must target markdown files"
    return f"* [{title}]({target}) - {description}"


def okf_timestamp() -> str:
    return f"{date.today().isoformat()}T00:00:00Z"


def okf_description(content: str) -> str:
    content_lines = content.strip().splitlines()
    assert content_lines, "note content must provide an OKF description"
    return content_lines[0]


def okf_tags(
    scope: MemoryScope,
    memory_type: MemoryType,
    extra_tags: Sequence[str],
) -> list[str]:
    return [scope.value, memory_type.value, *extra_tags]


def append_index_link(index_path: Path, title: str, target: str, description: str) -> None:
    assert index_path.is_file(), "parent index must exist before linking"
    with index_path.open("a", encoding="utf-8") as index_file:
        index_file.write("\n" + okf_index_entry(title, target, description) + "\n")


def locate_index_link(index_path: Path, title: str) -> tuple[list[str], int]:
    assert index_path.is_file(), "index must exist before editing a link"
    # IWE rewrites the OKF bullet marker to "-" when it renames linked notes, so an
    # entry may start with either bullet. This is the single owner of that contract.
    link_prefixes = (f"* [{title}](", f"- [{title}](")
    lines = index_path.read_text(encoding="utf-8").splitlines()
    matching_indexes = [index for index, line in enumerate(lines) if any(line.startswith(prefix) for prefix in link_prefixes)]
    assert len(matching_indexes) == 1, "index must contain exactly one link for the title"
    return lines, matching_indexes[0]


def replace_index_link(index_path: Path, existing_title: str, new_title: str, target: str, description: str) -> None:
    lines, entry_start = locate_index_link(index_path, existing_title)
    lines[entry_start] = okf_index_entry(new_title, target, description)
    index_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def remove_index_link(index_path: Path, title: str) -> None:
    lines, entry_start = locate_index_link(index_path, title)
    del lines[entry_start]
    index_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


FRONTMATTER_REPAIR_HINT = (
    " Fix the note frontmatter immediately, then rerun the command. "
    "To inspect the required metadata contract, run `agent-memory inspect schema --format json`. "
    "If you believe the tool is broken or this diagnostic should be more helpful, file an issue: "
    "https://github.com/dzackgarza/agent-memory/issues."
)


def frontmatter_error(problem: str, *, path: Path | None = None) -> str:
    if path is None:
        return problem
    return f"{path}: {problem}.{FRONTMATTER_REPAIR_HINT}"


def metadata_string(metadata: dict[str, MetadataValue], key: str, *, path: Path | None = None) -> str:
    assert key in metadata, frontmatter_error(f"frontmatter missing required field {key}", path=path)
    value = metadata[key]
    assert isinstance(value, str), frontmatter_error(f"frontmatter field {key} must be a string", path=path)
    return value


def updated_memory_body(current_body: str, title: str, content: str | None) -> str:
    if content is not None:
        return f"# {title}\n\n{content}\n"
    lines = current_body.splitlines(keepends=True)
    assert lines, "memory body must not be empty"
    assert lines[0].startswith("# "), "memory body must begin with a level-one title"
    lines[0] = f"# {title}\n"
    return "".join(lines)


def git_root_for(cwd: Path) -> Path:
    result = run_checked(["git", "rev-parse", "--show-toplevel"], cwd=cwd)
    root = Path(result.stdout.strip())
    assert root.is_dir(), "git root must be a directory"
    return root


def git_remote(git_root: Path) -> str:
    result = run_checked(["git", "remote", "get-url", "origin"], cwd=git_root)
    remote = result.stdout.strip()
    assert remote, "git origin remote must be configured"
    return remote


def project_id_from_remote(remote: str) -> str:
    stripped = remote.removesuffix(".git")
    is_ssh_remote = stripped.startswith("git@github.com:")
    is_https_remote = stripped.startswith("https://github.com/")
    assert is_ssh_remote or is_https_remote, f"unsupported remote URL: {remote}"
    repository = stripped.removeprefix("git@github.com:") if is_ssh_remote else stripped.removeprefix("https://github.com/")
    parts = repository.split("/")
    assert len(parts) == 2, "GitHub remote must have owner and repository"
    owner, repo = parts
    assert owner and repo, "GitHub remote owner and repository must be nonempty"
    return f"github.com__{owner}__{repo}"


def load_project_config(cwd: Path) -> ProjectConfig:
    git_root = git_root_for(cwd)
    config_path = git_root / ".agent-memory.toml"
    if not config_path.is_file():
        raise ProjectNotInitializedError(starter_config().default_vault)
    raw = ProjectConfigFile.model_validate(tomllib.loads(config_path.read_text(encoding="utf-8")))
    return ProjectConfig.from_file_payload(raw)


def append_project_record(projects_file: Path, record: ProjectRecord) -> None:
    records = load_project_records(projects_file)
    records.append(record)
    projects_file.write_text(tomli_w.dumps({"projects": records}), encoding="utf-8")


def load_project_records(projects_file: Path) -> list[ProjectRecord]:
    raw = tomllib.loads(projects_file.read_text(encoding="utf-8"))
    projects = raw["projects"]
    assert isinstance(projects, list), "project index must contain a projects list"
    records: list[ProjectRecord] = []
    for project in projects:
        assert isinstance(project, dict), "project index entries must be tables"
        project_id = project["project_id"]
        root = project["root"]
        remote = project["remote"]
        assert isinstance(project_id, str)
        assert isinstance(root, str)
        assert isinstance(remote, str)
        records.append({"project_id": project_id, "root": root, "remote": remote})
    return records


def scope_root(config: ProjectConfig, scope: MemoryScope) -> Path:
    roots = {
        MemoryScope.PROJECT: config.vault / "projects" / config.project_id,
        MemoryScope.GLOBAL: config.vault / "global",
    }
    return roots[scope]


# Search scopes resolve to one or both memory scopes. The order for BOTH is a contract:
# content search (search_roots) walks project-then-global, while inspection
# (inspect_root_paths) reports global-then-project so that overview/tree roots list the
# shared global vault first. Parameterizing the order keeps that difference explicit
# instead of forking the dispatch table four ways.
def search_scope_memory_scopes(scope: SearchScope, *, both_order: tuple[MemoryScope, MemoryScope]) -> tuple[MemoryScope, ...]:
    scopes = {
        SearchScope.PROJECT: (MemoryScope.PROJECT,),
        SearchScope.GLOBAL: (MemoryScope.GLOBAL,),
        SearchScope.BOTH: both_order,
    }
    return scopes[scope]


CONTENT_SCOPE_ORDER: tuple[MemoryScope, MemoryScope] = (MemoryScope.PROJECT, MemoryScope.GLOBAL)
INSPECT_SCOPE_ORDER: tuple[MemoryScope, MemoryScope] = (MemoryScope.GLOBAL, MemoryScope.PROJECT)


def memory_directory(config: ProjectConfig, scope: MemoryScope, memory_type: MemoryType) -> Path:
    return scope_root(config, scope) / MEMORY_TYPE_DIRECTORIES[memory_type]


def note_metadata(
    config: ProjectConfig,
    scope: MemoryScope,
    memory_type: MemoryType,
    title: str,
    description: str,
) -> dict[str, MetadataValue]:
    timestamp = okf_timestamp()
    if scope is MemoryScope.PROJECT:
        return ProjectNoteMetadata(
            type=memory_type,
            title=title,
            description=description,
            tags=okf_tags(scope, memory_type, ()),
            timestamp=timestamp,
            scope=MemoryScope.PROJECT,
            project_id=config.project_id,
        ).to_yaml_payload()
    assert scope is MemoryScope.GLOBAL, f"unsupported note scope: {scope}"
    return GlobalNoteMetadata(
        type=memory_type,
        title=title,
        description=description,
        tags=okf_tags(scope, memory_type, ()),
        timestamp=timestamp,
        scope=MemoryScope.GLOBAL,
    ).to_yaml_payload()


def run_ripgrep_search(args: Sequence[str], cwd: Path) -> str:
    result = subprocess.run(args, cwd=cwd, check=False, text=True, capture_output=True)
    if result.returncode == 0:
        return result.stdout
    assert result.returncode == 1, f"ripgrep search failed with exit code {result.returncode}: {result.stderr}"
    assert result.stdout == ""
    assert result.stderr == ""
    return ""


def search_roots(config: ProjectConfig, scope: SearchScope) -> tuple[Path, ...]:
    return tuple(scope_root(config, memory_scope) for memory_scope in search_scope_memory_scopes(scope, both_order=CONTENT_SCOPE_ORDER))


def memory_key(vault: Path, path: Path) -> str:
    return path.relative_to(vault).with_suffix("").as_posix()


def memory_files(config: ProjectConfig, scope: SearchScope) -> tuple[Path, ...]:
    return tuple(path for directory in memory_note_directories(config, scope) for path in sorted(directory.glob("*.md")) if path.name != "index.md")


def memory_note_directories(config: ProjectConfig, scope: SearchScope) -> tuple[Path, ...]:
    scope_order = search_scope_memory_scopes(scope, both_order=CONTENT_SCOPE_ORDER)
    return tuple(memory_directory(config, memory_scope, memory_type) for memory_scope in scope_order for memory_type in MemoryType)


def inspect_note_records(config: ProjectConfig, scope: SearchScope) -> tuple[NoteRecord, ...]:
    return tuple(note_record_for_path(config, path) for path in memory_files(config, scope))


def note_record_for_path(config: ProjectConfig, path: Path) -> NoteRecord:
    document = read_memory(path)
    scope_text = metadata_string(document.metadata, "scope", path=path)
    scope_values = tuple(scope.value for scope in MemoryScope)
    assert scope_text in scope_values, frontmatter_error(
        f"frontmatter field scope must be one of {scope_values}; got {scope_text!r}",
        path=path,
    )
    stored_scope = MemoryScope(scope_text)
    layout_scope = MemoryScope(inspect_scope_for_path(config, path))
    assert stored_scope is layout_scope, frontmatter_error(
        f"frontmatter field scope {stored_scope.value!r} must match vault layout {layout_scope.value!r}",
        path=path,
    )
    assert "tags" in document.metadata, frontmatter_error("frontmatter missing required field tags", path=path)
    tags = document.metadata["tags"]
    assert isinstance(tags, list), frontmatter_error("frontmatter field tags must be a string list", path=path)
    assert all(isinstance(tag_value, str) for tag_value in tags), frontmatter_error(
        "frontmatter field tags must be a string list",
        path=path,
    )
    type_text = metadata_string(document.metadata, "type", path=path)
    type_values = tuple(memory_type.value for memory_type in MemoryType)
    assert type_text in type_values, frontmatter_error(
        f"frontmatter field type must be one of {type_values}; got {type_text!r}",
        path=path,
    )
    return NoteRecord(
        key=memory_key(config.vault, path),
        path=path,
        title=metadata_string(document.metadata, "title", path=path),
        memory_type=MemoryType(type_text),
        scope=stored_scope,
        tags=tuple(tags),
        timestamp=metadata_string(document.metadata, "timestamp", path=path),
        document=document,
    )


def note_record_matches_metadata(
    record: NoteRecord,
    memory_type: MemoryType | None,
    tag: str | None,
    created_after: datetime | None,
) -> bool:
    return (
        (memory_type is None or record.memory_type is memory_type)
        and (tag is None or tag in record.tags)
        and (created_after is None or parse_memory_timestamp(record.timestamp) > created_after)
    )


def note_record_core(record: NoteRecord) -> JsonObject:
    return {
        "key": record.key,
        "path": str(record.path),
        "title": record.title,
        "type": record.memory_type.value,
    }


def note_record_json(record: NoteRecord) -> JsonObject:
    return {
        **note_record_core(record),
        "scope": record.scope.value,
        "tags": json_list(record.tags),
        "timestamp": record.timestamp,
    }


def metadata_search_record_json(record: NoteRecord) -> JsonObject:
    return {
        **note_record_core(record),
        "tags": json_list(record.tags),
        "timestamp": record.timestamp,
    }


def note_path_record_json(record: NoteRecord) -> JsonObject:
    return {
        **note_record_core(record),
        "scope": record.scope.value,
    }


def parse_created_after(value: str | None) -> datetime | None:
    if value is None:
        return None
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    assert parsed.tzinfo is not None, "created-after must include timezone information"
    return parsed


def parse_memory_timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    assert parsed.tzinfo is not None, "memory timestamp must include timezone information"
    return parsed


def write_new_memory(path: Path, metadata: dict[str, MetadataValue], body: str) -> None:
    write_new_file(path, render_memory(metadata, body))


def write_memory(path: Path, metadata: dict[str, MetadataValue], body: str) -> None:
    path.write_text(render_memory(metadata, body), encoding="utf-8")


def render_memory(metadata: dict[str, MetadataValue], body: str) -> str:
    frontmatter = yaml.safe_dump(metadata, sort_keys=False)
    return f"---\n{frontmatter}---\n{body}"


def read_memory(path: Path) -> MemoryDocument:
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    assert lines, frontmatter_error("memory must start with frontmatter", path=path)
    assert lines[0].strip() == "---", frontmatter_error("memory must start with frontmatter", path=path)
    closing_index = next((index for index, line in enumerate(lines[1:], start=1) if line.strip() == "---"), None)
    assert closing_index is not None, frontmatter_error("frontmatter must close with ---", path=path)
    parsed = yaml.safe_load("".join(lines[1:closing_index]))
    assert isinstance(parsed, dict), frontmatter_error("frontmatter must be a mapping", path=path)
    metadata: dict[str, MetadataValue] = {}
    for key, value in parsed.items():
        assert isinstance(key, str), frontmatter_error("frontmatter keys must be strings", path=path)
        if isinstance(value, datetime):
            assert key == "timestamp", frontmatter_error("only timestamp may be parsed as a YAML datetime", path=path)
            assert value.tzinfo is not None, frontmatter_error(
                "frontmatter field timestamp must include timezone information",
                path=path,
            )
            metadata[key] = value.isoformat().replace("+00:00", "Z")
        elif isinstance(value, list):
            assert all(isinstance(item, str) for item in value), frontmatter_error(
                f"frontmatter field {key} must be a string list",
                path=path,
            )
            metadata[key] = value
        else:
            assert isinstance(value, str | bool), frontmatter_error(
                f"frontmatter field {key} must be a string, boolean, datetime, or string list",
                path=path,
            )
            metadata[key] = value
    body = "".join(lines[closing_index + 1 :])
    return MemoryDocument(metadata=metadata, body=body)


def inspect_overview(
    *,
    scope: SearchScope,
    output_format: InspectOutputFormat,
    cwd: Path,
) -> JsonObject:
    assert output_format is InspectOutputFormat.JSON, "inspect overview currently emits JSON"
    config = load_project_config(cwd)
    notes = inspect_note_records(config, scope)
    indexes = inspect_index_records(config, scope)
    return {
        "vault": str(config.vault),
        "project_id": config.project_id,
        "scope": scope.value,
        "roots": json_list(inspect_root_keys(config, scope)),
        "totals": {
            "notes": len(notes),
            "indexes": len(indexes),
        },
        "notes_by_scope": inspect_counts([note.scope.value for note in notes]),
        "notes_by_type": inspect_counts([note.memory_type.value for note in notes]),
    }


def inspect_schema(*, output_format: InspectOutputFormat) -> JsonObject:
    assert output_format is InspectOutputFormat.JSON, "inspect schema currently emits JSON"
    metadata_schema = default_metadata_schema()
    return {
        "commands": {"inspect": list(INSPECT_COMMAND_NAMES)},
        "scopes": [scope.value for scope in SearchScope],
        "memory_types": [memory_type.value for memory_type in MemoryType],
        "path_kinds": [kind.value for kind in InspectPathKind],
        "link_directions": [direction.value for direction in InspectLinkDirection],
        "stats_groups": [group.value for group in InspectStatsGroup],
        "export_profiles": [profile.value for profile in InspectExportProfile],
        "formats": {
            "inspect": [InspectOutputFormat.JSON.value],
            "export": [InspectExportFormat.GRAPH_JSON.value],
        },
        "metadata_fields": list(metadata_schema),
        "metadata_schema": metadata_schema,
    }


def inspect_paths(
    *,
    scope: SearchScope,
    kind: InspectPathKind,
    output_format: InspectOutputFormat,
    cwd: Path,
) -> JsonObject:
    assert output_format is InspectOutputFormat.JSON, "inspect paths currently emits JSON"
    config = load_project_config(cwd)
    root_records = inspect_root_records(config, scope)
    index_records = inspect_index_records(config, scope)
    note_records = inspect_path_note_records(config, scope)
    records_by_kind = {
        InspectPathKind.ROOTS: root_records,
        InspectPathKind.INDEXES: index_records,
        InspectPathKind.NOTES: note_records,
        InspectPathKind.ALL: (*root_records, *index_records, *note_records),
    }
    return {
        "scope": scope.value,
        "kind": kind.value,
        "paths": json_list(records_by_kind[kind]),
    }


def inspect_tree(
    *,
    scope: SearchScope,
    depth: int,
    output_format: InspectOutputFormat,
    cwd: Path,
) -> JsonObject:
    assert output_format is InspectOutputFormat.JSON, "inspect tree currently emits JSON"
    assert depth >= 0, "inspect tree depth must be nonnegative"
    config = load_project_config(cwd)
    roots = [inspect_tree_node(config, key, depth) for key in inspect_root_keys(config, scope)]
    return {"scope": scope.value, "depth": depth, "roots": json_list(roots)}


def inspect_links(
    *,
    key: str,
    direction: InspectLinkDirection,
    depth: int,
    output_format: InspectOutputFormat,
    cwd: Path,
) -> JsonObject:
    assert output_format is InspectOutputFormat.JSON, "inspect links currently emits JSON"
    assert depth >= 0, "inspect links depth must be nonnegative"
    config = load_project_config(cwd)
    path = memory_path_for_key(config, key)
    records = link_records_for_direction(config, path, depth, direction)
    return {
        "key": key,
        "direction": direction.value,
        "depth": depth,
        "links": json_list([link_record_json(record) for record in records]),
    }


def inspect_outline(
    *,
    key: str,
    output_format: InspectOutputFormat,
    cwd: Path,
) -> JsonObject:
    assert output_format is InspectOutputFormat.JSON, "inspect outline currently emits JSON"
    config = load_project_config(cwd)
    path = memory_path_for_key(config, key)
    document = read_memory(path)
    return {
        "key": key,
        "path": str(path),
        "headings": json_list(markdown_headings(document.body)),
    }


def inspect_stats(
    *,
    scope: SearchScope,
    group: InspectStatsGroup,
    output_format: InspectOutputFormat,
    cwd: Path,
) -> JsonObject:
    assert output_format is InspectOutputFormat.JSON, "inspect stats currently emits JSON"
    config = load_project_config(cwd)
    notes = inspect_note_records(config, scope)
    counts_by_group = {
        InspectStatsGroup.TYPE: inspect_counts([note.memory_type.value for note in notes]),
        InspectStatsGroup.SCOPE: inspect_counts([note.scope.value for note in notes]),
        InspectStatsGroup.DAY: inspect_day_counts(notes),
    }
    return {"scope": scope.value, "by": group.value, "counts": counts_by_group[group]}


def inspect_recent(
    *,
    scope: SearchScope,
    since: str,
    output_format: InspectOutputFormat,
    cwd: Path,
) -> JsonObject:
    assert output_format is InspectOutputFormat.JSON, "inspect recent currently emits JSON"
    since_datetime = parse_memory_timestamp(since)
    config = load_project_config(cwd)
    records = [record for record in inspect_note_records(config, scope) if parse_memory_timestamp(record.timestamp) > since_datetime]
    records.sort(key=lambda record: record.timestamp, reverse=True)
    return {"scope": scope.value, "since": since, "results": json_list([note_record_json(record) for record in records])}


def inspect_export(
    *,
    scope: SearchScope,
    profile: InspectExportProfile,
    output_format: InspectExportFormat,
    cwd: Path,
) -> JsonObject:
    assert output_format is InspectExportFormat.GRAPH_JSON, "inspect export currently emits graph-json"
    config = load_project_config(cwd)
    paths = inspect_markdown_paths(config, scope)
    path_by_key = {memory_key(config.vault, path): path for path in paths}
    nodes = [inspect_export_node(config, key, path, profile) for key, path in sorted(path_by_key.items())]
    edges: list[JsonObject] = []
    for key, path in sorted(path_by_key.items()):
        for target in outgoing_link_keys(config, path):
            if target in path_by_key:
                edges.append({"source": key, "target": target})
    return {
        "scope": scope.value,
        "profile": profile.value,
        "format": output_format.value,
        "nodes": json_list(nodes),
        "edges": json_list(edges),
    }


def inspect_root_paths(config: ProjectConfig, scope: SearchScope) -> tuple[Path, ...]:
    return tuple(scope_root(config, memory_scope) for memory_scope in search_scope_memory_scopes(scope, both_order=INSPECT_SCOPE_ORDER))


def inspect_root_keys(config: ProjectConfig, scope: SearchScope) -> tuple[str, ...]:
    return tuple(memory_key(config.vault, root / "index.md") for root in inspect_root_paths(config, scope))


def inspect_root_records(config: ProjectConfig, scope: SearchScope) -> tuple[JsonObject, ...]:
    return tuple(
        {
            "key": memory_key(config.vault, root / "index.md"),
            "path": str(root / "index.md"),
            "scope": inspect_scope_for_path(config, root / "index.md"),
        }
        for root in inspect_root_paths(config, scope)
    )


def inspect_markdown_paths(config: ProjectConfig, scope: SearchScope) -> tuple[Path, ...]:
    paths: list[Path] = []
    for root in inspect_root_paths(config, scope):
        for path in sorted(root.rglob("*.md")):
            paths.append(path)
    return tuple(paths)


def inspect_index_records(config: ProjectConfig, scope: SearchScope) -> tuple[JsonObject, ...]:
    records: list[JsonObject] = []
    for path in inspect_markdown_paths(config, scope):
        if path.name != "index.md":
            continue
        document = read_memory(path)
        records.append(
            {
                "key": memory_key(config.vault, path),
                "path": str(path),
                "title": first_heading_title(document.body),
                "scope": inspect_scope_for_path(config, path),
            }
        )
    return tuple(records)


def inspect_path_note_records(config: ProjectConfig, scope: SearchScope) -> tuple[JsonObject, ...]:
    return tuple(note_path_record_json(record) for record in inspect_note_records(config, scope))


def inspect_counts(values: Sequence[str]) -> JsonObject:
    counts = Counter(values)
    return {key: counts[key] for key in sorted(counts)}


def inspect_day_counts(records: Sequence[NoteRecord]) -> JsonObject:
    counts = Counter(parse_memory_timestamp(record.timestamp).date().isoformat() for record in records)
    return {key: counts[key] for key in sorted(counts)}


def inspect_scope_for_path(config: ProjectConfig, path: Path) -> str:
    relative = path.relative_to(config.vault)
    scopes = {
        "global": MemoryScope.GLOBAL.value,
        "projects": MemoryScope.PROJECT.value,
    }
    return scopes[relative.parts[0]]


def memory_path_for_key(config: ProjectConfig, key: str) -> Path:
    path = config.vault / f"{key}.md"
    assert path.is_file(), f"memory key does not exist: {key}"
    return path


def first_heading_title(markdown: str) -> str:
    headings = [line[2:].strip() for line in markdown.splitlines() if line.startswith("# ")]
    assert headings, "markdown document must contain a top-level heading"
    title = headings[0]
    assert title, "heading title must be nonempty"
    return title


def markdown_headings(markdown: str) -> tuple[JsonObject, ...]:
    headings: list[JsonObject] = []
    for line_number, line in enumerate(markdown.splitlines(), start=1):
        stripped = line.lstrip()
        marker_length = len(stripped) - len(stripped.lstrip("#"))
        if marker_length == 0:
            continue
        assert marker_length <= 6, "markdown heading level must be between 1 and 6"
        assert stripped[marker_length : marker_length + 1] == " ", "markdown heading marker must be followed by a space"
        title = stripped[marker_length + 1 :].strip()
        assert title, "markdown heading title must be nonempty"
        headings.append({"level": marker_length, "title": title, "line": line_number})
    return tuple(headings)


def outgoing_link_keys(config: ProjectConfig, path: Path) -> tuple[str, ...]:
    text = path.read_text(encoding="utf-8")
    keys: list[str] = []
    for match in MARKDOWN_LINK_PATTERN.finditer(text):
        target = match.group(1).split("#", 1)[0]
        assert target.endswith(".md"), f"markdown link target must point to a Markdown file: {target}"
        target_path = (path.parent / target).resolve()
        vault = config.vault.resolve()
        assert target_path.is_relative_to(vault), f"markdown link leaves memory vault: {target}"
        keys.append(target_path.relative_to(vault).with_suffix("").as_posix())
    return tuple(keys)


def incoming_link_keys(config: ProjectConfig, target_key: str) -> tuple[str, ...]:
    keys: list[str] = []
    for path in inspect_markdown_paths(config, SearchScope.BOTH):
        source_key = memory_key(config.vault, path)
        if source_key == target_key:
            continue
        if target_key in outgoing_link_keys(config, path):
            keys.append(source_key)
    return tuple(sorted(keys))


def inspect_tree_node(config: ProjectConfig, key: str, depth: int) -> JsonObject:
    path = memory_path_for_key(config, key)
    document = read_memory(path)
    children: list[JsonObject] = []
    if depth > 0:
        for child_key in outgoing_link_keys(config, path):
            children.append(inspect_tree_node(config, child_key, depth - 1))
    return {
        "key": key,
        "path": str(path),
        "title": inspect_title_for_document(document),
        "children": json_list(children),
    }


def inspect_title_for_document(document: MemoryDocument) -> str:
    if "title" in document.metadata:
        return metadata_string(document.metadata, "title")
    return first_heading_title(document.body)


def link_records_for_direction(
    config: ProjectConfig,
    path: Path,
    depth: int,
    direction: InspectLinkDirection,
) -> tuple[LinkRecord, ...]:
    if direction is InspectLinkDirection.CHILDREN:
        return child_link_records(config, path, depth)
    if direction is InspectLinkDirection.PARENTS:
        return parent_link_records(config, path, depth)
    assert direction is InspectLinkDirection.BOTH, f"unsupported link traversal direction: {direction}"
    return tuple(dedupe_link_records((*parent_link_records(config, path, depth), *child_link_records(config, path, depth))))


def child_link_records(config: ProjectConfig, path: Path, depth: int) -> tuple[LinkRecord, ...]:
    return traverse_link_records(config, path, depth, child_link_keys)


def parent_link_records(config: ProjectConfig, path: Path, depth: int) -> tuple[LinkRecord, ...]:
    return traverse_link_records(config, path, depth, parent_link_keys)


def child_link_keys(config: ProjectConfig, current_key: str) -> tuple[str, ...]:
    return outgoing_link_keys(config, memory_path_for_key(config, current_key))


def parent_link_keys(config: ProjectConfig, current_key: str) -> tuple[str, ...]:
    return incoming_link_keys(config, current_key)


def traverse_link_records(
    config: ProjectConfig,
    path: Path,
    depth: int,
    neighbor_provider: LinkNeighborProvider,
) -> tuple[LinkRecord, ...]:
    if depth == 0:
        return ()
    start_key = memory_key(config.vault, path)
    records: list[LinkRecord] = []
    frontier = [(start_key, 0)]
    seen = {start_key}
    while frontier:
        current_key, current_depth = frontier.pop(0)
        if current_depth == depth:
            continue
        for related_key in neighbor_provider(config, current_key):
            if related_key not in seen:
                seen.add(related_key)
                related_path = memory_path_for_key(config, related_key)
                related_document = read_memory(related_path)
                record_depth = current_depth + 1
                records.append(LinkRecord(related_key, related_path, inspect_title_for_document(related_document), record_depth))
                frontier.append((related_key, record_depth))
    return tuple(records)


def dedupe_link_records(records: Sequence[LinkRecord]) -> list[LinkRecord]:
    deduped: dict[str, LinkRecord] = {}
    for record in records:
        if record.key not in deduped:
            deduped[record.key] = record
    return [deduped[key] for key in sorted(deduped)]


def link_record_json(record: LinkRecord) -> JsonObject:
    return {
        "key": record.key,
        "path": str(record.path),
        "title": record.title,
        "depth": record.depth,
    }


def inspect_export_node(
    config: ProjectConfig,
    key: str,
    path: Path,
    profile: InspectExportProfile,
) -> JsonObject:
    document = read_memory(path)
    node: JsonObject = {
        "key": key,
        "path": str(path),
        "title": inspect_title_for_document(document),
        "scope": inspect_scope_for_path(config, path),
    }
    if "type" in document.metadata:
        node["type"] = metadata_string(document.metadata, "type")
    if profile is InspectExportProfile.MAP:
        return node
    if profile is InspectExportProfile.CONTEXT:
        node["content"] = document.body
        return node
    assert profile is InspectExportProfile.ARCHIVE, f"unsupported inspect export profile: {profile}"
    node["metadata"] = {key: json_metadata_value(value) for key, value in sorted(document.metadata.items())}
    node["content"] = document.body
    return node


def json_metadata_value(value: MetadataValue) -> JsonValue:
    if isinstance(value, str | bool):
        return value
    return json_list(value)
