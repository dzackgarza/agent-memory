from __future__ import annotations

import json
import os
import re
import runpy
import subprocess
import sys
import tempfile
import tomllib
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass
from datetime import UTC, datetime
from io import StringIO
from pathlib import Path

import pytest
import yaml

from agent_memory import operations
from agent_memory.cli import app as agent_memory_app
from agent_memory.cli import main as cli_main
from agent_memory.models import MemoryType
from agent_memory.operations import (
    OKF_VERSION,
    SYNC_CONFLICT_PREFIX,
    DependencyCheck,
    DependencyError,
    ProjectNotInitializedError,
    basic_doctor,
    check_dependency,
    merge_probe_payloads,
    update_memory,
)
from agent_memory.operations import load_project_config as operations_load_project_config


@pytest.fixture
def isolated_sync_state_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    state_file = tmp_path / "agent-memory-sync-state.json"
    monkeypatch.setattr(operations, "sync_state_file", lambda: state_file)
    return state_file


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def just_value(name: str) -> str:
    return subprocess.run(
        ["just", "--justfile", str(PROJECT_ROOT / "justfile"), "--evaluate", name],
        check=True,
        text=True,
        capture_output=True,
    ).stdout.strip()


ZK_VERSION = just_value("ZK_VERSION")
ZK_ASSET = just_value("ZK_ASSET")
ZK_BIN_DIR = Path(tempfile.mkdtemp(prefix="agent-memory-zk-"))


def ensure_zk_binary() -> Path:
    # Fetch the real zk binary the integration tests put on PATH. This runs lazily on
    # first use (from agent_memory_env), not at module import: keeping the gh release download
    # out of collection means a zk-org/zk release-asset change or a GitHub outage breaks
    # the runs that actually need zk, fail-loud via check=True, instead of breaking
    # collection of the whole module. Idempotent: a present binary is reused.
    zk_path = ZK_BIN_DIR / "zk"
    if zk_path.is_file():
        return zk_path
    subprocess.run(
        [
            "gh",
            "release",
            "download",
            ZK_VERSION,
            "--repo",
            "zk-org/zk",
            "--pattern",
            ZK_ASSET,
            "--dir",
            str(ZK_BIN_DIR),
        ],
        check=True,
        text=True,
        capture_output=True,
    )
    subprocess.run(
        ["tar", "-xzf", str(ZK_BIN_DIR / ZK_ASSET), "-C", str(ZK_BIN_DIR)],
        check=True,
        text=True,
        capture_output=True,
    )
    assert zk_path.is_file()
    return zk_path


type JsonValue = None | bool | int | float | str | list[JsonValue] | dict[str, JsonValue]
type JsonObject = dict[str, JsonValue]
type JsonArray = list[JsonValue]


@dataclass(frozen=True)
class CliWorkspace:
    repo: Path
    vault: Path
    project_id: str


@dataclass(frozen=True)
class GitRepo:
    path: Path
    project_id: str


def run_agent_memory_process(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    command = ["agent-memory", *args]
    command_env = agent_memory_env()
    original_cwd = Path.cwd()
    original_argv = sys.argv.copy()
    original_env = os.environ.copy()
    stdout = StringIO()
    stderr = StringIO()
    try:
        os.chdir(cwd)
        os.environ.clear()
        os.environ.update(command_env)
        sys.argv = command
        with redirect_stdout(stdout), redirect_stderr(stderr):
            basic_doctor(cwd)
            returncode = agent_memory_app(list(args), exit_on_error=False, result_action="return_int_as_exit_code_else_zero")
    except Exception as exc:
        returncode = 1
        stderr.write(f"{type(exc).__name__}: {exc}\n")
    finally:
        os.chdir(original_cwd)
        sys.argv = original_argv
        os.environ.clear()
        os.environ.update(original_env)
    assert isinstance(returncode, int), "cyclopts return_int_as_exit_code_else_zero must yield an int"
    return subprocess.CompletedProcess(command, returncode, stdout.getvalue(), stderr.getvalue())


def run_agent_memory(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    result = run_agent_memory_process(cwd, *args)
    if result.returncode != 0:
        raise subprocess.CalledProcessError(result.returncode, result.args, result.stdout, result.stderr)
    return result


def run_agent_memory_subprocess(cwd: Path, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    command_env = env if env is not None else agent_memory_env()
    command_env["PYTHONPATH"] = str(PROJECT_ROOT / "src")
    return subprocess.run(
        [sys.executable, "-m", "agent_memory", *args],
        cwd=cwd,
        env=command_env,
        text=True,
        capture_output=True,
    )


def run_agent_memory_module(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    result = run_agent_memory_subprocess(cwd, *args)
    if result.returncode != 0:
        raise subprocess.CalledProcessError(result.returncode, result.args, result.stdout, result.stderr)
    return result


def agent_memory_env() -> dict[str, str]:
    ensure_zk_binary()
    env = os.environ.copy()
    env["PATH"] = f"{ZK_BIN_DIR}:{env['PATH']}"
    return env


def agent_memory_env_with_fake_gh(tmp_path: Path) -> dict[str, str]:
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    gh_log = tmp_path / "gh.log"
    fake_gh = fake_bin / "gh"
    fake_gh.write_text(
        f"""#!/usr/bin/env sh
log_file={gh_log}
if [ \"$1\" = \"--version\" ]; then
  echo \"gh version 2.40.0\"
  exit 0
fi
if [ \"$1\" = \"pr\" ] && [ \"$2\" = \"create\" ]; then
  printf '%s\\n' \"$@\" > \"$log_file\"
  echo \"https://github.com/example/repo/pulls/123\"
  exit 0
fi
if [ \"$1\" = \"auth\" ] && [ \"$2\" = \"status\" ]; then
  echo \"auth status (fake)\"
  exit 0
fi
exit 1
""",
        encoding="utf-8",
    )
    fake_gh.chmod(0o755)
    env = agent_memory_env()
    env["PATH"] = f"{fake_bin}:{env['PATH']}"
    return env


def agent_memory_env_with_failing_gh_pr(tmp_path: Path) -> dict[str, str]:
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_gh = fake_bin / "gh"
    fake_gh.write_text(
        """#!/usr/bin/env sh
if [ "$1" = "--version" ]; then
  echo "gh version 2.40.0"
  exit 0
fi
if [ "$1" = "auth" ] && [ "$2" = "status" ]; then
  echo "auth status (fake)"
  exit 0
fi
if [ "$1" = "pr" ] && [ "$2" = "create" ]; then
  echo "gh pr create failed intentionally" >&2
  exit 17
fi
exit 1
""",
        encoding="utf-8",
    )
    fake_gh.chmod(0o755)
    env = agent_memory_env()
    env["PATH"] = f"{fake_bin}:{env['PATH']}"
    return env


def git_hash(ref: str, repo: Path) -> str:
    result = subprocess.run(["git", "-C", str(repo), "rev-parse", ref], check=True, text=True, capture_output=True)
    return result.stdout.strip()


def git_remote_url(vault: Path, remote: str = "origin") -> str:
    return subprocess.run(
        ["git", "-C", str(vault), "remote", "get-url", remote],
        check=True,
        text=True,
        capture_output=True,
    ).stdout.strip()


def create_bare_remote(remote_path: Path) -> None:
    subprocess.run(["git", "init", "--bare", str(remote_path)], check=True, text=True, capture_output=True)


def set_git_identity(workspace: Path, *, name: str = "agent-memory", email: str = "agent-memory@example.com") -> None:
    subprocess.run(
        ["git", "-C", str(workspace), "config", "user.name", name],
        check=True,
        text=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(workspace), "config", "user.email", email],
        check=True,
        text=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(workspace), "config", "core.hooksPath", ""],
        check=True,
        text=True,
        capture_output=True,
    )


def set_vault_remote(vault: Path, remote: str | Path) -> None:
    subprocess.run(
        ["git", "-C", str(vault), "remote", "set-url", "origin", str(remote)],
        check=True,
        text=True,
        capture_output=True,
    )


def push_vault_to_remote(vault: Path) -> None:
    subprocess.run(["git", "-C", str(vault), "push", "origin", "main"], check=True, text=True, capture_output=True)


def prepare_conflicting_sync_vault(tmp_path: Path) -> tuple[CliWorkspace, Path]:
    workspace = initialized_workspace(tmp_path)
    remote = tmp_path / "remote.git"
    create_bare_remote(remote)
    set_vault_remote(workspace.vault, remote)
    push_vault_to_remote(workspace.vault)

    remote_actor = tmp_path / "remote-actor"
    subprocess.run(
        ["git", "clone", "-b", "main", str(remote), str(remote_actor)],
        check=True,
        text=True,
        capture_output=True,
    )
    set_git_identity(remote_actor)
    remote_index = remote_actor / "index.md"
    remote_index.write_text(
        remote_index.read_text(encoding="utf-8").replace(
            "# Agent Memory Vault\n",
            "# Agent Memory Vault\nRemote title\n",
        ),
        encoding="utf-8",
    )
    subprocess.run(["git", "-C", str(remote_actor), "add", "index.md"], check=True, text=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(remote_actor), "commit", "-m", "Remote conflicting edit"],
        check=True,
        text=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(remote_actor), "push", "origin", "main"],
        check=True,
        text=True,
        capture_output=True,
    )

    local_index = workspace.vault / "index.md"
    local_index.write_text(
        local_index.read_text(encoding="utf-8").replace(
            "# Agent Memory Vault\n",
            "# Agent Memory Vault\nLocal title\n",
        ),
        encoding="utf-8",
    )
    subprocess.run(["git", "-C", str(workspace.vault), "add", "index.md"], check=True, text=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(workspace.vault), "commit", "-m", "Local conflicting edit"],
        check=True,
        text=True,
        capture_output=True,
    )
    return workspace, remote


def git_remote_head(remote: Path, branch: str = "main") -> str:
    ref = (
        subprocess.run(
            ["git", "ls-remote", str(remote), f"refs/heads/{branch}"],
            check=True,
            text=True,
            capture_output=True,
        )
        .stdout.strip()
        .split()[0]
    )
    return ref


