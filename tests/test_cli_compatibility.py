from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest
import yaml


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REQUIRED_CAPABILITY = "inspect-paths-kind-v2"
BOOTSTRAP_COMMAND = "uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory"


@pytest.fixture(scope="module")
def installed_console(tmp_path_factory: pytest.TempPathFactory) -> Path:
    tool_root = tmp_path_factory.mktemp("agent-memory-tool")
    environment = dict(os.environ)
    environment["UV_TOOL_DIR"] = str(tool_root / "tools")
    environment["UV_TOOL_BIN_DIR"] = str(tool_root / "bin")
    environment.pop("PYTHONPATH", None)
    subprocess.run(
        ["uv", "tool", "install", "--editable", str(PROJECT_ROOT)],
        check=True,
        text=True,
        capture_output=True,
        env=environment,
    )
    console = tool_root / "bin" / "agent-memory"
    assert console.is_file()
    return console


def isolated_environment(tmp_path: Path, path_bin: Path | None = None) -> dict[str, str]:
    home = tmp_path / "home"
    home.mkdir(parents=True)
    environment = dict(os.environ)
    environment.pop("AGENT_MEMORY_VAULT", None)
    environment.pop("PYTHONPATH", None)
    environment["HOME"] = str(home)
    environment["XDG_CONFIG_HOME"] = str(home / ".config")
    environment["XDG_CACHE_HOME"] = str(home / ".cache")
    environment["XDG_DATA_HOME"] = str(home / ".local" / "share")
    if path_bin is not None:
        environment["PATH"] = str(path_bin)
    return environment


def run_console(
    console: Path,
    cwd: Path,
    *arguments: str,
    environment: dict[str, str],
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(console), *arguments],
        cwd=cwd,
        env=environment,
        text=True,
        capture_output=True,
    )


def unbound_cwd(tmp_path: Path) -> Path:
    cwd = tmp_path / "unbound"
    cwd.mkdir()
    return cwd


def state_snapshot(root: Path) -> tuple[Path, ...]:
    return tuple(path.relative_to(root) for path in sorted(root.rglob("*")))


def assert_no_state_changes(cwd: Path, home: Path, before: tuple[tuple[Path, ...], tuple[Path, ...]]) -> None:
    assert (state_snapshot(cwd), state_snapshot(home)) == before


# This test proves that this repository owns and correctly performs static help without
# entering the vault or optional-runtime dependency boundary.
def test_installed_console_help_is_static_in_dependency_poor_unbound_cwd(
    installed_console: Path,
    tmp_path: Path,
) -> None:
    cwd = unbound_cwd(tmp_path)
    empty_path = tmp_path / "path"
    empty_path.mkdir()
    environment = isolated_environment(tmp_path, empty_path)
    home = Path(environment["HOME"])
    before = (state_snapshot(cwd), state_snapshot(home))

    result = run_console(installed_console, cwd, "--help", environment=environment)

    assert result.returncode == 0
    assert "agent-memory" in result.stdout
    assert "maintain" in result.stdout
    assert result.stderr == ""
    assert_no_state_changes(cwd, home, before)


# This test proves that schema-derived static help exposes the same packaged-schema
# provenance and active-schema route across generic and generated card commands.
def test_installed_console_schema_derived_help_declares_provenance(
    installed_console: Path,
    tmp_path: Path,
) -> None:
    cwd = unbound_cwd(tmp_path)
    empty_path = tmp_path / "path"
    empty_path.mkdir()
    environment = isolated_environment(tmp_path, empty_path)
    provenance = "This help reflects the packaged schema."
    active_schema_route = "agent-memory inspect schema --format json"

    generic_help = run_console(installed_console, cwd, "card", "add", "--help", environment=environment)
    generated_help = run_console(installed_console, cwd, "plan", "add", "--help", environment=environment)

    assert generic_help.returncode == 0
    assert generated_help.returncode == 0
    assert provenance in generic_help.stdout
    assert provenance in generated_help.stdout
    assert active_schema_route in " ".join(generic_help.stdout.split())
    assert active_schema_route in " ".join(generated_help.stdout.split())
    assert generic_help.stderr == ""
    assert generated_help.stderr == ""


# This test proves that this repository owns and correctly exposes its static package
# contract as structured data without entering the vault or optional-runtime boundary.
def test_installed_console_version_is_structured_in_dependency_poor_unbound_cwd(
    installed_console: Path,
    tmp_path: Path,
) -> None:
    cwd = unbound_cwd(tmp_path)
    empty_path = tmp_path / "path"
    empty_path.mkdir()
    environment = isolated_environment(tmp_path, empty_path)
    home = Path(environment["HOME"])
    before = (state_snapshot(cwd), state_snapshot(home))

    result = run_console(installed_console, cwd, "--version", "--format", "json", environment=environment)

    assert result.returncode == 0
    manifest = json.loads(result.stdout)
    assert manifest == {
        "package_version": "0.1.0",
        "card_schema_revision": "1",
        "guidance_revision": "1",
        "capabilities": [REQUIRED_CAPABILITY],
    }
    assert result.stderr == ""
    assert_no_state_changes(cwd, home, before)


