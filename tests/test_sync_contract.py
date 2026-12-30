"""Real Git synchronization under concurrent edits, isolated from the user's vault."""

import subprocess
from pathlib import Path

import pytest

from agent_memory.operations import MemoryOperationError, sync_state, sync_vault


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, text=True, capture_output=True, check=True).stdout.strip()


@pytest.fixture
def vault(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    local = tmp_path / "local"
    monkeypatch.setenv("AGENT_MEMORY_VAULT", str(local))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    config_file = tmp_path / "gitconfig"
    config_file.write_text("[user]\nname = Sync fixture\nemail = fixture@example.invalid\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config_file))
    git(tmp_path, "init", "--bare", "--initial-branch=main", "origin.git")
    git(tmp_path, "clone", str(tmp_path / "origin.git"), str(local))
    config = local / ".agents" / "memories" / "config.toml"
    config.parent.mkdir(parents=True)
    config.touch()
    (local / "note.md").write_text("initial\n")
    (local / "independent.md").write_text("initial\n")
    git(local, "add", ".")
    git(local, "commit", "-m", "Initial note")
    git(local, "push", "-u", "origin", "main")
    return local


def hook(vault: Path, name: str, script: str) -> None:
    path = vault / ".git" / "hooks" / name
    path.write_text("#!/bin/sh\n" + script + "\n")
    path.chmod(0o755)


@pytest.mark.parametrize("stage", ["post-commit", "pre-push"])
def test_edit_during_sync_is_preserved_for_next_run(vault: Path, stage: str) -> None:
    remote = vault.parent / "origin.git"
    note = vault / "note.md"
    note.write_text("first edit\n")
    hook(vault, stage, "echo 'later edit' > note.md")

    first = sync_vault(vault)
    assert first["pushed"] is True
    assert first["worktree_clean"] is False
    assert git(remote, "show", "main:note.md") == "first edit"
    assert note.read_text() == "later edit\n"
    assert sync_state()["last_success"] == {"result": first, "status": "success"}

    second = sync_vault(vault)
    assert second["worktree_clean"] is True
    assert git(remote, "show", "main:note.md") == "later edit"
    assert git(remote, "branch", "--format=%(refname:short)") == "main"


def edit_remote(vault: Path, filename: str) -> Path:
    remote = vault.parent / "origin.git"
    peer = vault.parent / "peer"
    git(vault.parent, "clone", str(remote), str(peer))
    (peer / filename).write_text("remote edit\n")
    git(peer, "add", filename)
    git(peer, "commit", "-m", "Remote edit")
    git(peer, "push")
    return remote


def test_refused_rebase_keeps_the_original_error_and_both_commits(vault: Path) -> None:
    remote = edit_remote(vault, "other.md")
    (vault / "note.md").write_text("local edit\n")
    hook(vault, "pre-rebase", "echo 'fixture refused integration' >&2\nexit 1")

    with pytest.raises(MemoryOperationError, match="fixture refused integration"):
        sync_vault(vault)
    assert git(vault, "show", "HEAD:note.md") == "local edit"
    assert git(remote, "show", "main:other.md") == "remote edit"
    assert git(remote, "branch", "--format=%(refname:short)") == "main"
    hook(vault, "pre-rebase", "exit 0")
    assert sync_vault(vault)["pushed"] is True
    assert git(remote, "show", "main:note.md") == "local edit"
    assert git(vault, "show", "HEAD:other.md") == "remote edit"


@pytest.mark.parametrize("edit_during_push", [False, True])
def test_conflict_keeps_both_versions_and_concurrent_work(vault: Path, edit_during_push: bool) -> None:
    remote = edit_remote(vault, "note.md")
    (vault / "note.md").write_text("local edit\n")
    if edit_during_push:
        hook(vault, "pre-push", "echo 'later edit' > independent.md")

    result = sync_vault(vault)
    assert result["status"] == "conflict_branch_pushed"
    assert git(remote, "show", f"{result['conflict_branch']}:note.md") == "local edit"
    assert git(remote, "show", "main:note.md") == "remote edit"
    assert git(vault, "rev-parse", "HEAD") == git(remote, "rev-parse", "main")
    assert (vault / "independent.md").read_text() == ("later edit\n" if edit_during_push else "initial\n")
    assert result["worktree_clean"] is not edit_during_push
    if edit_during_push:
        assert sync_vault(vault)["pushed"] is True
        assert git(remote, "show", "main:independent.md") == "later edit"
