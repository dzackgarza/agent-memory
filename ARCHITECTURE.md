# agent-memory: source architecture

Inspected commit: [`492bb1e4699ce821c9892165dd1b3c432bf9663c`](https://github.com/dzackgarza/agent-memory/tree/492bb1e4699ce821c9892165dd1b3c432bf9663c). Inspection date: **2026-12-11**.

agent-memory is a filesystem-backed memory and card CLI with a compiled Rust extension. Python owns project binding, metadata, indexes, schema-driven cards, search orchestration, inspection, and synchronization. Rust adapts the external liwe graph library for document retrieval and graph-preserving edits. Markdown files are authoritative; Git, zk and probe are external processes called by the implementation.

This document describes the checked-in implementation and configuration. The canonical model is [model.c4](docs/architecture/model.c4); [rendered views](docs/architecture/README.md), [native JSON](docs/architecture/model.json), and the [tracked source census](docs/architecture/source-files.csv) accompany it.

## Entrypoints and implemented scope

`agent-memory` and `python -m agent_memory` enter `cli.main`. The registry exposes memory CRUD, search, inspection, maintenance, plans/todos, queue, card and sync groups. Active card types add schema-specific CLI groups. [pyproject.toml](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/pyproject.toml); [src/agent_memory/__main__.py](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/__main__.py); [src/agent_memory/cli.py#L810-L881](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/cli.py#L810-L881)

Maturin builds `agent_memory._iwe` from `rust/lib.rs`; callers normally reach it through the typed Python facade. [pyproject.toml](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/pyproject.toml); [Cargo.toml](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/Cargo.toml); [src/agent_memory/iwe.py](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/iwe.py); [rust/lib.rs](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/rust/lib.rs)

## Subsystems and ownership

Each element below has a semantic responsibility. Multiple elements may cite one large implementation file; the census assigns that file one primary owner, while the model records its internal responsibilities and calls.

### `project.cli` — Command registration and presentation

Cyclopts dispatches memory CRUD, search modes, inspection, maintenance, queue, card, todo, doctor and synchronization commands. Active card schemas add type-specific command groups; command admission checks dependencies and reports typed operation errors.

Implementation: [src/agent_memory/cli.py#L810-L881](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/cli.py#L810-L881); [src/agent_memory/cli.py#L988-L1026](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/cli.py#L988-L1026); [src/agent_memory/__main__.py](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/__main__.py).

### `project.engine` — Vault operations and shared records

Coordinates the independent responsibilities below in operations.py; typed scope, visibility, listing and note metadata contracts live in models.py. This is the primary census owner of the large orchestration file. Existing plan/todo/card operations remain implemented alongside the restriction on add_memory(type=plan).

Implementation: [src/agent_memory/operations.py](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py); [src/agent_memory/models.py](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/models.py).

### `project.engine.binding` — Vault initialization and project binding

Initializes Git/zk-backed vaults, root and section indexes, card schema defaults and project registry; binds repository .agents/.hermes symlinks and writes an AGENTS pointer. Resolves project configuration from those links, including a primary-worktree fallback; global resolution accepts AGENT_MEMORY_VAULT.

Implementation: [src/agent_memory/operations.py#L526-L632](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L526-L632); [src/agent_memory/operations.py#L2291-L2411](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L2291-L2411); [src/agent_memory/operations.py#L2738-L2859](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L2738-L2859).

### `project.engine.note_lifecycle` — Memory lifecycle and index reconciliation

Creates, revises, promotes/moves, splits, merges and deletes notes while keeping index links, frontmatter and backlinks consistent. Deletion has explicit blocked/orphan/repoint dispositions. Normalization reconciles OKF metadata before native graph rendering; mutations stage and commit affected vault paths.

Implementation: [src/agent_memory/operations.py#L635-L816](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L635-L816); [src/agent_memory/operations.py#L1065-L1109](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L1065-L1109); [src/agent_memory/operations.py#L1607-L1754](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L1607-L1754); [src/agent_memory/operations.py#L3311-L3480](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L3311-L3480).

### `project.engine.search` — Scoped search and ranking

Combines key matches, ripgrep exact text, zk fuzzy matches and probe ranked search. Deduplicates by memory key, filters active/archived visibility, budgets ranked results across selected roots and reports skipped files separately from scored results.

Implementation: [src/agent_memory/operations.py#L1112-L1313](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L1112-L1313); [src/agent_memory/operations.py#L1385-L1584](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L1385-L1584); [src/agent_memory/operations.py#L2950-L2959](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L2950-L2959).

### `project.engine.inspection` — Graph inspection, export and diagnostics

Scans notes/indexes into typed findings; reports overview, schema, paths, trees, links, outlines, statistics and recent notes. Parses Markdown and wikilinks, rewrites links, checks broken targets, and exports a graph-shaped JSON result. doctor includes dependency, binding and card findings.

Implementation: [src/agent_memory/operations.py#L1757-L1833](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L1757-L1833); [src/agent_memory/operations.py#L3154-L3271](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L3154-L3271); [src/agent_memory/operations.py#L3483-L4303](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L3483-L4303).

### `project.engine.plans` — Plan progress, cards and global queue orchestration

Updates legacy plan todo trees and computes progress. Routes card CRUD/migration/DAG operations through the configured schema and storage modules. Global queue items use a separate queue-item type and queue root; local card validation distinguishes the project dependency closure from unrelated vault findings.

Implementation: [src/agent_memory/operations.py#L819-L1038](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L819-L1038); [src/agent_memory/operations.py#L4306-L4680](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L4306-L4680).

### `project.engine.sync` — Git synchronization and timer lifecycle

Commits changed vault paths, fetches and rebases onto origin, pushes successful synchronization and records sync-state JSON. On rebase conflict it first aborts rebase, creates a conflict branch at the preserved pre-rebase head, pushes that branch and then resets the working branch to origin. Creates/removes user systemd service/timer files and enablement symlinks; it does not implement Git or the systemd scheduler.

Implementation: [src/agent_memory/operations.py#L1844-L2261](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L1844-L2261).

### `project.cards` — Schema-driven card system

Loads global/project/default YAML card schemas and builds Pydantic models; validates field types, statuses, references and container rules before records enter persistent storage.

Implementation: [src/agent_memory/cards/loader.py](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/cards/loader.py); [src/agent_memory/cards/config.py](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/cards/config.py); [src/agent_memory/cards/factory.py](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/cards/factory.py).

### `project.cards.storage` — Card placement and CRUD

Locates cards by ID, computes parent-dependent file paths, splits and renders YAML frontmatter and Markdown body, validates create/update payloads and performs filesystem writes/deletion.

Implementation: [src/agent_memory/cards/storage.py](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/cards/storage.py).

### `project.cards.integrity` — Graph, status and containment validation

Checks reference existence, containment, dependency cycles, status hierarchy, sibling order, filesystem hierarchy and inherited tags. DAG generation emits dependency, sequence and containment relationships; migration converts source plan files into configured card placement.

Implementation: [src/agent_memory/cards/validation.py](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/cards/validation.py); [src/agent_memory/cards/dag.py](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/cards/dag.py); [src/agent_memory/cards/migration.py](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/cards/migration.py).

### `project.native` — IWE graph adapter

The Python facade calls the compiled _iwe module. PyO3 maps errors and exports retrieve/squash/rename/delete/extract/inline/normalize. Rust loads a liwe Graph, delegates graph operations, applies create/update/remove changes, and renders retrieval frontmatter/body. Normalization stages temporary files before replacing originals.

Implementation: [src/agent_memory/iwe.py](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/iwe.py); [src/agent_memory/_iwe.pyi](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/_iwe.pyi); [rust/lib.rs](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/rust/lib.rs); [rust/ops.rs](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/rust/ops.rs); [rust/render.rs](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/rust/render.rs).

### `project.defaults` — Bundled configuration and agent instructions

Ships default global settings and card schema plus agent-memory and vault-maintenance skill text. Operations load these with importlib.resources and expose skill text through maintain skill; they are runtime resources rather than a separate service.

Implementation: [src/agent_memory/defaults/global.toml](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/defaults/global.toml); [src/agent_memory/defaults/cards.yaml](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/defaults/cards.yaml); [src/agent_memory/operations.py#L272-L340](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L272-L340).

### `project.vault` — External-location vault state

The repository defines the data layout for Markdown notes/indexes/cards, _meta/projects.toml, _meta/cards.yaml, zk notebook index and Git history. Actual user vault contents live outside this source package.

Implementation: [src/agent_memory/operations.py#L526-L558](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L526-L558); [src/agent_memory/cards/storage.py](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/cards/storage.py).

### `project.build` — Packaging and tool provisioning

Maturin builds the PyO3 extension and packages src/agent_memory; Cargo pins liwe and PyO3 requirements. Just recipes provision the CLI, ripgrep, zk and probe and delegate Python QC to ai-review-ci. A scheduled/manual GitHub workflow delegates the ambient tier to the reusable ai-review-ci QC workflow with read-only contents/issues permissions.

Implementation: [pyproject.toml](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/pyproject.toml); [Cargo.toml](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/Cargo.toml); [justfile](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/justfile); [.github/workflows/ambient.yml](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/.github/workflows/ambient.yml).

### `project.tests` — CLI and card/native regression suites

Tests exercise CLI workflows, graph links, card storage/schema/validation parity, migration, DAGs, plan fields, project binding, lifecycle and packaging. These sources are test evidence areas, not production subsystems.

Implementation: [tests/test_cli_workflows.py](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/tests/test_cli_workflows.py); [tests/test_card_validation_parity.py](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/tests/test_card_validation_parity.py); [tests/test_project_binding_index_independence.py](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/tests/test_project_binding_index_independence.py).

### `project.workflow` — Installed development scaffolding

Installed Spec Kit shell/PowerShell scripts, templates, integration metadata and workflow resources are inherited development support. The skills/agent-memory path is an integration link to the memory instructions.

Implementation: [.specify/scripts/bash/common.sh](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/.specify/scripts/bash/common.sh); [.specify/integration.json](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/.specify/integration.json).

## Runtime and data flows

### Create a memory

The CLI selects scope/type/title/content. add_memory resolves context, renders validated metadata and body, creates a Markdown file, appends its section-index link, rebuilds the zk notebook index and commits the selected paths. The implementation rolls back a new note/index mutation when that commit fails. [src/agent_memory/operations.py#L635-L679](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L635-L679)

### Search and inspect

Search resolves project/global roots, combines key/exact/fuzzy matches and separately obtains ranked probe results. It returns visibility-filtered records and findings. Inspection instead scans typed notes/indexes, parses graph links and emits JSON trees or graph exports; it does not delegate all inspection to the Rust engine. [src/agent_memory/operations.py#L1112-L1137](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L1112-L1137); [src/agent_memory/operations.py#L1385-L1520](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L1385-L1520); [src/agent_memory/operations.py#L3483-L3728](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L3483-L3728)

### Schema-driven card lifecycle

The active schema is loaded from the selected vault/project or packaged defaults; Pydantic classes validate fields. Card operations compute placement and write frontmatter/body. Validation scans cross-project records but reports the local card dependency closure separately, and DAG output is generated from dependency, sequence and containment edges. [src/agent_memory/cards/loader.py](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/cards/loader.py); [src/agent_memory/cards/factory.py](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/cards/factory.py); [src/agent_memory/cards/storage.py](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/cards/storage.py); [src/agent_memory/operations.py#L4630-L4680](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L4630-L4680)

### Synchronization lifecycle

A sync run commits dirty vault state, fetches origin and rebases. Success pushes the branch; conflict handling first aborts the rebase, creates a conflict branch at the preserved head, pushes it and then resets the working branch to origin. A sync-state file records the result. Optional unit files schedule the same CLI invocation through user systemd. [src/agent_memory/operations.py#L1963-L2018](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L1963-L2018); [src/agent_memory/operations.py#L2074-L2261](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L2074-L2261)

### Verified interfaces

| Source → destination | Actual interface and evidence |
| --- | --- |
| `project.cli` → `project.engine.binding` | Initializes and resolves vault/project context. init_project_command -> init_project; maintain_init_global -> init_global_vault. [src/agent_memory/cli.py#L150-L181](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/cli.py#L150-L181) |
| `project.cli` → `project.engine.note_lifecycle` | Dispatches note mutations and graph maintenance. add/update/delete/retrieve/maintain callbacks call operations functions. [src/agent_memory/cli.py#L184-L256](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/cli.py#L184-L256); [src/agent_memory/cli.py#L512-L560](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/cli.py#L512-L560) |
| `project.cli` → `project.engine.search` | Dispatches search modes. search_default/search_content_command/search_metadata_command/search_keys_command call the corresponding search functions. [src/agent_memory/cli.py#L308-L370](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/cli.py#L308-L370) |
| `project.cli` → `project.engine.inspection` | Dispatches inspection and doctor. inspect_commands registry and doctor_command select inspection operations. [src/agent_memory/cli.py#L373-L509](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/cli.py#L373-L509); [src/agent_memory/cli.py#L810-L862](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/cli.py#L810-L862) |
| `project.cli` → `project.engine.plans` | Dispatches card, queue and plan operations. card_* and queue_* commands plus generated card groups route to operations. [src/agent_memory/cli.py#L601-L747](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/cli.py#L601-L747); [src/agent_memory/cli.py#L865-L881](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/cli.py#L865-L881) |
| `project.cli` → `project.engine.sync` | Dispatches synchronization lifecycle. sync run/status/install/enable/disable/remove callbacks call sync operations. [src/agent_memory/cli.py#L750-L779](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/cli.py#L750-L779) |
| `project.engine.binding` → `project.defaults` | Reads packaged initialization defaults. default_cards_schema_text and starter_config read importlib.resources. [src/agent_memory/operations.py#L326-L340](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L326-L340); [src/agent_memory/operations.py#L478-L523](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L478-L523) |
| `project.engine.binding` → `project.vault` | Creates vault indexes, schema and registry. init_global_vault and init_project write root/section indexes and project registry. [src/agent_memory/operations.py#L526-L632](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L526-L632) |
| `project.engine.note_lifecycle` → `project.native` | Delegates graph-preserving document edits. retrieve_memory -> iwe.retrieve; deletion -> iwe.delete; move/split/merge use rename/extract/inline. [src/agent_memory/operations.py#L1065-L1109](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L1065-L1109); [src/agent_memory/operations.py#L1607-L1754](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L1607-L1754) |
| `project.native` → `liwe` | Calls external graph algorithms. Graph::from_path and liwe_rename/liwe_delete; DocumentReader::retrieve_many; normalize exports Graph. [rust/ops.rs#L42-L138](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/rust/ops.rs#L42-L138); [rust/ops.rs#L282-L347](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/rust/ops.rs#L282-L347) |
| `project.native` → `project.vault` | Applies graph changes to Markdown files. apply_changes removes/creates/updates document files; normalize stages then renames. [rust/ops.rs#L59-L90](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/rust/ops.rs#L59-L90); [rust/ops.rs#L282-L347](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/rust/ops.rs#L282-L347) |
| `project.engine.search` → `search_tools` | Runs exact, fuzzy and ranked search. run_ripgrep_search; zk_search_root; probe_search_root invoke external commands and parse output. [src/agent_memory/operations.py#L1453-L1520](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L1453-L1520); [src/agent_memory/operations.py#L2950-L2959](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L2950-L2959) |
| `project.engine.plans` → `project.cards` | Loads active schema and constructs card models. load_card_system -> load_card_system_config/build_card_models. [src/agent_memory/operations.py#L4306-L4319](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L4306-L4319) |
| `project.engine.plans` → `project.cards.storage` | Validates and writes card records. add_card/add_queue_item -> create_card; update_card_record -> write_card_updates. [src/agent_memory/operations.py#L4406-L4553](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L4406-L4553) |
| `project.engine.plans` → `project.cards.integrity` | Validates graph closure and writes DAG/migration. validate_card_records -> validate_cards; write_card_dag -> render_dag; migrate_cards -> migrate_plans. [src/agent_memory/operations.py#L4630-L4680](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L4630-L4680) |
| `project.cards.storage` → `project.vault` | Persists validated card frontmatter and body. create_card/update_card write_text; delete_card unlinks the located path. [src/agent_memory/cards/storage.py#L106-L173](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/cards/storage.py#L106-L173) |
| `project.engine.sync` → `git` | Commits, fetches, rebases and pushes. commit_vault_changes; sync_vault; push_sync_conflict_branch invoke git subprocesses. [src/agent_memory/operations.py#L1844-L1869](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L1844-L1869); [src/agent_memory/operations.py#L2205-L2261](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L2205-L2261) |
| `project.engine.sync` → `systemd` | Writes user scheduling configuration. render_sync_service emits python -m agent_memory sync run; install writes units and enable creates timer-wants symlink. [src/agent_memory/operations.py#L2074-L2143](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L2074-L2143) |
| `project.build` → `qc` | Delegates shared quality checks. test-commit/test-push/test-ci invoke ai-review-ci/justfiles/python.just. [justfile#L35-L59](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/justfile#L35-L59) |
| `project.build` → `qc` | Schedules the external ambient quality workflow. ambient.yml schedule is 0 7 * * *; jobs.ambient uses ai-review-ci/_qc.yml@main with tier ambient and profile python. [.github/workflows/ambient.yml](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/.github/workflows/ambient.yml) |

## Persistence, configuration, and lifecycle

Markdown notes/indexes and YAML card frontmatter are authoritative user data. The _meta project registry and card schema govern binding and record interpretation. zk maintains a derived notebook index. Project identity is resolved through .agents/.hermes links, including worktree lookup, rather than inferred from an arbitrary index record. [src/agent_memory/operations.py#L526-L632](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L526-L632); [src/agent_memory/operations.py#L2738-L2785](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L2738-L2785); [src/agent_memory/cards/storage.py](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/cards/storage.py)

The package operates with the invoking user’s filesystem and Git authority. It has typed placement, schema, backlink and metadata validation; it does not expose an HTTP authorization service. Git owns remote authentication, and systemd owns scheduled process execution. [src/agent_memory/operations.py#L1065-L1109](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L1065-L1109); [src/agent_memory/operations.py#L1836-L1869](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L1836-L1869); [src/agent_memory/cards/validation.py](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/cards/validation.py)

## External delegation and inherited behavior

Owned Rust code is an adapter and renderer around the external liwe crate. Graph loading, document reading and rename/delete/edit algorithms cross that library boundary; the owned adapter applies returned file changes. [Cargo.toml](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/Cargo.toml); [rust/ops.rs](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/rust/ops.rs); [rust/render.rs](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/rust/render.rs)

Search and indexing delegate to ripgrep, zk and probe; Git synchronization and scheduling delegate to Git and user systemd. The Python code owns selection, output parsing, failure classification, persistence and invocation parameters. [src/agent_memory/operations.py#L1453-L1520](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L1453-L1520); [src/agent_memory/operations.py#L2074-L2261](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/src/agent_memory/operations.py#L2074-L2261)

## Build, test, and deployment ownership

The native extension and Python package share a Maturin/Cargo build. The Just install recipes prepare external tools; QC delegates to ai-review-ci. Tracked tests cover the CLI, native graph semantics, card rules/storage, status lifecycle, migration, packaging and project binding. They were inspected as test areas without running vault mutations or external synchronization. [pyproject.toml](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/pyproject.toml); [Cargo.toml](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/Cargo.toml); [justfile](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/justfile); [tests/test_cli_workflows.py](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/tests/test_cli_workflows.py); [tests/test_card_validation_parity.py](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/tests/test_card_validation_parity.py); [tests/test_project_binding_index_independence.py](https://github.com/dzackgarza/agent-memory/blob/492bb1e4699ce821c9892165dd1b3c432bf9663c/tests/test_project_binding_index_independence.py)

## Ownership remediation plans

The checked-in implementation above remains current until the linked work
units land. Canonical specs, plans and tasks for the deduplicated ownership
issues are:

| Issue | Feature |
| --- | --- |
| #125 | `specs/002-card-relationship-model/` |
| #126 | `specs/003-note-wire-contract/` |
| #127 | `specs/004-note-link-relation/` |
| #128 | `specs/005-command-registry/` |
| #129 | `specs/006-search-context/` |
| #130 | `specs/007-okf-index-editing/` |
| #131 | `specs/008-link-sync-work-tracking/` |

The plans preserve the portable Markdown vault, card/work-tracking records
until verified transfer, the `liwe` mutation/retrieve boundary and the
existing synchronization contract. #127 records any pinned IWE read-only
projection gap; #130 keeps the complete normalization failure boundary under
baseline SC-002; #131 keeps live work tracking until a verified inventory and
obligation transfer.

## Source coverage

The pinned tracked tree contains **99 paths**. The source census contains **85 implementation, configuration, build, test, and runtime-content paths**. The remaining **14 paths** are classified explicitly below. Counts come from the complete tracked tree before source filtering; this is ownership coverage, not a claim that every line was executed or individually inspected.

| Included role | Paths |
| --- | ---: |
| build-configuration | 7 |
| dependency-lock | 1 |
| implementation | 20 |
| inherited-development-tooling | 31 |
| runtime-resource | 12 |
| test | 14 |

| Excluded path or prefix/pattern | Paths | Classification and reason |
| --- | ---: | --- |
| `.pr/` | 9 | historical-review-material: Review artifacts are not implementation evidence. |
| `Root prose` | 4 | documentation: Repository prose and design transcript; code and manifests supply the architecture facts. |
| `tool-artifacts/` | 1 | generated-data-placeholder: Empty tool-output placeholder. |

The census pins each tracked blob and assigns one fully qualified model owner. Generated implementation remains included with its own role. External libraries and services are boundary elements, not counted as repository-owned source. Historical issue discussions, pull-request discussion, complaints, and earlier audits were not used as architectural evidence.

## Regenerating the standard views

From the repository root:

```bash
npx --yes likec4@1.61.1 validate --max-warnings 0 docs/architecture
npx --yes likec4@1.61.1 export markdown docs/architecture
npx --yes likec4@1.61.1 export json --pretty --skip-layout -o docs/architecture/model.json docs/architecture
```

Validation for this documentation change checks the LikeC4 model and its exports. No application workload or live service operation is needed to regenerate these views.