def sync_state_for(vault: Path) -> JsonObject:
    raw_state = operations.load_sync_state()
    return raw_state.get(str(vault.resolve()), {})


def inspect_tree_keys(node: JsonObject) -> set[str]:
    key = json_string(node["key"])
    children = json_array(node["children"])
    keys = {key}
    for child in children:
        keys.update(inspect_tree_keys(json_object(child)))
    return keys


def init_git_repo(repo: Path) -> str:
    subprocess.run(["git", "init"], cwd=repo, check=True, text=True, capture_output=True)
    subprocess.run(
        [
            "git",
            "remote",
            "add",
            "origin",
            "git@github.com:dzackgarza/example-memory.git",
        ],
        cwd=repo,
        check=True,
        text=True,
        capture_output=True,
    )
    return "github.com__dzackgarza__example-memory"


def git_status_lines(repo: Path) -> set[str]:
    result = subprocess.run(
        ["git", "-C", str(repo), "status", "--short"],
        check=True,
        text=True,
        capture_output=True,
    )
    return set(result.stdout.splitlines())


def git_commit_subjects(repo: Path) -> list[str]:
    result = subprocess.run(
        ["git", "-C", str(repo), "log", "--format=%s"],
        check=True,
        text=True,
        capture_output=True,
    )
    return result.stdout.splitlines()


def git_tracked_files(repo: Path) -> set[str]:
    result = subprocess.run(
        ["git", "-C", str(repo), "ls-files"],
        check=True,
        text=True,
        capture_output=True,
    )
    return set(result.stdout.splitlines())


def parse_json_stdout(result: subprocess.CompletedProcess[str]) -> JsonObject:
    decoded: JsonValue = json.loads(result.stdout)
    return json_object(decoded)


def json_object(value: JsonValue) -> JsonObject:
    assert isinstance(value, dict)
    return value


def json_array(value: JsonValue) -> JsonArray:
    assert isinstance(value, list)
    return value


def json_string(value: JsonValue) -> str:
    assert isinstance(value, str)
    return value


def json_records(payload: JsonObject, key: str) -> list[JsonObject]:
    return [json_object(record) for record in json_array(payload[key])]


def records_by_key(payload: JsonObject, key: str) -> dict[str, JsonObject]:
    return {json_string(record["key"]): record for record in json_records(payload, key)}


def probe_result_files(result: JsonObject) -> set[Path]:
    records = json_array(result["results"])
    files: set[Path] = set()
    for record in records:
        record_object = json_object(record)
        files.add(Path(json_string(record_object["file"])).resolve())
    return files


def result_keys(result: JsonObject) -> set[str]:
    records = json_array(result["results"])
    keys: set[str] = set()
    for record in records:
        record_object = json_object(record)
        keys.add(json_string(record_object["key"]))
    return keys


def load_project_config(repo: Path) -> dict[str, object]:
    return tomllib.loads((repo / ".agent-memory.toml").read_text())


def initialized_git_repo(tmp_path: Path) -> GitRepo:
    repo = tmp_path / "repo"
    repo.mkdir()
    return GitRepo(path=repo, project_id=init_git_repo(repo))


def initialized_project_workspace(tmp_path: Path, git_repo: GitRepo) -> CliWorkspace:
    vault = tmp_path / "vault"
    run_agent_memory(tmp_path, "maintain", "init-global", "--vault", str(vault))
    run_agent_memory(git_repo.path, "init", "project", "--vault", str(vault))
    return CliWorkspace(repo=git_repo.path, vault=vault, project_id=git_repo.project_id)


def initialized_workspace(tmp_path: Path) -> CliWorkspace:
    return initialized_project_workspace(tmp_path, initialized_git_repo(tmp_path))


def initialized_workspace_with_agents(tmp_path: Path, agents_text: str) -> CliWorkspace:
    git_repo = initialized_git_repo(tmp_path)
    (git_repo.path / "AGENTS.md").write_text(agents_text, encoding="utf-8")
    return initialized_project_workspace(tmp_path, git_repo)


def add_cli_memory(
    workspace: CliWorkspace,
    *,
    scope: str,
    memory_type: str,
    title: str,
    content: str,
) -> JsonObject:
    return parse_json_stdout(
        run_agent_memory(
            workspace.repo,
            "add",
            "--scope",
            scope,
            "--type",
            memory_type,
            "--title",
            title,
            "--content",
            content,
        )
    )


def project_memory_key(workspace: CliWorkspace, memory_type_directory: str, slug: str) -> str:
    return f"projects/{workspace.project_id}/{memory_type_directory}/{slug}"


def search_content(workspace: CliWorkspace, *, scope: str, mode: str, query: str) -> JsonObject:
    return parse_json_stdout(
        run_agent_memory(
            workspace.repo,
            "search",
            "content",
            "--scope",
            scope,
            "--mode",
            mode,
            query,
        )
    )


def inspect_json(workspace: CliWorkspace, *args: str) -> JsonObject:
    return parse_json_stdout(run_agent_memory(workspace.repo, "inspect", *args))


def frontmatter(markdown: Path) -> dict[str, object]:
    lines = markdown.read_text().splitlines()
    assert lines[0] == "---"
    closing = lines.index("---", 1)
    parsed = yaml.safe_load("\n".join(lines[1:closing]))
    assert isinstance(parsed, dict)
    return parsed


def assert_okf_timestamp(value: object) -> None:
    assert isinstance(value, str)
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    assert parsed.tzinfo == UTC


def assert_okf_concept_metadata(
    metadata: dict[str, object],
    *,
    memory_type: str,
    title: str,
    description: str,
    tags: list[str],
) -> None:
    assert metadata["type"] == memory_type
    assert metadata["title"] == title
    assert metadata["description"] == description
    assert metadata["tags"] == tags
    assert "status" not in metadata
    assert "authority" not in metadata
    assert "expires" not in metadata
    assert "safe_to_act" not in metadata
    assert "requires_confirmation" not in metadata
    assert_okf_timestamp(metadata["timestamp"])


def test_maintain_init_global_creates_iwe_backed_layout(tmp_path: Path) -> None:
    vault = tmp_path / "vault"

    result = run_agent_memory(tmp_path, "maintain", "init-global", "--vault", str(vault))
    payload = parse_json_stdout(result)
    git_probe = subprocess.run(
        ["git", "-C", str(vault), "rev-parse", "--is-inside-work-tree"],
        check=True,
        text=True,
        capture_output=True,
    )
    status_lines = git_status_lines(vault)
    tracked_files = git_tracked_files(vault)

    assert Path(str(payload["vault"])) == vault
    assert git_probe.stdout.strip() == "true"
    assert git_commit_subjects(vault) == ["Initialize agent-memory vault"]
    assert status_lines == set()
    assert ".gitignore" in tracked_files
    assert ".zk/config.toml" in tracked_files
    assert ".zk/templates/default.md" in tracked_files
    assert ".zk/notebook.db" not in tracked_files
    assert "index.md" in tracked_files
    assert (vault / ".agents" / "memories" / "config.toml").is_file()
    assert (vault / "index.md").is_file()
    assert (vault / "global" / "index.md").is_file()
    assert (vault / "_meta" / "projects.toml").is_file()
    assert frontmatter(vault / "index.md") == {"okf_version": OKF_VERSION}
    assert "* [Global](global/index.md) - Global memory shared across projects." in (vault / "index.md").read_text()
    global_index = (vault / "global" / "index.md").read_text()
    assert frontmatter(vault / "global" / "index.md") == {"okf_version": OKF_VERSION}
    assert "* [Decisions](decisions/index.md) - Global decision memories." in global_index
    assert "* [Traps](traps/index.md) - Global trap memories." in global_index
    assert "* [Advice](advice/index.md) - Global advice memories." in global_index
    assert "* [Context](context/index.md) - Global context memories." in global_index
    assert "* [References](references/index.md) - Global reference memories." in global_index

    second_result = run_agent_memory(tmp_path, "maintain", "init-global", "--vault", str(vault))
    second_payload = parse_json_stdout(second_result)

    assert Path(str(second_payload["vault"])) == vault
    assert git_commit_subjects(vault) == ["Initialize agent-memory vault"]
    assert git_status_lines(vault) == set()


def test_maintain_init_global_fails_with_conflicting_remote(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    subprocess.run(["git", "-C", str(vault), "init"], check=True, text=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(vault), "remote", "add", "origin", "https://example.com/other-agent-memory-vault.git"],
        check=True,
        text=True,
        capture_output=True,
    )

    result = run_agent_memory_process(tmp_path, "maintain", "init-global", "--vault", str(vault))

    assert result.returncode != 0
    assert "conflicting vault remote" in result.stderr


def test_module_entrypoint_initializes_iwe_backed_vault(tmp_path: Path) -> None:
    vault = tmp_path / "module-vault"

    result = run_agent_memory_module(tmp_path, "maintain", "init-global", "--vault", str(vault))
    payload = parse_json_stdout(result)
    global_index = (vault / "global" / "index.md").read_text()

    assert Path(str(payload["vault"])) == vault
    assert (vault / ".agents" / "memories" / "config.toml").is_file()
    assert frontmatter(vault / "global" / "index.md") == {"okf_version": OKF_VERSION}
    assert "* [Decisions](decisions/index.md) - Global decision memories." in global_index
    assert "* [References](references/index.md) - Global reference memories." in global_index


