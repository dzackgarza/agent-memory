# Feature Specification: agent-memory CLI baseline

**Feature Branch**: `001-memory-cli`
**Created**: 2026-12-12
**Status**: Draft (baseline of shipped behavior, recovered from README.md,
ARCHITECTURE.md, DESIGN-TRANSCRIPT.md and the test suite)
**Input**: Existing behavior of the `agent-memory` command at 5d7cdd5.

This specification records the behavior the repository already ships, so
that later feature specs and refactors (#125–#131) have a stated contract to
preserve. Every Independent Test names an existing test in `tests/`.

## User Scenarios & Testing

### User Story 1 - Bind a repository to the central vault (Priority: P1)

An agent working in a Git repository binds it to the central vault once; the
repository then carries only an `AGENTS.md` memory pointer and `.agents`/
`.hermes` symlinks into the vault project directory.

**Why this priority**: every project-scoped operation depends on it.

**Independent Test**: `tests/test_cli_workflows.py::test_project_initialization_writes_config_indexes_and_agent_pointer`,
`::test_init_project_symlinks_agent_state_directories_to_vault_project`,
`::test_init_project_without_remote_or_project_id_uses_git_root_name`.

**Acceptance Scenarios**:

1. **Given** a repository with a GitHub origin, **When** it is bound, **Then**
   the project id comes from the origin and the vault records the project in
   `_meta/projects.toml`.
2. **Given** no origin and no `--project-id`, **Then** the git root name is
   the project id.
3. **Given** an existing memory pointer block or unmarked `AGENTS.md`, **Then**
   the pointer is replaced or appended, not duplicated
   (`::test_init_project_replaces_existing_agents_memory_pointer`,
   `::test_init_project_appends_agents_memory_pointer_to_unmarked_agents`).
4. **Given** existing agent state directories, **Then** their contents move
   into the vault project (`::test_init_project_migrates_existing_agent_state_into_vault_project`).
5. **Given** the shared search index is locked, **Then** binding still
   completes (`tests/test_project_binding_index_independence.py::test_binding_completes_while_shared_search_index_is_locked`).

### User Story 2 - Add, retrieve, update and delete memories (Priority: P1)

An agent records a decision, trap, advice, context or reference memory in the
global or project scope and later retrieves it by its full vault-relative key.

**Independent Test**: `::test_project_memory_crud_and_search_cross_real_scopes`,
`::test_title_and_content_update_preserve_authoring_timestamp`,
`::test_project_memory_update_rewrites_inbound_wikilinks_on_key_change`,
`::test_delete_requires_backlink_disposition_and_can_repoint_inbound_links`.

**Acceptance Scenarios**:

1. **Given** a key that is a fragment, **Then** `retrieve` does not guess a
   match; search is the discovery path.
2. **Given** an update of title or content, **Then** the authoring timestamp
   and unchanged metadata are preserved; historical values are restored only
   when given explicitly (`::test_update_restores_explicit_historical_metadata`).
3. **Given** a key change, **Then** inbound wikilinks are rewritten.
4. **Given** a delete of a note with inbound links, **Then** the caller must
   choose a backlink disposition.
5. **Given** a commit failure, **Then** an add is rolled back and only the
   operation's paths are committed (`::test_atomic_add_rollback_on_commit_failure`,
   `::test_add_commits_only_operation_pathspecs`).
6. **Given** a plain `plan` memory, **Then** generic `add` refuses it; plans
   are cards (`::test_generic_add_refuses_plain_plan_memory`).

### User Story 3 - Search across scopes (Priority: P1)

An agent searches keys, content (exact, ranked, fuzzy) and metadata in the
project, global or both scopes.

**Independent Test**: `::test_search_keys_uses_scoped_title_key_matches`,
`::test_search_content_ranked_uses_scope_roots`,
`::test_search_metadata_filters_real_frontmatter`,
`::test_search_defaults_to_both_scopes`,
`::test_search_returns_good_records_and_malformed_note_findings`.