@pytest.mark.parametrize(
    "arguments",
    [
        ("--version",),
        ("--version", "--format", "text"),
    ],
)
def test_installed_console_rejects_malformed_version_statically(
    installed_console: Path,
    tmp_path: Path,
    arguments: tuple[str, ...],
) -> None:
    cwd = unbound_cwd(tmp_path)
    empty_path = tmp_path / "path"
    empty_path.mkdir()
    environment = isolated_environment(tmp_path, empty_path)
    home = Path(environment["HOME"])
    before = (state_snapshot(cwd), state_snapshot(home))

    result = run_console(installed_console, cwd, *arguments, environment=environment)

    assert result.returncode != 0
    assert result.stdout == ""
    assert result.stderr == "Error: --version requires --format json and an optional --require-capability ID.\n"
    assert_no_state_changes(cwd, home, before)


# This test proves that this repository owns and correctly preflights declared guidance
# capabilities against the same manifest emitted by the installed console.
def test_installed_console_accepts_declared_capability_before_operational_dispatch(
    installed_console: Path,
    tmp_path: Path,
) -> None:
    cwd = unbound_cwd(tmp_path)
    empty_path = tmp_path / "path"
    empty_path.mkdir()
    environment = isolated_environment(tmp_path, empty_path)
    home = Path(environment["HOME"])
    before = (state_snapshot(cwd), state_snapshot(home))

    manifest_result = run_console(
        installed_console,
        cwd,
        "--version",
        "--format",
        "json",
        environment=environment,
    )
    result = run_console(
        installed_console,
        cwd,
        "--version",
        "--format",
        "json",
        "--require-capability",
        REQUIRED_CAPABILITY,
        environment=environment,
    )

    assert manifest_result.returncode == 0
    assert result.returncode == 0
    assert json.loads(result.stdout) == json.loads(manifest_result.stdout)
    assert result.stderr == ""
    assert_no_state_changes(cwd, home, before)


# This test proves that this repository owns and correctly reports an unavailable
# capability before operational dispatch with a usable bootstrap route.
def test_installed_console_rejects_unavailable_capability_before_operational_dispatch(
    installed_console: Path,
    tmp_path: Path,
) -> None:
    cwd = unbound_cwd(tmp_path)
    empty_path = tmp_path / "path"
    empty_path.mkdir()
    environment = isolated_environment(tmp_path, empty_path)
    home = Path(environment["HOME"])
    before = (state_snapshot(cwd), state_snapshot(home))

    result = run_console(
        installed_console,
        cwd,
        "--version",
        "--format",
        "json",
        "--require-capability",
        "missing-capability-v1",
        environment=environment,
    )

    assert result.returncode != 0
    assert result.stdout == ""
    assert "0.1.0" in result.stderr
    assert "missing-capability-v1" in result.stderr
    assert BOOTSTRAP_COMMAND in result.stderr
    assert_no_state_changes(cwd, home, before)


@pytest.mark.parametrize(
    ("arguments", "expected_diagnostic"),
    [
        (
            ("retrieve", "-k", "onboarding"),
            "Error: legacy command 'agent-memory retrieve -k onboarding'; use 'agent-memory retrieve onboarding'.\n",
        ),
        (
            ("plan", "list"),
            "Error: legacy command 'agent-memory plan list'; use 'agent-memory list --type plan'.\n",
        ),
        (
            ("inspect", "paths", "--scope", "both", "--format", "json"),
            "Error: inspect paths requires --kind; use 'agent-memory inspect paths --scope both --kind all --format json'.\n",
        ),
    ],
)
def test_installed_console_reports_exact_migration_diagnostic_before_doctor(
    installed_console: Path,
    tmp_path: Path,
    arguments: tuple[str, ...],
    expected_diagnostic: str,
) -> None:
    cwd = unbound_cwd(tmp_path)
    empty_path = tmp_path / "path"
    empty_path.mkdir()
    environment = isolated_environment(tmp_path, empty_path)
    home = Path(environment["HOME"])
    before = (state_snapshot(cwd), state_snapshot(home))

    result = run_console(installed_console, cwd, *arguments, environment=environment)

    assert result.returncode != 0
    assert result.stdout == ""
    assert result.stderr == expected_diagnostic
    assert_no_state_changes(cwd, home, before)


# This test proves that this repository owns and correctly packages its vault-maintenance
# guidance with a declared requirement accepted by the installed console's static preflight.
def test_packaged_vault_maintenance_guidance_declares_a_preflightable_capability(
    installed_console: Path,
    tmp_path: Path,
) -> None:
    cwd = unbound_cwd(tmp_path)
    guidance_environment = dict(os.environ)
    guidance_environment.pop("PYTHONPATH", None)
    guidance = run_console(
        installed_console,
        cwd,
        "maintain",
        "skill",
        "vault-maintenance",
        environment=guidance_environment,
    )
    assert guidance.returncode == 0
    declared_capability = yaml.safe_load(guidance.stdout.split("---", 2)[1])["requires_capabilities"][0]
    empty_path = tmp_path / "path"
    empty_path.mkdir()
    preflight_environment = isolated_environment(tmp_path / "preflight", empty_path)
    home = Path(preflight_environment["HOME"])
    before = (state_snapshot(cwd), state_snapshot(home))

    preflight = run_console(
        installed_console,
        cwd,
        "--version",
        "--format",
        "json",
        "--require-capability",
        declared_capability,
        environment=preflight_environment,
    )

    assert preflight.returncode == 0
    assert declared_capability in json.loads(preflight.stdout)["capabilities"]
    assert preflight.stderr == ""
    assert_no_state_changes(cwd, home, before)