def test_project_initialization_writes_config_indexes_and_agent_pointer(tmp_path: Path) -> None:
    workspace = initialized_workspace(tmp_path)

    assert load_project_config(workspace.repo) == {
        "vault": str(workspace.vault),
        "project_id": workspace.project_id,
        "project_root_strategy": "git-root",
        "global_scopes": [
            "global/decisions",
            "global/traps",
            "global/advice",
            "global/context",
            "global/references",
        ],
        "search_max_results": 10,
        "search_max_tokens": 4000,
    }
    agents_pointer = (workspace.repo / "AGENTS.md").read_text()
    assert f"This repository uses the central agent memory vault at `{workspace.vault}`." in agents_pointer
    assert f"Project memory key: `projects/{workspace.project_id}/index`." in agents_pointer
    assert 'agent-memory search --scope both "<task or subsystem>"' in agents_pointer
    pointer_add_types = re.findall(r"agent-memory add --scope project --type (\S+) ", agents_pointer)
    assert pointer_add_types, "agent pointer must demonstrate agent-memory add invocations"
    assert [MemoryType(token) for token in pointer_add_types] == list(MemoryType)

    project_index_path = workspace.vault / "projects" / workspace.project_id / "index.md"
    project_index = project_index_path.read_text()
    assert frontmatter(project_index_path) == {"okf_version": OKF_VERSION}
    assert "* [Decisions](decisions/index.md) - Project decision memories." in project_index
    assert "* [Traps](traps/index.md) - Project trap memories." in project_index
    assert "* [Advice](advice/index.md) - Project advice memories." in project_index
    assert "* [Context](context/index.md) - Project context memories." in project_index
    assert "* [References](references/index.md) - Project reference memories." in project_index
    assert f"* [{workspace.project_id}](projects/{workspace.project_id}/index.md) - Project memory bundle." in (workspace.vault / "index.md").read_text()


def test_project_initialization_appends_https_remote_project_record(tmp_path: Path) -> None:
    ssh_repo = initialized_git_repo(tmp_path)
    https_repo = tmp_path / "https-repo"
    https_repo.mkdir()
    subprocess.run(["git", "init"], cwd=https_repo, check=True, text=True, capture_output=True)
    subprocess.run(
        [
            "git",
            "remote",
            "add",
            "origin",
            "https://github.com/dzackgarza/https-memory.git",
        ],
        cwd=https_repo,
        check=True,
        text=True,
        capture_output=True,
    )
    vault = tmp_path / "vault"
    run_agent_memory(tmp_path, "maintain", "init-global", "--vault", str(vault))

    run_agent_memory(ssh_repo.path, "init", "project", "--vault", str(vault))
    run_agent_memory(https_repo, "init", "project", "--vault", str(vault))

    ssh_remote = subprocess.run(
        ["git", "remote", "get-url", "origin"],
        cwd=ssh_repo.path,
        check=True,
        text=True,
        capture_output=True,
    ).stdout.strip()
    https_remote = subprocess.run(
        ["git", "remote", "get-url", "origin"],
        cwd=https_repo,
        check=True,
        text=True,
        capture_output=True,
    ).stdout.strip()

    assert load_project_config(ssh_repo.path)["project_id"] == ssh_repo.project_id
    assert load_project_config(https_repo)["project_id"] == "github.com__dzackgarza__https-memory"
    project_records = tomllib.loads((vault / "_meta" / "projects.toml").read_text(encoding="utf-8"))["projects"]
    assert project_records == [
        {
            "project_id": ssh_repo.project_id,
            "root": str(ssh_repo.path),
            "remote": ssh_remote,
        },
        {
            "project_id": "github.com__dzackgarza__https-memory",
            "root": str(https_repo),
            "remote": https_remote,
        },
    ]


def test_project_memory_crud_and_search_cross_real_scopes(tmp_path: Path) -> None:
    workspace = initialized_workspace(tmp_path)
    project_note = add_cli_memory(
        workspace,
        scope="project",
        memory_type="decision",
        title="Project Alpha",
        content="project-signal-7dcbd96d belongs only to this repository",
    )
    global_note = add_cli_memory(
        workspace,
        scope="global",
        memory_type="advice",
        title="Global Beta",
        content="global-signal-cde4b9f6 belongs to shared agent practice",
    )

    project_path = Path(str(project_note["path"]))
    global_path = Path(str(global_note["path"]))
    project_key = project_memory_key(workspace, "decisions", "project-alpha")
    global_key = "global/advice/global-beta"
    assert project_note["key"] == project_key
    assert global_note["key"] == global_key
    assert project_path == workspace.vault / "projects" / workspace.project_id / "decisions" / "project-alpha.md"
    assert global_path == workspace.vault / "global" / "advice" / "global-beta.md"
    assert git_status_lines(workspace.vault) == set()
    assert git_commit_subjects(workspace.vault)[:4] == [
        "Record global advice memory: Global Beta",
        "Record project decision memory: Project Alpha",
        f"Register project {workspace.project_id}",
        "Initialize agent-memory vault",
    ]

    assert_okf_concept_metadata(
        frontmatter(project_path),
        memory_type="decision",
        title="Project Alpha",
        description="project-signal-7dcbd96d belongs only to this repository",
        tags=["project", "decision"],
    )
    assert frontmatter(project_path)["scope"] == "project"
    assert frontmatter(project_path)["project_id"] == workspace.project_id
    assert_okf_concept_metadata(
        frontmatter(global_path),
        memory_type="advice",
        title="Global Beta",
        description="global-signal-cde4b9f6 belongs to shared agent practice",
        tags=["global", "advice"],
    )
    assert frontmatter(global_path)["scope"] == "global"
    assert "* [Project Alpha](project-alpha.md) - project-signal-7dcbd96d belongs only to this repository" in (project_path.parent / "index.md").read_text()
    assert "* [Global Beta](global-beta.md) - global-signal-cde4b9f6 belongs to shared agent practice" in (global_path.parent / "index.md").read_text()

    project_search = parse_json_stdout(run_agent_memory(workspace.repo, "search", "--scope", "project", "signal"))
    assert project_key in result_keys(project_search)
    assert global_key not in result_keys(project_search)
    global_search = parse_json_stdout(run_agent_memory(workspace.repo, "search", "--scope", "global", "signal"))
    assert global_key in result_keys(global_search)
    assert project_key not in result_keys(global_search)
    combined_search = parse_json_stdout(run_agent_memory(workspace.repo, "search", "--scope", "both", "signal"))
    combined_keys = result_keys(combined_search)
    assert project_key in combined_keys
    assert global_key in combined_keys

    retrieved = run_agent_memory(workspace.repo, "retrieve", str(project_note["key"]))
    assert "project-signal-7dcbd96d belongs only to this repository" in retrieved.stdout
    updated = parse_json_stdout(
        run_agent_memory(
            workspace.repo,
            "update",
            str(project_note["key"]),
            "--content",
            "project-signal-7dcbd96d updated with durable next step",
        )
    )
    assert updated["key"] == project_note["key"]
    assert "durable next step" in run_agent_memory(workspace.repo, "retrieve", str(project_note["key"])).stdout

    deleted = parse_json_stdout(run_agent_memory(workspace.repo, "delete", str(global_note["key"])))
    assert deleted["deleted"] == global_key
    after_delete = parse_json_stdout(run_agent_memory(workspace.repo, "search", "--scope", "both", "global-signal-cde4b9f6"))
    assert global_key not in result_keys(after_delete)


def test_project_memory_update_moves_title_and_type_indexes(tmp_path: Path) -> None:
    workspace = initialized_workspace(tmp_path)
    project_note = add_cli_memory(
        workspace,
        scope="project",
        memory_type="decision",
        title="Project Transition",
        content="transition-signal-0d1f body stays attached to the moved memory",
    )
    original_key = project_memory_key(workspace, "decisions", "project-transition")
    assert project_note["key"] == original_key

    renamed_key = project_memory_key(workspace, "decisions", "project-transition-renamed")
    renamed = parse_json_stdout(run_agent_memory(workspace.repo, "update", original_key, "--title", "Project Transition Renamed"))
    assert renamed["key"] == renamed_key
    renamed_text = run_agent_memory(workspace.repo, "retrieve", renamed_key).stdout
    assert "# Project Transition Renamed" in renamed_text
    assert "transition-signal-0d1f body stays attached to the moved memory" in renamed_text
    decisions_index = (workspace.vault / "projects" / workspace.project_id / "decisions" / "index.md").read_text()
    assert "[Project Transition](project-transition.md)" not in decisions_index
    assert "[Project Transition Renamed](project-transition-renamed.md)" in decisions_index

    retagged_key = project_memory_key(workspace, "traps", "project-transition-renamed")
    retagged = parse_json_stdout(run_agent_memory(workspace.repo, "update", renamed_key, "--type", "trap"))
    assert retagged["key"] == retagged_key
    retagged_text = run_agent_memory(workspace.repo, "retrieve", retagged_key).stdout
    assert "# Project Transition Renamed" in retagged_text
    assert "transition-signal-0d1f body stays attached to the moved memory" in retagged_text
    assert not (workspace.vault / f"{renamed_key}.md").exists()
    updated_decisions_index = (workspace.vault / "projects" / workspace.project_id / "decisions" / "index.md").read_text()
    traps_index = (workspace.vault / "projects" / workspace.project_id / "traps" / "index.md").read_text()
    assert "[Project Transition Renamed](project-transition-renamed.md)" not in updated_decisions_index
    assert "[Project Transition Renamed](project-transition-renamed.md)" in traps_index

    no_update = run_agent_memory_subprocess(workspace.repo, "update", retagged_key)
    assert no_update.returncode != 0
    assert "update requires at least one of --title, --type, or --content" in no_update.stderr
    assert "AssertionError" in no_update.stderr
    assert "Traceback" in no_update.stderr


def test_search_keys_uses_scoped_title_key_matches(tmp_path: Path) -> None:
    workspace = initialized_workspace(tmp_path)
    project_note = add_cli_memory(
        workspace,
        scope="project",
        memory_type="decision",
        title="Project Graph Beacon",
        content="body-only-project-content-9c0f8c2e",
    )
    global_note = add_cli_memory(
        workspace,
        scope="global",
        memory_type="advice",
        title="Global Graph Beacon",
        content="body-only-global-content-6f3cbdb4",
    )
    project_key = project_memory_key(workspace, "decisions", "project-graph-beacon")
    global_key = "global/advice/global-graph-beacon"
    assert project_note["key"] == project_key
    assert global_note["key"] == global_key

    project_search = parse_json_stdout(run_agent_memory(workspace.repo, "search", "keys", "--scope", "project", "Graph Beacon"))
    assert result_keys(project_search) == {project_key}
    global_search = parse_json_stdout(run_agent_memory(workspace.repo, "search", "keys", "--scope", "global", "Graph Beacon"))
    assert result_keys(global_search) == {global_key}
    combined_search = parse_json_stdout(run_agent_memory(workspace.repo, "search", "keys", "--scope", "both", "Graph Beacon"))
    assert result_keys(combined_search) == {project_key, global_key}