**Acceptance Scenarios**:

1. **Given** no scope, **Then** search covers both scopes.
2. **Given** malformed notes, **Then** search returns the good records and
   reports the malformed ones as structured findings, not a traceback.

### User Story 4 - Use global memory without a bound repository (Priority: P1)

From any directory, global operations use `AGENT_MEMORY_VAULT` or the shipped
default vault.

**Independent Test**: `::test_global_add_and_search_run_without_project_binding`,
`::test_global_doctor_runs_without_project_binding`,
`::test_global_op_error_names_init_global_only_when_vault_missing`.

### User Story 5 - Inspect a vault read-only (Priority: P2)

An agent maps the vault (overview, schema, paths, tree, links, outline,
recent, stats, export) without changing it.

**Independent Test**: `::test_inspect_overview_schema_and_paths_map_real_vault`,
`::test_inspect_links_reports_broken_wikilinks_with_file_and_target_evidence`,
`::test_inspect_export_profiles_real_vault`.

### User Story 6 - Maintain the vault (Priority: P2)

Vault-changing maintenance (`init-global`, `move`, `split`, `merge`,
`squash`, `normalize`, `skill`) is separate from reading and CRUD.

**Independent Test**: `::test_maintain_init_global_creates_iwe_backed_layout`,
`::test_maintain_split_merge_and_doctor_real_memory_graph`,
`::test_maintain_move_memory_to_global_rewrites_inbound_wikilinks`,
`::test_maintain_normalize_fails_before_iwe_writes_unreconcilable_frontmatter`,
`::test_maintain_skill_emits_packaged_bytes_unaltered`.

### User Story 7 - Cards with schema-declared fields and statuses (Priority: P2)

Typed cards (plan cards, queue items, papercuts) carry YAML frontmatter
validated against the vault's card schema and a configured status catalog.

**Independent Test**: `::test_plan_cli_lifecycle_and_unified_search`,
`::test_card_add_persists_status_set_defaults_and_explicit_statuses`,
`::test_queue_add_rejects_schema_invalid_items_without_writing`,
`::test_card_update_replaces_the_body_and_leaves_frontmatter_byte_identical`,
`tests/test_status_lifecycle.py::test_config_rejects_workflow_role_status_absent_from_catalog`,
`tests/test_card_validation_parity.py`.

### User Story 8 - Synchronize the vault with Git (Priority: P2)

`sync` commits and pushes vault changes, reports state, installs a user
systemd timer, and on a rebase conflict pushes a conflict branch and restores
`main`.

**Independent Test**: `::test_sync_run_commits_and_pushes_vault_worktree_changes`,
`::test_sync_run_pushes_conflict_branch_and_restores_main_when_rebase_conflicts`,
`::test_sync_install_status_and_remove_systemd_timer_from_unbound_directory`.

### User Story 9 - Fail with guidance, not tracebacks (Priority: P1)

Missing dependencies, missing configuration and CLI misuse produce structured
errors with the next step.

**Independent Test**: `::test_startup_doctor_gate_reports_missing_dependency_before_command_logic`,
`::test_project_commands_without_config_fail_with_first_time_setup_guidance`,
`::test_cli_main_reports_malformed_cards_yaml_without_traceback`,
`::test_cli_misuse_diagnostics`, `::test_bare_command_groups_fail_without_stdout`.

### Edge Cases

- A note without frontmatter can still be deleted
  (`::test_delete_malformed_note_without_frontmatter`).
- Paths containing colons are searchable (`::test_search_content_exact_handles_paths_with_colons`).
- Links inside fenced code blocks are not links (`::test_inspect_links_ignores_links_in_fenced_code_blocks`).
- Index edits preserve CRLF line terminators (`tests/test_operations_links.py::test_replace_index_link_preserves_crlf_terminators`).
- OKF frontmatter conflicts fail loudly without rewriting
  (`tests/test_okf_reconciliation.py::test_reconcile_memory_file_fails_loudly_without_rewriting_conflicts`).
