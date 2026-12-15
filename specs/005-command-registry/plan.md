# Implementation Plan: One command registry and shared card CLI handlers

**Branch**: `005-command-registry` | **Date**: 2026-12-15 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/005-command-registry/spec.md` and issue [#128](https://github.com/dzackgarza/agent-memory/issues/128).

## Summary

Consolidate CLI declarations onto the existing Cyclopts app registration, derive static membership and inspect-schema command lists from actual registrations, remove generated CRUD copies, and share one card-create/commit/rollback operation with directory-provenance rollback across project, generated and queue add routes.

## Technical Context

**Language/Version**: Python 3.14

**Primary Dependencies**: Cyclopts 4.18.0, Pydantic 2.12.0, existing CLI/storage/operations modules

**Storage**: Existing Markdown card files and vault Git; no new persistence

**Testing**: pytest via `just test-file`

**Target Platform**: Linux CLI

**Project Type**: Single project CLI and library

**Performance Goals**: Not stated by the request

**Constraints**: Preserve all help, output, startup gates, misuse diagnostics, Git scoping and typed errors; no generalized transaction framework

**Scale/Scope**: `src/agent_memory/cli.py`, `src/agent_memory/operations.py`, `src/agent_memory/cards/storage.py`, CLI/storage tests

## Constitution Check

- M1: remains a thin composition layer over Cyclopts, schema/storage and Git.
- M2/M5: plain files remain authoritative; failures preserve unrelated work and existing state.
- M5/M6: no card capability removal; this is a CLI/persistence-ownership refactor.
- E1: existing CLI, instance and storage tests remain acceptance.

No constitution violation requires justification.

## Project Structure

```text
specs/005-command-registry/
├── spec.md
├── plan.md
└── tasks.md
src/agent_memory/
├── cli.py                 # Single registration path, derive membership and schema projections
├── operations.py          # Shared card-create/dispatch logic and schema projection inputs
└── cards/storage.py       # Record created directories / placement boundary
tests/
├── test_cli_workflows.py
└── test_card_storage.py
```

**Structure Decision**: Keep registration in `cli.py`, domain schema resolution in `operations.py`/`cards/loader.py`, card placement/validation/serialization in `cards/storage.py`, and Git commit/rollback reuse in `operations.py`. No new module or framework is required.

## Decisions

- **Single registration**: Register `card_update_command`, `card_delete_command` and `card_show_command` under generated groups directly; delete generated update/delete/show factories. Use shared option aliases/helpers for generic and generated add signatures while keeping the two positional/help forms. Register shared validate/dag/migrate callables where currently placed.
- **Derived static membership**: Build the static app first, then take its registered root commands excluding meta flags (help/version) to obtain membership for collision checks and `command_requires_card_schema`. Delete `ROOT_COMMAND_NAMES` and the inspect tuple equality assertion.
- **Command advertisement**: Derive ordered inspect/card/todo/conditional plan lists from fresh configured registration app(s) at the CLI boundary. Keep schema payload construction in operations/loader, but accept the command projection from the CLI boundary or a small explicit-config app builder shared by both surfaces. For direct `inspect_schema(cwd=...)`, construct a configured command app without attaching generated root groups that would trigger root collision rejection; use schema metadata for `card_types` while command lists come from the registration path. Preserve queue-item metadata distinction and explicit-cwd resolution.
- **Shared create/commit/rollback**: Add one internal `create_committed_card`-style operation in `operations.py` taking selected vault/root, schema/models, id/type, parent, parsed fields, body and commit message. It calls `create_card`, `commit_vault_changes` scoped to the new path, catches and rolls back on failure, translates stderr with `vault_commit_error_message`, and returns the existing id/path shape. `add_card` and `add_queue_item` become policy adapters only.
- **Directory provenance**: Have `create_card` or its storage placement helper report the directories it actually creates. Pass that set to `rollback_created_vault_path`, which removes the card and then removes only created empty directories. Preserve pre-existing empty directories even when the card was in a newly created subdirectory or the queue root existed empty. Existing parent directories and unrelated staged state remain untouched.
- **Preserved policy boundaries**: Keep assignment parsing in one parser; keep project's `UNSET_FIELD` filtering and queue's as-is fields distinct; keep generated queue ID, global schema admission, summary-derived body and exact commit messages in policy adapters; keep status default materialization in `create_card`.

## Risks and Mitigations

- **Command help drift**: Snapshot help and option metadata for generic add, generated plan add, update/delete/show before removing generated copies.
- **Domain schema vs CLI schema collision**: Test valid card type named `list` through direct `inspect_schema(cwd=...)` and through full CLI construction; ensure operation advertises metadata and CLI still rejects collision.
- **Rollback regression**: Add forced commit-failure tests with pre-existing empty queue root and pre-existing empty card container, asserting directory existence, card absence, unchanged staged entries and typed error.