def test_search_content_ranked_uses_scope_roots(tmp_path: Path) -> None:
    workspace = initialized_workspace(tmp_path)
    project_note = add_cli_memory(
        workspace,
        scope="project",
        memory_type="decision",
        title="Probe Project Context",
        content="ranked-context-token-48a4 project-only probe evidence",
    )
    global_note = add_cli_memory(
        workspace,
        scope="global",
        memory_type="advice",
        title="Probe Global Context",
        content="ranked-context-token-48a4 global-only probe evidence",
    )
    project_path = Path(str(project_note["path"])).resolve()
    global_path = Path(str(global_note["path"])).resolve()

    exact_project = search_content(workspace, scope="project", mode="exact", query="ranked-context-token-48a4")
    assert str(project_note["key"]) in result_keys(exact_project)
    assert str(global_note["key"]) not in result_keys(exact_project)
    exact_global = search_content(workspace, scope="global", mode="exact", query="ranked-context-token-48a4")
    assert str(global_note["key"]) in result_keys(exact_global)
    assert str(project_note["key"]) not in result_keys(exact_global)

    project_files = probe_result_files(search_content(workspace, scope="project", mode="ranked", query="ranked-context-token-48a4"))
    assert project_path in project_files
    assert global_path not in project_files
    global_files = probe_result_files(search_content(workspace, scope="global", mode="ranked", query="ranked-context-token-48a4"))
    assert global_path in global_files
    assert project_path not in global_files
    combined_files = probe_result_files(search_content(workspace, scope="both", mode="ranked", query="ranked-context-token-48a4"))
    assert project_path in combined_files
    assert global_path in combined_files


def test_search_content_fuzzy_uses_scope_roots(tmp_path: Path) -> None:
    workspace = initialized_workspace(tmp_path)
    project_note = add_cli_memory(
        workspace,
        scope="project",
        memory_type="decision",
        title="Fuzzy Project Context",
        content="fuzzy-search-token-3b9a project-only indexed evidence",
    )
    global_note = add_cli_memory(
        workspace,
        scope="global",
        memory_type="advice",
        title="Fuzzy Global Context",
        content="fuzzy-search-token-3b9a global-only indexed evidence",
    )
    unrelated_project_note = add_cli_memory(
        workspace,
        scope="project",
        memory_type="decision",
        title="Fuzzy Project Irrelevant",
        content="different indexed evidence",
    )

    project_key = project_memory_key(workspace, "decisions", "fuzzy-project-context")
    global_key = "global/advice/fuzzy-global-context"
    unrelated_project_key = project_memory_key(workspace, "decisions", "fuzzy-project-irrelevant")
    assert project_note["key"] == project_key
    assert global_note["key"] == global_key
    assert unrelated_project_note["key"] == unrelated_project_key

    project_keys = result_keys(search_content(workspace, scope="project", mode="fuzzy", query="fuzzy-search-token-3b9a"))
    assert project_key in project_keys
    assert global_key not in project_keys
    assert unrelated_project_key not in project_keys
    assert all(key.startswith(f"projects/{workspace.project_id}/") for key in project_keys)

    global_keys = result_keys(search_content(workspace, scope="global", mode="fuzzy", query="fuzzy-search-token-3b9a"))
    assert global_key in global_keys
    assert project_key not in global_keys
    assert unrelated_project_key not in global_keys
    assert all(key.startswith("global/") for key in global_keys)

    combined_keys = result_keys(search_content(workspace, scope="both", mode="fuzzy", query="fuzzy-search-token-3b9a"))
    assert project_key in combined_keys
    assert global_key in combined_keys
    assert unrelated_project_key not in combined_keys


def test_search_metadata_filters_real_frontmatter(tmp_path: Path) -> None:
    workspace = initialized_workspace(tmp_path)
    project_note = add_cli_memory(
        workspace,
        scope="project",
        memory_type="decision",
        title="Metadata Project",
        content="metadata project body",
    )
    global_note = add_cli_memory(
        workspace,
        scope="global",
        memory_type="trap",
        title="Metadata Global",
        content="metadata global body",
    )

    project_key = project_memory_key(workspace, "decisions", "metadata-project")
    global_key = "global/traps/metadata-global"
    assert project_note["key"] == project_key
    assert global_note["key"] == global_key

    all_metadata = parse_json_stdout(run_agent_memory(workspace.repo, "search", "metadata", "--scope", "both"))
    assert result_keys(all_metadata) == {project_key, global_key}

    project_results = parse_json_stdout(
        run_agent_memory(
            workspace.repo,
            "search",
            "metadata",
            "--scope",
            "project",
            "--type",
            "decision",
            "--tag",
            "project",
            "--created-after",
            "1970-01-01T00:00:00+00:00",
        )
    )
    assert result_keys(project_results) == {project_key}

    global_results = parse_json_stdout(
        run_agent_memory(
            workspace.repo,
            "search",
            "metadata",
            "--scope",
            "global",
            "--type",
            "trap",
            "--tag",
            "global",
            "--created-after",
            "1970-01-01T00:00:00+00:00",
        )
    )
    assert result_keys(global_results) == {global_key}


