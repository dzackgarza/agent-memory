# Feature Specification: Development feedback loop

**Feature Branch**: `000-feedback-loop`
**Created**: 2026-12-12
**Status**: Draft (records the measured current state; unmet requirements are marked)
**Input**: Global Spec Kit constitution defaults (feedback-loop spec, test tiers,
feedback cadence, timing history) applied to this repository's `justfile`.

This is the one specification of how a change to agent-memory is exercised
while it is being made, and the only one that states timing.

## Current state (measured from `justfile` at 5d7cdd5)

| Recipe | Visibility | What it runs |
| --- | --- | --- |
| `test-file file case=""` | public | `ai-test-focus --runner pytest --file <file> [--case <case>]` through the private `_test-target` (`uv run --group dev pytest`) |
| `test-commit` | private | central `python.just test-commit`: syntax checks of staged files (`local-check.py staged`) |
| `test-push` | private | central `python.just test-push`: syntax checks of outgoing files (`local-check.py push`); it does not run the test suite |
| `test-ci` | private | central `ci-triage.py python`: commit tier plus pytest with coverage, deptry, ast-grep, diff-cover, import-linter, jscpd |
| `ambient` | private | central scheduled whole-tree audit |
| `install`, `setup` | private | toolchain install (agent-memory, ripgrep, zk, probe) and global vault initialization |

The tests are pytest modules under `tests/`. They create temporary vaults,
temporary Git repositories and bare remotes (`initialized_git_repo`,
`initialized_bare_remote` in `tests/test_cli_workflows.py`) and call the real
CLI and the real external tools; they never touch the user's vault.

## User Scenarios & Testing

### User Story 1 - Exercise one behavior while editing (Priority: P1)

A contributor changing one subsystem runs the tests that cover it and gets a
pass/fail answer with a log, without installing anything or running the full
suite.

**Independent Test**: `just test-file tests/test_status_lifecycle.py` runs
that module through `ai-test-focus` and reports its result.

**Acceptance Scenarios**:

1. **Given** a checkout with the dev dependency group available, **When** the
   contributor runs `just test-file <module> [case]`, **Then** only that module
   or case runs and the result and log location are reported.
2. **Given** a focused run, **When** it exceeds the focused bound, **Then**
   `ai-test-focus` stops it and reports the timeout rather than hanging.

### User Story 2 - Hooks gate only what is leaving (Priority: P1)

Commit and push hooks check the staged and outgoing files without running
builds, installs or the full suite.

**Independent Test**: stage one Python file with a syntax error and run the
commit hook; the commit tier rejects it naming the file.

### User Story 3 - CI runs acceptance (Priority: P2)

CI runs the full pytest suite with coverage and the central static checks.

**Independent Test**: `test-ci` on a clean checkout runs the triage tiers and
reports per-check results.

## Requirements

- **FR-001**: A public focused recipe MUST run one test module or case through
  the shared focused runner. *Current state: met (`test-file`).*
- **FR-002**: Focused runs MUST stay within the shared focused bound (60 s in
  `ai-test-focus`) and write their logs under the Git common directory.
  *Current state: met by delegation to `ai-test-focus`.*
- **FR-003**: `test-commit` and `test-push` MUST check only staged and outgoing
  files and MUST NOT install, build or run the full suite. *Current state: met
  (central `local-check.py`).*
- **FR-004**: Recipe documentation MUST state what each recipe runs. *Current
  state: met after this change; before it, `test-push` was documented as "Run
  the full Python test suite before pushing", which the central recipe does
  not do.*
- **FR-005**: Preparation (`install`, `setup`, `_test-target`) MUST stay
  private. *Current state: met.*
- **FR-006**: Tests MUST own their state: temporary vaults, repositories and
  remotes, never `~/.agent-memory-vault`. *Current state: met.*
- **FR-007**: Timing history of focused runs and hooks MUST be kept where the
  global default says it ships with the repository. *Current state: not met;
  the central runner keeps logs under the Git common directory and timing out
  of Git. The conflict between the global default and the central
  implementation is
  [dzackgarza/ai#84](https://github.com/dzackgarza/ai/issues/84).*

## Success Criteria

- **SC-001**: A contributor exercises any one test module with a single public
  command and no install step.
- **SC-002**: No hook runs the full suite, a build or an install.

## Assumptions

- `ai-test-focus` and `~/ai-review-ci` are installed on the contributor's
  machine; CI provisions them itself.
- `uv` resolves the `dev` dependency group.