- A legacy harness plan that was never migrated is surfaced by `doctor` and
  `list` (`::test_doctor_and_list_surface_unmigrated_harness_plans`).

## Requirements

- **FR-001**: The vault MUST be plain Markdown with YAML frontmatter; derived
  indexes MUST be rebuildable from it.
- **FR-002**: Graph, read and rename/delete/edit operations MUST go through
  IWE (`liwe`); search MUST go through ripgrep, zk and Probe; sync through Git;
  scheduling through user systemd. Read-only CLI navigation and export MAY
  project raw Markdown link occurrences directly when the pinned IWE binding
  lacks the required raw-source, ordering or lazy-read behavior; the owning
  feature MUST record the measured gap, and the projection MUST NOT create a
  mutation path, persistent graph or second backlink engine.
- **FR-003**: Project identity MUST resolve origin → git root name → explicit
  `--project-id`.
- **FR-004**: `retrieve` MUST require a full vault-relative key.
- **FR-005**: Updates MUST preserve the authoring timestamp and unchanged
  metadata.
- **FR-006**: `inspect` and `search` MUST NOT mutate the vault.
- **FR-007**: Each write MUST commit only its own paths and roll back on
  commit failure. `maintain normalize` MUST restore pre-invocation bytes or
  absence for every path it changes when any failure occurs after writes
  begin, MUST preserve unrelated edits and MUST create no unintended commit.
- **FR-008**: Commands MUST run the startup dependency gate before command
  logic and report missing tools as structured errors.
- **FR-009**: Automatic vault synchronization MUST commit and publish manual
  vault edits, preserve both versions of same-line divergence with recoverable
  conflict handoff, continue main-branch synchronization after divergence and
  report synchronization status honestly.
- **FR-010**: Live work-tracking capabilities and the portable Markdown
  knowledge vault MUST NOT be removed until an inventory of actual callers and
  moved records verifies transfer of every open obligation with its IDs,
  order, prerequisites, acceptance criteria and evidence.

## Key Entities

- **Vault**: Git repository of Markdown notes, `_meta/projects.toml`, card
  schema and status catalog.
- **Memory note**: Markdown file with typed frontmatter (decision, trap,
  advice, context, reference) in the global or a project scope.
- **Card**: schema-validated note (plan, queue item, papercut) with status.
- **Project binding**: `AGENTS.md` pointer plus `.agents`/`.hermes` symlinks.

## Success Criteria

- **SC-001**: Every user story's Independent Test passes against a temporary
  vault.
- **SC-002**: No command leaves a partial write after a failure.

## Open decisions

The owned-code surface is under review for replacement by standard
components; these issues own the direction and must preserve the behavior
above:

- [#125](https://github.com/dzackgarza/agent-memory/issues/125)–[#130](https://github.com/dzackgarza/agent-memory/issues/130):
  Markdown parser, one search context, one command registry, one note-link
  relation, Pydantic wire contract, schema-derived card relationships.
- [#131](https://github.com/dzackgarza/agent-memory/issues/131): simplify
  vault link, sync and work tracking under its corrected scope and issue #6.
- Reinvention audit row in [dzackgarza/ai#78](https://github.com/dzackgarza/ai/issues/78).

## Ownership remediation plans

Each independent ownership work unit has a canonical feature plan:

- [specs/002-card-relationship-model/spec.md](../002-card-relationship-model/spec.md) — #125
- [specs/003-note-wire-contract/spec.md](../003-note-wire-contract/spec.md) — #126
- [specs/004-note-link-relation/spec.md](../004-note-link-relation/spec.md) — #127
- [specs/005-command-registry/spec.md](../005-command-registry/spec.md) — #128
- [specs/006-search-context/spec.md](../006-search-context/spec.md) — #129
- [specs/007-okf-index-editing/spec.md](../007-okf-index-editing/spec.md) — #130
- [specs/008-link-sync-work-tracking/spec.md](../008-link-sync-work-tracking/spec.md) — #131