def test_search_metadata_reports_malformed_frontmatter_note(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    vault = tmp_path / "vault"
    repo.mkdir()
    (vault / "global" / "advice").mkdir(parents=True)
    subprocess.run(["git", "init"], cwd=repo, check=True, text=True, capture_output=True)
    (repo / ".agent-memory.toml").write_text(
        "\n".join(
            [
                f'vault = "{vault}"',
                'project_id = "github.com__example__repo"',
                'project_root_strategy = "git-root"',
                'global_scopes = ["global"]',
                "search_max_results = 50",
                "search_max_tokens = 8000",
                "",
            ]
        ),
        encoding="utf-8",
    )
    bad_note = vault / "global" / "advice" / "manual-bad-frontmatter.md"
    bad_note.write_text(
        "\n".join(
            [
                "---",
                "type: advice",
                "title: Manual Bad Frontmatter",
                "description: Manual vault edit with malformed tags.",
                "tags: global",
                "timestamp: 2026-06-29T00:00:00Z",
                "scope: global",
                "source: agent",
                "confidence: high",
                "promotable: false",
                "---",
                "# Manual Bad Frontmatter",
                "",
            ]
        ),
        encoding="utf-8",
    )

    result = run_agent_memory_subprocess(repo, "search", "metadata", "--scope", "global")

    assert result.returncode == 1
    assert str(bad_note) in result.stderr
    assert "frontmatter field tags must be a string list" in result.stderr
    assert "Fix the note frontmatter immediately" in result.stderr
    assert "agent-memory inspect schema --format json" in result.stderr
    assert "https://github.com/dzackgarza/agent-memory/issues" in result.stderr


def test_inspect_schema_reports_frontmatter_field_types(tmp_path: Path) -> None:
    result = run_agent_memory_subprocess(tmp_path, "inspect", "schema", "--format", "json")

    assert result.returncode == 0
    schema = json_object(json.loads(result.stdout))
    metadata_schema = json_object(schema["metadata_schema"])
    assert metadata_schema["tags"] == {"required": True, "type": "string list"}


def test_maintain_squash_returns_project_index_scope_with_iwe(tmp_path: Path) -> None:
    workspace = initialized_workspace(tmp_path)
    add_cli_memory(
        workspace,
        scope="project",
        memory_type="decision",
        title="Squash Project Signal",
        content="squash-project-signal-2d4f1c7a must appear in project consolidation",
    )
    add_cli_memory(
        workspace,
        scope="global",
        memory_type="advice",
        title="Squash Global Signal",
        content="squash-global-signal-88ec672b must stay outside project consolidation",
    )

    squashed = run_agent_memory(workspace.repo, "maintain", "squash", f"projects/{workspace.project_id}/index", "--depth", "3")

    assert f"# {workspace.project_id}" in squashed.stdout
    assert "- [Decisions](decisions/index) - Project decision memories." in squashed.stdout
    assert "- [Traps](traps/index) - Project trap memories." in squashed.stdout
    assert "squash-global-signal-88ec672b" not in squashed.stdout


def test_maintain_split_merge_and_doctor_real_memory_graph(tmp_path: Path) -> None:
    workspace = initialized_workspace(tmp_path)
    source_note = add_cli_memory(
        workspace,
        scope="project",
        memory_type="decision",
        title="Split Source",
        content="Introductory context.\n\n## Extracted Plan\nSplit details stay recoverable.",
    )
    source_key = project_memory_key(workspace, "decisions", "split-source")
    assert source_note["key"] == source_key

    split = parse_json_stdout(run_agent_memory(workspace.repo, "maintain", "split", source_key, "--section", "Extracted Plan"))
    assert split["key"] == source_key
    assert split["section"] == "Extracted Plan"
    extracted_keys = {json_string(key) for key in json_array(split["extracted"])}
    assert len(extracted_keys) == 1
    extracted_key = next(iter(extracted_keys))
    assert extracted_key != source_key
    split_search = parse_json_stdout(run_agent_memory(workspace.repo, "search", "keys", "--scope", "project", "Extracted Plan"))
    assert extracted_key in result_keys(split_search)
    assert (workspace.vault / f"{extracted_key}.md").is_file()
    split_source_text = (workspace.vault / f"{source_key}.md").read_text(encoding="utf-8")
    assert "Split details stay recoverable." not in split_source_text
    assert "Extracted Plan" in split_source_text

    merged = parse_json_stdout(run_agent_memory(workspace.repo, "maintain", "merge", source_key, "--reference", extracted_key))
    assert merged["key"] == source_key
    assert merged["reference"] == extracted_key
    assert not (workspace.vault / f"{extracted_key}.md").exists()
    merged_source_text = run_agent_memory(workspace.repo, "retrieve", source_key).stdout
    assert "## Extracted Plan" in merged_source_text
    assert "Split details stay recoverable." in merged_source_text

    validation = parse_json_stdout(run_agent_memory(workspace.repo, "doctor"))
    assert validation["vault"] == str(workspace.vault)
    assert validation["project_id"] == workspace.project_id
    assert validation["project_root"] == str(workspace.repo)


def test_init_project_replaces_existing_agents_memory_pointer(tmp_path: Path) -> None:
    workspace = initialized_workspace_with_agents(
        tmp_path,
        "# Existing repo instructions\n\n"
        "Preserve local setup rules before memory.\n\n"
        "<!-- agent-memory:start -->\n"
        "stale vault: /tmp/not-the-current-vault\n"
        "<!-- agent-memory:end -->\n\n"
        "Preserve local setup rules after memory.\n",
    )

    agents_pointer = (workspace.repo / "AGENTS.md").read_text(encoding="utf-8")
    assert "Preserve local setup rules before memory." in agents_pointer
    assert "Preserve local setup rules after memory." in agents_pointer
    assert "/tmp/not-the-current-vault" not in agents_pointer
    assert agents_pointer.count("<!-- agent-memory:start -->") == 1
    assert agents_pointer.count("<!-- agent-memory:end -->") == 1
    assert f"This repository uses the central agent memory vault at `{workspace.vault}`." in agents_pointer
    assert f"Project memory key: `projects/{workspace.project_id}/index`." in agents_pointer


def test_init_project_appends_agents_memory_pointer_to_unmarked_agents(
    tmp_path: Path,
) -> None:
    workspace = initialized_workspace_with_agents(
        tmp_path,
        "# Existing repo instructions\n\nPreserve instructions that are not managed by agent-memory.\n",
    )

    agents_pointer = (workspace.repo / "AGENTS.md").read_text(encoding="utf-8")
    assert "Preserve instructions that are not managed by agent-memory." in agents_pointer
    assert agents_pointer.count("<!-- agent-memory:start -->") == 1
    assert agents_pointer.count("<!-- agent-memory:end -->") == 1
    assert f"This repository uses the central agent memory vault at `{workspace.vault}`." in agents_pointer
    assert f"Project memory key: `projects/{workspace.project_id}/index`." in agents_pointer


def test_maintain_move_memory_to_global_leaves_project_pointer(
    tmp_path: Path,
) -> None:
    workspace = initialized_workspace(tmp_path)
    note = add_cli_memory(
        workspace,
        scope="project",
        memory_type="trap",
        title="Promotion Trap",
        content="promote-signal-f88f0a72 must become shared knowledge",
    )

    moved = parse_json_stdout(run_agent_memory(workspace.repo, "maintain", "move", str(note["key"]), "--to", "global/traps"))

    destination = Path(str(moved["path"]))
    pointer = Path(str(note["path"]))
    assert destination == workspace.vault / "global" / "traps" / "promotion-trap.md"
    assert pointer == workspace.vault / "projects" / workspace.project_id / "traps" / "promotion-trap.md"
    assert "promote-signal-f88f0a72 must become shared knowledge" in destination.read_text()
    assert_okf_concept_metadata(
        frontmatter(destination),
        memory_type="trap",
        title="Promotion Trap",
        description="promote-signal-f88f0a72 must become shared knowledge",
        tags=["global", "trap", "promoted"],
    )
    assert frontmatter(destination)["origin_project_id"] == workspace.project_id
    assert frontmatter(destination)["scope"] == "global"
    assert_okf_concept_metadata(
        frontmatter(pointer),
        memory_type="trap",
        title="Promotion Trap",
        description="Promoted to global/traps/promotion-trap.",
        tags=["project", "trap", "promotion-pointer"],
    )
    assert frontmatter(pointer)["scope"] == "project"
    assert "global/traps/promotion-trap" in pointer.read_text()
    assert "* [Promotion Trap](promotion-trap.md) - promote-signal-f88f0a72 must become shared knowledge" in (destination.parent / "index.md").read_text()
    assert "* [Promotion Trap](promotion-trap.md) - Promoted to global/traps/promotion-trap." in (pointer.parent / "index.md").read_text()


def test_project_commands_without_config_fail_with_first_time_setup_guidance(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    init_git_repo(repo)

    result = run_agent_memory_subprocess(
        repo,
        "add",
        "--scope",
        "project",
        "--type",
        "decision",
        "--title",
        "Missing Config",
        "--content",
        "this command cannot run without project setup",
    )

    assert result.returncode != 0
    assert "No project memory config found" in result.stderr
    assert "agent-memory init project --vault" in result.stderr
    assert "ProjectNotInitializedError" in result.stderr
    assert "Traceback" in result.stderr


def test_startup_doctor_gate_reports_missing_dependency_before_command_logic(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    init_git_repo(repo)
    empty_path = tmp_path / "empty-bin"
    empty_path.mkdir()
    env = os.environ.copy()
    env["PATH"] = str(empty_path)

    result = run_agent_memory_subprocess(repo, "doctor", env=env)

    assert result.returncode != 0
    assert "Missing required dependency: git" in result.stderr
    assert "Install instructions: run `just setup` from the agent-memory checkout" in result.stderr
    assert "DependencyError" in result.stderr
    assert "Traceback" in result.stderr


def test_startup_doctor_gate_reports_failed_dependency_output(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    init_git_repo(repo)
    broken_bin = tmp_path / "broken-bin"
    broken_bin.mkdir()
    broken_git = broken_bin / "git"
    broken_git.write_text("#!/bin/sh\nprintf 'bad git stdout\\n'\nprintf 'bad git stderr\\n' >&2\nexit 7\n", encoding="utf-8")
    broken_git.chmod(0o755)
    env = agent_memory_env()
    env["PATH"] = f"{broken_bin}:{env['PATH']}"

    result = run_agent_memory_subprocess(repo, "doctor", env=env)

    assert result.returncode != 0
    assert "Dependency check failed: git" in result.stderr
    assert "Command: git --version" in result.stderr
    assert "bad git stdout" in result.stderr
    assert "bad git stderr" in result.stderr
    assert "DependencyError" in result.stderr
    assert "Traceback" in result.stderr


def test_load_project_config_raises_project_not_initialized(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    init_git_repo(repo)
    with pytest.raises(ProjectNotInitializedError) as excinfo:
        operations_load_project_config(repo)
    message = str(excinfo.value)
    assert "No project memory config found" in message
    assert "agent-memory init project --vault" in message


def test_check_dependency_raises_for_missing_binary(tmp_path: Path) -> None:
    empty_path = tmp_path / "empty-bin"
    empty_path.mkdir()
    dependency = DependencyCheck("absent-tool", ("absent-tool", "--version"), "install absent-tool from somewhere")
    original_env = os.environ.copy()
    try:
        os.environ.clear()
        os.environ.update({"PATH": str(empty_path)})
        with pytest.raises(DependencyError) as excinfo:
            check_dependency(dependency, tmp_path)
    finally:
        os.environ.clear()
        os.environ.update(original_env)
    error = excinfo.value
    assert error.name == "absent-tool"
    assert error.stdout is None
    assert error.stderr is None
    assert "Missing required dependency: absent-tool" in str(error)
    assert "install absent-tool from somewhere" in str(error)


def test_check_dependency_raises_for_failed_command(tmp_path: Path) -> None:
    broken_bin = tmp_path / "broken-bin"
    broken_bin.mkdir()
    broken_tool = broken_bin / "broken-tool"
    broken_tool.write_text(
        "#!/bin/sh\nprintf 'broken stdout\\n'\nprintf 'broken stderr\\n' >&2\nexit 3\n",
        encoding="utf-8",
    )
    broken_tool.chmod(0o755)
    dependency = DependencyCheck("broken-tool", ("broken-tool", "check"), "reinstall broken-tool")
    env = agent_memory_env()
    env["PATH"] = f"{broken_bin}:{env['PATH']}"
    original_env = os.environ.copy()
    try:
        os.environ.clear()
        os.environ.update(env)
        with pytest.raises(DependencyError) as excinfo:
            check_dependency(dependency, tmp_path)
    finally:
        os.environ.clear()
        os.environ.update(original_env)
    error = excinfo.value
    assert error.name == "broken-tool"
    assert error.stdout is not None and "broken stdout" in error.stdout
    assert error.stderr is not None and "broken stderr" in error.stderr
    assert "Dependency check failed: broken-tool" in str(error)
    assert "Command: broken-tool check" in str(error)


def test_update_memory_requires_at_least_one_field(tmp_path: Path) -> None:
    workspace = initialized_workspace(tmp_path)
    with pytest.raises(AssertionError) as excinfo:
        update_memory("nonexistent-key", None, None, None, workspace.repo)
    assert "update requires at least one of --title, --type, or --content" in str(excinfo.value)


def test_doctor_reports_declared_project_contract(tmp_path: Path) -> None:
    workspace = initialized_workspace(tmp_path)

    doctor = parse_json_stdout(run_agent_memory(workspace.repo, "doctor"))

    assert doctor["vault"] == str(workspace.vault)
    assert doctor["project_id"] == workspace.project_id
    assert doctor["project_root"] == str(workspace.repo)
    assert doctor["tools"] == ["git", "iwe", "rg", "npx", "@probelabs/probe", "zk"]
    assert doctor["dependencies"] == [
        {"name": "git", "command": ["git", "--version"], "status": "ok"},
        {"name": "iwe", "command": ["iwe", "--version"], "status": "ok"},
        {"name": "rg", "command": ["rg", "--version"], "status": "ok"},
        {"name": "npx", "command": ["npx", "--version"], "status": "ok"},
        {"name": "@probelabs/probe", "command": ["npx", "-y", "@probelabs/probe@latest", "--version"], "status": "ok"},
        {"name": "zk", "command": ["zk", "--version"], "status": "ok"},
    ]


def test_doctor_reports_sync_state_for_configured_vault(tmp_path: Path) -> None:
    workspace = initialized_workspace(tmp_path)
    doctor = parse_json_stdout(run_agent_memory(workspace.repo, "doctor"))

    assert doctor["sync"]["vault"] == str(workspace.vault)
    assert doctor["sync"]["origin"] == "https://github.com/dzackgarza/agent-memory-vault"
    assert doctor["sync"]["branch"] == "main"
    assert doctor["sync"]["clean"] is True
    assert doctor["sync"]["last_status"] is None
    assert doctor["sync"]["installed"] is False
    assert doctor["sync"]["enabled"] is False
    assert doctor["sync"]["active"] is False


def test_cli_main_runs_doctor_gate_then_dispatches_and_exits_zero(tmp_path: Path) -> None:
    workspace = initialized_workspace(tmp_path)
    command_env = agent_memory_env()
    original_cwd = Path.cwd()
    original_argv = sys.argv.copy()
    original_env = os.environ.copy()
    stdout = StringIO()
    try:
        os.chdir(workspace.repo)
        os.environ.clear()
        os.environ.update(command_env)
        sys.argv = ["agent-memory", "doctor"]
        with redirect_stdout(stdout), pytest.raises(SystemExit) as excinfo:
            cli_main()
    finally:
        os.chdir(original_cwd)
        sys.argv = original_argv
        os.environ.clear()
        os.environ.update(original_env)
    assert excinfo.value.code == 0
    payload = json.loads(stdout.getvalue())
    assert payload["project_root"] == str(workspace.repo)


def test_python_dash_m_agent_memory_module_entrypoint_runs_doctor(tmp_path: Path) -> None:
    workspace = initialized_workspace(tmp_path)
    command_env = agent_memory_env()
    original_cwd = Path.cwd()
    original_argv = sys.argv.copy()
    original_env = os.environ.copy()
    stdout = StringIO()
    try:
        os.chdir(workspace.repo)
        os.environ.clear()
        os.environ.update(command_env)
        sys.argv = ["agent-memory", "doctor"]
        with redirect_stdout(stdout), pytest.raises(SystemExit) as excinfo:
            runpy.run_module("agent_memory.__main__", run_name="__main__")
    finally:
        os.chdir(original_cwd)
        sys.argv = original_argv
        os.environ.clear()
        os.environ.update(original_env)
    assert excinfo.value.code == 0
    payload = json.loads(stdout.getvalue())
    assert payload["project_root"] == str(workspace.repo)


def test_inspect_overview_schema_and_paths_map_real_vault(tmp_path: Path) -> None:
    workspace = initialized_workspace(tmp_path)
    project_note = add_cli_memory(
        workspace,
        scope="project",
        memory_type="decision",
        title="Inspect Project",
        content="Project navigation memory.",
    )
    global_note = add_cli_memory(
        workspace,
        scope="global",
        memory_type="advice",
        title="Inspect Global",
        content="Global navigation memory.",
    )
    project_key = project_memory_key(workspace, "decisions", "inspect-project")
    global_key = "global/advice/inspect-global"
    assert project_note["key"] == project_key
    assert global_note["key"] == global_key

    overview = inspect_json(workspace, "overview", "--scope", "both", "--format", "json")
    assert overview["vault"] == str(workspace.vault)
    assert overview["project_id"] == workspace.project_id
    assert overview["scope"] == "both"
    assert overview["roots"] == ["global/index", f"projects/{workspace.project_id}/index"]
    assert overview["totals"] == {"notes": 2, "indexes": 14}
    assert overview["notes_by_scope"] == {"global": 1, "project": 1}
    assert overview["notes_by_type"] == {"advice": 1, "decision": 1}

    schema = inspect_json(workspace, "schema", "--format", "json")
    commands = json_object(schema["commands"])
    assert commands["inspect"] == [
        "overview",
        "schema",
        "paths",
        "tree",
        "links",
        "outline",
        "stats",
        "recent",
        "export",
    ]
    assert schema["scopes"] == ["project", "global", "both"]
    assert schema["memory_types"] == ["decision", "trap", "advice", "context", "reference", "plan"]

    paths = inspect_json(workspace, "paths", "--scope", "project", "--kind", "notes", "--format", "json")
    assert paths["scope"] == "project"
    assert paths["kind"] == "notes"
    assert paths["paths"] == [
        {
            "key": project_key,
            "path": str(workspace.vault / "projects" / workspace.project_id / "decisions" / "inspect-project.md"),
            "title": "Inspect Project",
            "type": "decision",
            "scope": "project",
        }
    ]
    root_paths = inspect_json(workspace, "paths", "--scope", "global", "--kind", "roots", "--format", "json")
    assert root_paths["paths"] == [
        {
            "key": "global/index",
            "path": str(workspace.vault / "global" / "index.md"),
            "scope": "global",
        }
    ]
    index_paths = inspect_json(workspace, "paths", "--scope", "project", "--kind", "indexes", "--format", "json")
    index_keys = {json_string(json_object(record)["key"]) for record in json_array(index_paths["paths"])}
    assert {
        f"projects/{workspace.project_id}/index",
        f"projects/{workspace.project_id}/decisions/index",
        f"projects/{workspace.project_id}/advice/index",
    }.issubset(index_keys)
    all_paths = inspect_json(workspace, "paths", "--scope", "both", "--kind", "all", "--format", "json")
    all_keys = {json_string(json_object(record)["key"]) for record in json_array(all_paths["paths"])}
    assert {"global/index", f"projects/{workspace.project_id}/index", project_key, global_key}.issubset(all_keys)


def test_inspect_tree_maps_project_memory_hierarchy(tmp_path: Path) -> None:
    workspace = initialized_workspace(tmp_path)
    project_note = add_cli_memory(
        workspace,
        scope="project",
        memory_type="decision",
        title="Inspect Project",
        content="Project navigation memory.",
    )
    project_key = project_memory_key(workspace, "decisions", "inspect-project")
    assert project_note["key"] == project_key

    tree = inspect_json(workspace, "tree", "--scope", "project", "--depth", "2", "--format", "json")
    tree_roots = json_array(tree["roots"])
    tree_root = json_object(tree_roots[0])
    assert tree["scope"] == "project"
    assert tree_root["key"] == f"projects/{workspace.project_id}/index"
    assert inspect_tree_keys(tree_root) == {
        f"projects/{workspace.project_id}/index",
        f"projects/{workspace.project_id}/advice/index",
        f"projects/{workspace.project_id}/context/index",
        f"projects/{workspace.project_id}/decisions/index",
        f"projects/{workspace.project_id}/plans/index",
        project_key,
        f"projects/{workspace.project_id}/references/index",
        f"projects/{workspace.project_id}/traps/index",
    }
    decision_indexes = [
        json_object(raw_child) for raw_child in json_array(tree_root["children"]) if json_object(raw_child)["key"] == f"projects/{workspace.project_id}/decisions/index"
    ]
    decision_children = json_array(decision_indexes[0]["children"])
    assert [json_string(json_object(child)["key"]) for child in decision_children] == [project_key]


def linked_inspect_workspace(tmp_path: Path) -> tuple[CliWorkspace, str, str]:
    workspace = initialized_workspace(tmp_path)
    global_note = add_cli_memory(
        workspace,
        scope="global",
        memory_type="advice",
        title="Inspect Advice",
        content="Use read-only inspection before maintenance.",
    )
    global_key = "global/advice/inspect-advice"
    project_note = add_cli_memory(
        workspace,
        scope="project",
        memory_type="decision",
        title="Inspect Linked",
        content=("## Investigation\nUse outline and graph inspection.\n\nSee [Inspect Advice](../../../global/advice/inspect-advice.md).\nIgnore empty [placeholder]()."),
    )
    project_key = project_memory_key(workspace, "decisions", "inspect-linked")
    assert global_note["key"] == global_key
    assert project_note["key"] == project_key
    return workspace, project_key, global_key


def test_inspect_links_real_vault(tmp_path: Path) -> None:
    workspace, project_key, global_key = linked_inspect_workspace(tmp_path)
    no_depth_children = inspect_json(
        workspace,
        "links",
        project_key,
        "--direction",
        "children",
        "--depth",
        "0",
        "--format",
        "json",
    )
    assert no_depth_children["links"] == []
    children = inspect_json(
        workspace,
        "links",
        project_key,
        "--direction",
        "children",
        "--depth",
        "1",
        "--format",
        "json",
    )
    assert children["links"] == [
        {
            "key": global_key,
            "path": str(workspace.vault / "global" / "advice" / "inspect-advice.md"),
            "title": "Inspect Advice",
            "depth": 1,
        }
    ]
    parents = inspect_json(
        workspace,
        "links",
        project_key,
        "--direction",
        "parents",
        "--depth",
        "1",
        "--format",
        "json",
    )
    assert parents["links"] == [
        {
            "key": f"projects/{workspace.project_id}/decisions/index",
            "path": str(workspace.vault / "projects" / workspace.project_id / "decisions" / "index.md"),
            "title": "Decisions",
            "depth": 1,
        }
    ]
    both = inspect_json(
        workspace,
        "links",
        project_key,
        "--direction",
        "both",
        "--depth",
        "1",
        "--format",
        "json",
    )
    both_keys = set(records_by_key(both, "links"))
    assert both_keys == {f"projects/{workspace.project_id}/decisions/index", global_key}


def test_inspect_links_dedupes_reciprocal_index_links(tmp_path: Path) -> None:
    workspace = initialized_workspace(tmp_path)
    project_note = add_cli_memory(
        workspace,
        scope="project",
        memory_type="decision",
        title="Inspect Cycle",
        content="See [Decision Index](index.md) before traversing children.",
    )
    project_key = project_memory_key(workspace, "decisions", "inspect-cycle")
    decision_index_key = f"projects/{workspace.project_id}/decisions/index"
    decision_index_record = {
        "key": decision_index_key,
        "path": str(workspace.vault / "projects" / workspace.project_id / "decisions" / "index.md"),
        "title": "Decisions",
        "depth": 1,
    }
    assert project_note["key"] == project_key

    children = inspect_json(
        workspace,
        "links",
        project_key,
        "--direction",
        "children",
        "--depth",
        "2",
        "--format",
        "json",
    )
    assert children["links"] == [decision_index_record]

    both = inspect_json(
        workspace,
        "links",
        project_key,
        "--direction",
        "both",
        "--depth",
        "1",
        "--format",
        "json",
    )
    assert both["links"] == [decision_index_record]


def test_inspect_outline_and_recent_real_vault(tmp_path: Path) -> None:
    workspace, project_key, _global_key = linked_inspect_workspace(tmp_path)
    outline = inspect_json(workspace, "outline", project_key, "--format", "json")
    outline_headings = json_records(outline, "headings")
    assert [(json_string(heading["title"]), heading["level"]) for heading in outline_headings] == [
        ("Inspect Linked", 1),
        ("Investigation", 2),
    ]

    recent = inspect_json(
        workspace,
        "recent",
        "--scope",
        "project",
        "--since",
        "1970-01-01T00:00:00+00:00",
        "--format",
        "json",
    )
    assert result_keys(recent) == {project_key}


def test_inspect_stats_real_vault(tmp_path: Path) -> None:
    workspace, _project_key, _global_key = linked_inspect_workspace(tmp_path)
    stats = inspect_json(workspace, "stats", "--scope", "both", "--by", "type", "--format", "json")
    assert stats["counts"] == {"advice": 1, "decision": 1}
    stats_by_scope = inspect_json(workspace, "stats", "--scope", "both", "--by", "scope", "--format", "json")
    assert stats_by_scope["counts"] == {"global": 1, "project": 1}
    stats_by_day = inspect_json(workspace, "stats", "--scope", "both", "--by", "day", "--format", "json")
    day_counts = json_object(stats_by_day["counts"])
    assert list(day_counts.values()) == [2]


def test_inspect_export_profiles_real_vault(tmp_path: Path) -> None:
    workspace, project_key, global_key = linked_inspect_workspace(tmp_path)
    exported = inspect_json(workspace, "export", "--scope", "project", "--profile", "map", "--format", "graph-json")
    assert exported["profile"] == "map"
    exported_nodes = records_by_key(exported, "nodes")
    assert exported_nodes[project_key]["title"] == "Inspect Linked"
    assert "content" not in exported_nodes[project_key]
    exported_edges = json_records(exported, "edges")
    assert [(json_string(edge["source"]), json_string(edge["target"])) for edge in exported_edges].count((f"projects/{workspace.project_id}/decisions/index", project_key)) == 1
    context_export = inspect_json(workspace, "export", "--scope", "project", "--profile", "context", "--format", "graph-json")
    context_nodes = records_by_key(context_export, "nodes")
    assert "Use outline and graph inspection." in json_string(context_nodes[project_key]["content"])
    archive_export = inspect_json(workspace, "export", "--scope", "global", "--profile", "archive", "--format", "graph-json")
    archive_nodes = records_by_key(archive_export, "nodes")
    archive_metadata = json_object(archive_nodes[global_key]["metadata"])
    assert archive_metadata["promotable"] is False
    assert archive_metadata["tags"] == ["global", "advice"]


def test_merge_probe_payloads_treats_absent_skipped_files_as_no_skips() -> None:
    # Probe 0.6.0's --format json contract emits "skipped_files" only when it skips
    # files under the token budget; when nothing is skipped it omits the key entirely.
    # agent-memory must interpret that omission as the documented "no files skipped" outcome and
    # produce an empty skipped-files section, not raise.
    payload_no_skips: JsonObject = {
        "limits": {"total_bytes": 685, "total_tokens": 201},
        "results": [{"file": "/vault/note.md", "score": 0.42}],
        "version": "0.6.0",
    }
    merged = merge_probe_payloads([payload_no_skips], max_results=5, max_tokens=500)
    assert merged["skipped_files"] == []
    assert merged["results"] == [{"file": "/vault/note.md", "score": 0.42}]


def test_merge_probe_payloads_rejects_null_skipped_files() -> None:
    # When the key is present it must carry a real list. A null or non-list value is a
    # malformed/incompatible Probe payload, not a "no skips" outcome, and must fail
    # loudly instead of being silently coerced to an empty section.
    payload_null_skips: JsonObject = {
        "limits": {"total_bytes": 685, "total_tokens": 201},
        "results": [{"file": "/vault/note.md", "score": 0.42}],
        "skipped_files": None,
        "version": "0.6.0",
    }
    with pytest.raises(AssertionError):
        merge_probe_payloads([payload_null_skips], max_results=5, max_tokens=500)


def test_status_reports_initialized_vault_sync_state_when_idle(tmp_path: Path) -> None:
    workspace = initialized_workspace(tmp_path)

    status = parse_json_stdout(run_agent_memory(workspace.repo, "status"))

    assert status["project_root"] == str(workspace.repo)
    assert status["vault_initialized"] is True
    assert status["vault"] == str(workspace.vault)
    assert status["sync"]["vault"] == str(workspace.vault)
    assert status["sync"]["origin"] == "https://github.com/dzackgarza/agent-memory-vault"
    assert status["sync"]["branch"] == "main"
    assert status["sync"]["installed"] is False
    assert status["sync"]["enabled"] is False
    assert status["sync"]["active"] is False
    assert status["sync"]["clean"] is True
    assert status["sync"]["interval"] == "5m"
    assert status["sync"]["last_error"] is None


def test_status_reports_dirty_vault_worktree(tmp_path: Path) -> None:
    workspace = initialized_workspace(tmp_path)

    vault_index = workspace.vault / "index.md"
    vault_index.write_text(vault_index.read_text(encoding="utf-8") + "\nDirty status marker.\n", encoding="utf-8")

    status = parse_json_stdout(run_agent_memory(workspace.repo, "status"))

    assert status["sync"]["clean"] is False
    assert status["sync"]["vault"] == str(workspace.vault)


def test_status_reports_uninitialized_workspace_without_vault(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    init_git_repo(repo)

    status = parse_json_stdout(run_agent_memory(repo, "status"))

    assert status["project_root"] == str(repo)
    assert status["vault_initialized"] is False
    assert status["vault"] is None
    assert status["sync"]["vault"] is None
    assert status["sync"]["origin"] is None
    assert status["sync"]["branch"] is None


def test_sync_run_records_success_after_committing_dirty_state(tmp_path: Path, isolated_sync_state_file: Path) -> None:
    workspace = initialized_workspace(tmp_path)
    remote = tmp_path / "remote.git"
    create_bare_remote(remote)
    set_vault_remote(workspace.vault, remote)
    push_vault_to_remote(workspace.vault)

    remote_before = git_remote_head(remote)

    (workspace.vault / "global" / "advice" / "index.md").write_text(
        (workspace.vault / "global" / "advice" / "index.md").read_text(encoding="utf-8") + "\nLocal delta for sync run.\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "-C", str(workspace.vault), "add", "global/advice/index.md"], check=True, text=True, capture_output=True)
    run_result = parse_json_stdout(run_agent_memory(workspace.repo, "sync", "run", "--vault", str(workspace.vault)))

    assert run_result["status"] == "success"
    assert run_result["branch"] == "main"
    assert run_result["remote"] == str(remote)
    assert run_result["had_commit"] is True
    remote_after = git_remote_head(remote)
    assert remote_after != remote_before

    status = parse_json_stdout(run_agent_memory(workspace.repo, "status"))
    assert status["sync"]["last_status"] == "success"
    assert status["sync"]["last_attempt_at"] is not None
    assert status["sync"]["last_success_at"] is not None
    assert status["sync"]["origin"] == str(remote)
    assert status["sync"]["clean"] is True


def test_sync_run_with_remote_ahead_rebase_and_push_non_conflicting_changes(tmp_path: Path, isolated_sync_state_file: Path) -> None:
    workspace = initialized_workspace(tmp_path)
    remote = tmp_path / "remote.git"
    create_bare_remote(remote)
    set_vault_remote(workspace.vault, remote)
    push_vault_to_remote(workspace.vault)

    remote_actor = tmp_path / "remote-actor"
    subprocess.run(
        [
            "git",
            "clone",
            "-b",
            "main",
            str(remote),
            str(remote_actor),
        ],
        check=True,
        text=True,
        capture_output=True,
    )
    set_git_identity(remote_actor)
    remote_index = remote_actor / "global" / "advice" / "index.md"
    remote_index.write_text(
        remote_index.read_text(encoding="utf-8") + "\nRemote-only index line.\n",
        encoding="utf-8",
    )
    subprocess.run(["git", "-C", str(remote_actor), "add", "global/advice/index.md"], check=True, text=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(remote_actor), "commit", "-m", "Append remote index line"],
        check=True,
        text=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(remote_actor), "push", "origin", "main"],
        check=True,
        text=True,
        capture_output=True,
    )

    local_memory = workspace.vault / "projects" / workspace.project_id / "trap" / "sync-rebase.md"
    local_memory.parent.mkdir(parents=True)
    local_memory.write_text(
        "---\ntype: trap\n---\nLocal rebase line.\n",
        encoding="utf-8",
    )
    subprocess.run(
        ["git", "-C", str(workspace.vault), "add", str(local_memory.relative_to(workspace.vault))],
        check=True,
        text=True,
        capture_output=True,
    )
    subprocess.run(["git", "-C", str(workspace.vault), "checkout", "main"], check=True, text=True, capture_output=True)
    before_remote = git_remote_head(remote)

    run_result = parse_json_stdout(run_agent_memory(workspace.repo, "sync", "run", "--vault", str(workspace.vault)))
    assert run_result["status"] == "success"
    assert run_result["branch"] == "main"
    assert run_result["remote"] == str(remote)

    after_remote = git_remote_head(remote)
    assert after_remote != before_remote
    assert run_result["had_commit"] is True

    log = subprocess.run(
        ["git", "-C", str(remote), "log", "--format=%s", "--max-count=3"],
        check=True,
        text=True,
        capture_output=True,
    ).stdout.splitlines()
    assert "Append remote index line" in log
    assert "Sync local vault changes" in log


def test_sync_run_conflict_creates_conflict_branch_and_pr_fallback(tmp_path: Path, isolated_sync_state_file: Path) -> None:
    workspace, remote = prepare_conflicting_sync_vault(tmp_path)

    fake_env = agent_memory_env_with_fake_gh(tmp_path)
    original_path = os.environ["PATH"]
    os.environ["PATH"] = fake_env["PATH"]
    try:
        run_result = run_agent_memory_process(
            workspace.repo,
            "sync",
            "run",
            "--vault",
            str(workspace.vault),
        )
        status = parse_json_stdout(run_agent_memory(workspace.repo, "status"))
        second_run = run_agent_memory_process(
            workspace.repo,
            "sync",
            "run",
            "--vault",
            str(workspace.vault),
        )
    finally:
        os.environ["PATH"] = original_path

    assert run_result.returncode != 0
    assert status["sync"]["last_status"] == "conflict"
    conflict_branch = status["sync"]["conflict_branch"]
    assert conflict_branch is not None
    assert isinstance(conflict_branch, str) and conflict_branch.startswith(SYNC_CONFLICT_PREFIX)
    assert status["sync"]["conflict_pr"] == "https://github.com/example/repo/pulls/123"
    assert status["sync"]["clean"] is True
    assert status["sync"]["gh_auth"] == "auth status (fake)"
    assert (workspace.vault / ".git" / "MERGE_HEAD").is_file() is False

    branch = subprocess.run(
        ["git", "-C", str(workspace.vault), "rev-parse", "--abbrev-ref", "HEAD"],
        check=True,
        text=True,
        capture_output=True,
    ).stdout.strip()
    assert branch == conflict_branch
    assert branch.startswith(SYNC_CONFLICT_PREFIX)

    remote_conflict = subprocess.run(
        ["git", "ls-remote", str(remote), f"refs/heads/{conflict_branch}"],
        check=True,
        text=True,
        capture_output=True,
    ).stdout.strip()
    assert remote_conflict
    assert second_run.returncode != 0
    assert "active sync-conflict branch" in second_run.stderr


def test_sync_run_records_pr_creation_failure_after_conflict_branch_push(
    tmp_path: Path,
    isolated_sync_state_file: Path,
) -> None:
    workspace, remote = prepare_conflicting_sync_vault(tmp_path)
    fake_env = agent_memory_env_with_failing_gh_pr(tmp_path)
    original_path = os.environ["PATH"]
    os.environ["PATH"] = fake_env["PATH"]
    try:
        run_result = run_agent_memory_process(
            workspace.repo,
            "sync",
            "run",
            "--vault",
            str(workspace.vault),
        )
        status = parse_json_stdout(run_agent_memory(workspace.repo, "status"))
    finally:
        os.environ["PATH"] = original_path

    assert run_result.returncode != 0
    assert status["sync"]["last_status"] == "conflict_pr_failed"
    conflict_branch = status["sync"]["conflict_branch"]
    assert conflict_branch is not None
    assert isinstance(conflict_branch, str) and conflict_branch.startswith(SYNC_CONFLICT_PREFIX)
    assert status["sync"]["conflict_pr"] is None
    assert status["sync"]["last_error"]["stage"] == "gh_pr_create"
    assert status["sync"]["last_error"]["returncode"] == 17
    assert "gh pr create failed intentionally" in status["sync"]["last_error"]["stderr"]
    assert (workspace.vault / ".git" / "MERGE_HEAD").is_file() is False
    remote_conflict = subprocess.run(
        ["git", "ls-remote", str(remote), f"refs/heads/{conflict_branch}"],
        check=True,
        text=True,
        capture_output=True,
    ).stdout.strip()
    assert remote_conflict


def test_sync_run_records_conflict_branch_push_failure(
    tmp_path: Path,
    isolated_sync_state_file: Path,
) -> None:
    workspace, remote = prepare_conflicting_sync_vault(tmp_path)
    pre_receive = remote / "hooks" / "pre-receive"
    pre_receive.write_text(
        """#!/usr/bin/env sh
while read oldrev newrev refname; do
  case "$refname" in
    refs/heads/sync-conflict-*)
      echo "sync-conflict branches rejected intentionally" >&2
      exit 1
      ;;
  esac
done
exit 0
""",
        encoding="utf-8",
    )
    pre_receive.chmod(0o755)
    fake_env = agent_memory_env_with_fake_gh(tmp_path)
    original_path = os.environ["PATH"]
    os.environ["PATH"] = fake_env["PATH"]
    try:
        run_result = run_agent_memory_process(
            workspace.repo,
            "sync",
            "run",
            "--vault",
            str(workspace.vault),
        )
        status = parse_json_stdout(run_agent_memory(workspace.repo, "status"))
    finally:
        os.environ["PATH"] = original_path

    assert run_result.returncode != 0
    assert status["sync"]["last_status"] == "conflict_push_failed"
    conflict_branch = status["sync"]["conflict_branch"]
    assert conflict_branch is not None
    assert isinstance(conflict_branch, str) and conflict_branch.startswith(SYNC_CONFLICT_PREFIX)
    assert status["sync"]["conflict_pr"] is None
    assert status["sync"]["last_error"]["stage"] == "conflict_branch_push"
    assert status["sync"]["last_error"]["returncode"] != 0
    assert "sync-conflict branches rejected intentionally" in status["sync"]["last_error"]["stderr"]
    assert (workspace.vault / ".git" / "MERGE_HEAD").is_file() is False


def test_status_reports_systemd_probe_failures(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace = initialized_workspace(tmp_path)
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_systemctl = fake_bin / "systemctl"
    fake_systemctl.write_text(
        """#!/usr/bin/env sh
if [ "$1" = "--version" ]; then
  echo systemd 255
  exit 0
fi
echo "systemd user session unavailable" >&2
exit 42
""",
        encoding="utf-8",
    )
    fake_systemctl.chmod(0o755)
    original_path = os.environ["PATH"]
    os.environ["PATH"] = f"{fake_bin}:{original_path}"
    fake_home_systemd = tmp_path / ".config" / "systemd" / "user"
    fake_home_systemd.mkdir(parents=True)
    (fake_home_systemd / "agent-memory-sync.service").write_text("[Service]\nType=oneshot\n", encoding="utf-8")
    (fake_home_systemd / "agent-memory-sync-timer.timer").write_text("[Timer]\nOnUnitActiveSec=5m\n", encoding="utf-8")
    try:
        monkeypatch.setattr(operations, "SYSTEMD_USER_DIR", fake_home_systemd)
        status = parse_json_stdout(run_agent_memory(workspace.repo, "status"))
    finally:
        os.environ["PATH"] = original_path

    assert status["sync"]["enabled"] is None
    assert status["sync"]["active"] is None
    assert status["sync"]["systemd"]["enabled"]["ok"] is False
    assert status["sync"]["systemd"]["active"]["ok"] is False
    assert status["sync"]["systemd"]["enabled"]["error"]["returncode"] == 42
    assert status["sync"]["systemd"]["active"]["error"]["returncode"] == 42
    assert "systemd user session unavailable" in status["sync"]["systemd"]["enabled"]["error"]["stderr"]


def test_sync_install_enable_disable_remove_manage_systemd_artifacts(
    tmp_path: Path,
    isolated_sync_state_file: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workspace = initialized_workspace(tmp_path)
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    systemctl_log = tmp_path / "systemctl.log"
    fake_systemctl = fake_bin / "systemctl"
    fake_systemctl.write_text(
        f"""#!/usr/bin/env sh
log_file={systemctl_log}
printf '%s\\n' \"$*\" >> \"$log_file\"
if [ \"$1\" = \"--version\" ]; then
  echo systemd 255
fi
exit 0
""",
        encoding="utf-8",
    )
    fake_systemctl.chmod(0o755)
    original_path = os.environ["PATH"]
    os.environ["PATH"] = f"{fake_bin}:{original_path}"
    fake_home_systemd = tmp_path / ".config" / "systemd" / "user"
    relative_vault = os.path.relpath(workspace.vault, workspace.repo)
    try:
        monkeypatch.setattr(operations, "SYSTEMD_USER_DIR", fake_home_systemd)
        installed = parse_json_stdout(run_agent_memory(workspace.repo, "sync", "install", "--vault", relative_vault, "--interval", "7m"))
        unit_path = Path(installed["unit"])
        timer_path = Path(installed["timer"])
        resolved_vault = str(workspace.vault.resolve())
        assert installed["vault"] == resolved_vault
        assert unit_path.exists()
        assert timer_path.exists()
        unit_body = unit_path.read_text(encoding="utf-8")
        timer_body = timer_path.read_text(encoding="utf-8")
        command = operations.executable_path()
        assert f"ExecStart={command} sync run --vault {resolved_vault}" in unit_body
        assert "Description=agent-memory vault auto-sync service" in unit_body
        assert "OnBootSec=2min" in timer_body
        assert "OnUnitActiveSec=7m" in timer_body

        enabled = parse_json_stdout(run_agent_memory(workspace.repo, "sync", "enable"))
        assert enabled["enabled"] is True
        disabled = parse_json_stdout(run_agent_memory(workspace.repo, "sync", "disable"))
        assert disabled["enabled"] is False
        removed = parse_json_stdout(run_agent_memory(workspace.repo, "sync", "remove"))
        assert removed["installed"] is False
        assert not unit_path.exists()
        assert not timer_path.exists()
        assert "enable --now agent-memory-sync-timer.timer" in systemctl_log.read_text(encoding="utf-8")
        assert "disable --now agent-memory-sync-timer.timer" in systemctl_log.read_text(encoding="utf-8")
        assert "daemon-reload" in systemctl_log.read_text(encoding="utf-8")
    finally:
        os.environ["PATH"] = original_path
