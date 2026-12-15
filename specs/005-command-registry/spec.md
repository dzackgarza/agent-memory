# Feature Specification: One command registry and shared card CLI handlers

**Feature Branch**: `005-command-registry`

**Created**: 2026-12-15

**Status**: Draft

**Input**: Issue [#128](https://github.com/dzackgarza/agent-memory/issues/128), including the absorbed shared card-creation persistence requirement, and findings AM-128-F01 and AM-128-ROLLBACK-02. This specification preserves the shipped CLI contract in [specs/001-memory-cli/spec.md](../001-memory-cli/spec.md).

## User Scenarios & Testing

### User Story 1 - The CLI framework owns command declarations (Priority: P1)

A contributor changes a card command, a root command or the inspect schema advertisement. The same Cyclopts command declarations supply dispatch, generated card groups, static root membership and the advertised command lists.

**Why this priority**: Parallel name tables and handwritten generated handlers duplicate the CLI framework and can drift.

**Independent Test**: Focused CLI schema, help, validation and registration tests in `just test-file tests/test_cli_workflows.py` pass with unchanged output.

**Acceptance Scenarios**:

1. **Given** the generic card and generated type groups, **When** update, delete or show is invoked, **Then** the same `card_update_command`, `card_delete_command` and `card_show_command` callables are registered under each group with unchanged option text and ID semantics.
2. **Given** generic and generated add commands, **When** help or add is invoked, **Then** only the distinct positional signature/help remains; body handling, option aliases and `add_card` invocation are shared.
3. **Given** a malformed project card schema, **When** a valid static command such as global `list` runs, **Then** it remains usable; the startup schema gate applies only where command membership requires it.
4. **Given** a card type named `list` in a valid domain schema, **When** direct `inspect_schema(cwd=...)` runs, **Then** it still advertises the domain type metadata, while full CLI registration still rejects the root-name collision as today.

### User Story 2 - Advertised lists derive from the registration path (Priority: P1)

An agent runs `inspect schema --format json` or inspects command help. Ordered root, inspect, card, todo and conditional plan lists match what is actually registered, without a second parallel list.

**Why this priority**: Handwritten command lists in `cli.py` and `operations.py` duplicate registration and can disagree with dispatch.

**Independent Test**: Focused cases `test_inspect_schema_advertises_plan_progress_command`, `test_inspect_schema_operation_uses_explicit_cwd_for_project_schema`, `test_inspect_schema_advertises_configured_global_vault_card_types_when_unbound`, and `test_inspect_schema_advertises_packaged_defaults_when_no_vault_initialized`.

**Acceptance Scenarios**:

1. **Given** a project/global/default schema with optional plan and custom types, **When** inspect schema runs, **Then** JSON keys, type metadata including `queue-item`, ordered command lists and plan presence match current behavior.
2. **Given** explicit `cwd` different from process cwd, **When** `inspect_schema(cwd=...)` is called programmatically, **Then** it resolves the schema relative to that cwd without circular imports or process-cwd dependence.
3. **Given** a schema with a root-name collision, **When** the CLI constructs its app, **Then** the existing collision assertion applies; direct domain inspection is not forced through full CLI root-group attachment.

### User Story 3 - One card create/commit/rollback operation (Priority: P1)

A user adds a project card, generated type card or global queue item. All routes share one create/commit/rollback/result operation; only their policy adapters differ. On a commit failure, the new card is absent, unrelated staged entries remain untouched and every pre-existing directory still exists.

**Why this priority**: Project and queue add currently duplicate the create/commit/rollback sequence, and the shared rollback deletes pre-existing empty directories.

**Independent Test**: Focused cases in `just test-file tests/test_cli_workflows.py` and `just test-file tests/test_card_storage.py` plus a forced commit-failure fixture with pre-existing empty directories.

**Acceptance Scenarios**:

1. **Given** a successful project, generated or queue add, **When** it completes, **Then** exactly the new card path is committed under the existing operation message and result shape.
2. **Given** a forced commit failure for either card-add route or queue add, **When** the operation fails, **Then** the card is absent, unrelated staged paths remain untouched, existing empty card directories are preserved, only newly created empty directories are removed and the same typed `VaultCommitError` is surfaced.
3. **Given** project and queue assignment policies, **When** fields are parsed, **Then** project UNSET removal, queue convenience flags plus extra assignments, generated queue IDs, global schema admission and summary-derived body remain unchanged.

### Edge Cases

- Preserve all existing commands, aliases, positional arity, flags, defaults, generated help, JSON output, typed errors and startup dependency gates.
- Preserve bare-group misuse diagnostics and queue restrictions; do not infer them merely from group existence.
- Preserve repeated `--set` values, list ordering, body/body-file mutual exclusion and validation error text.
- Keep `card_types` metadata separate from generated root groups: `queue-item` is advertised as schema metadata but does not receive a root group.
- Preserve pre-existing directory state for both empty queue roots and empty project card containers, including own-directory placement.

## Requirements

### Functional Requirements

- **FR-001**: Cyclopts MUST own the command tree. Register the existing shared card handlers under generic and generated card groups; remove the three generated handler copies and retain only distinct add positional signatures/help while sharing add option aliases and invocation logic.
- **FR-002**: Static root command membership MUST be derived from registered static commands before generated types are added, excluding framework meta flags. `ROOT_COMMAND_NAMES` and duplicate inspect/command tuples or equality assertions MUST be removed. Collision checks and startup schema-error policy use the derived membership.
- **FR-003**: `inspect schema` MUST derive ordered inspect, card, todo and conditional plan command lists from the same registration path, filtering framework flags and preserving current JSON shape/order. Extract domain payload construction from advertisement rather than duplicating command names; keep the direct `inspect_schema(cwd=...)` operation working with explicit cwd and a valid domain schema whose type name collides with a CLI root name.
- **FR-004**: Preserve packaged fallback, unbound configured global schema, project override, malformed-schema behavior, help without dependencies, queue restrictions, bare-group misuse and all startup dependency gates. Valid static commands not requiring card schema stay usable when project schema loading fails.
- **FR-005**: Generic card add, generated type add and queue add MUST share one internal card-create operation that performs create, path-scoped commit, rollback on commit failure, error translation and result assembly. Public `add_card` and `add_queue_item` remain policy adapters resolving schema, IDs, placement, fields, body and commit message before calling it.
- **FR-006**: The shared rollback MUST remove only directories created by the current operation and remaining empty. It MUST preserve directories that existed before creation, including empty queue roots and empty parent containers.
- **FR-007**: Preserve the existing assignment parser and policy differences: project add removes `UNSET_FIELD` assignments before creation; queue add passes parsed fields as-is; status materialization remains in `create_card`; keep update/delete/migration/note transactions outside this boundary.
- **FR-008**: Do not build a transaction framework or move Git logic into the card schema/storage owner. Reuse `create_card`, path-scoped `commit_vault_changes` and rollback logic; keep `StoredStatusPolicy` doctor behavior independent.

### Key Entities

- **Command registration**: The Cyclopts app/subapps and command metadata built once from shared handlers and active schema policy.
- **Command projection**: The ordered lists and schema metadata advertised from the actual registration path.
- **Card creation operation**: One internal create/commit/rollback/result function shared by project, generated and queue policy adapters.
- **Created-directory set**: The directories created by an add operation, used to scope rollback.

## Success Criteria

- **SC-001**: No duplicate generated CRUD implementations or parallel command-name registries remain; command membership and advertisement derive from registered commands.
- **SC-002**: All existing CLI help, schema advertisement, dispatch, error and startup behavior remains unchanged, including explicit-cwd operation inspection and collision-bearing domain schema behavior.
- **SC-003**: Project, generated and queue add use one create/commit/rollback implementation; forced commit failure preserves pre-existing empty directories and unrelated staged state and returns the same typed error.
- **SC-004**: No new CLI framework, generic transaction layer or public command change is introduced.

## Assumptions

- Cyclopts 4.18.0 already supports same-callable subapp registration and app iteration; no new dependency is needed.
- Direct `inspect_schema` advertises valid domain schema metadata even when the schema cannot be attached to the full CLI because of a root-name collision; this distinction is intentional.
