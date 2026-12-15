# Feature Specification: Parser-owned OKF index editing and normalization boundary

**Feature Branch**: `007-okf-index-editing`

**Created**: 2026-12-15

**Status**: Draft

**Input**: Issue [#130](https://github.com/dzackgarza/agent-memory/issues/130) and its specification finding AM-130-FAILED-BATCH-PREFIX-01. This specification preserves the shipped OKF index and note behavior in [specs/001-memory-cli/spec.md](../001-memory-cli/spec.md), including SC-002.

## User Scenarios & Testing

### User Story 1 - One owner for managed OKF index entries (Priority: P1)

A contributor adds, updates, moves, deletes, splits, promotes or normalizes notes. One index-document owner recognizes managed entries, resolves target aliases, applies insertions/replacements/removals and writes the document using source positions derived from the current file bytes.

**Why this priority**: The index grammar, raw line edits and callers are currently spread across operations, and the parser hand-matches tokens that markdown-it-py already exposes structurally.

**Independent Test**: `just test-file tests/test_operations_links.py` passes unchanged, and focused CLI init/add/update/delete/split/promotion/normalize cases in `tests/test_cli_workflows.py` pass.

**Acceptance Scenarios**:

1. **Given** a document with frontmatter, author prose, unrelated headings, nested/ordered lists, blockquotes, multiline items, emphasis/code, secondary links, duplicate targets, extensionless aliases, CRLF or an unterminated final line, **When** the index owner edits or looks up entries, **Then** managed-entry recognition and untouched bytes match existing behavior.
2. **Given** a one-line canonical managed entry, **When** its target is replaced, **Then** the updated line preserves the original physical line ending and all nonmanaged bytes.
3. **Given** append versus replacement/upsert, **When** no entry exists, **Then** each retains its existing distinction and ordering; missing-file, duplicate-target and alternate-target errors remain identical.
4. **Given** all existing index writers (init/add, transitions, delete, split/promotion, normalize), **When** they edit an index, **Then** they use the single owner and `remove_index_link_by_target` is not used on internal write paths.

### User Story 2 - Normalization edits each index as one ordered document operation (Priority: P1)

A user normalizes selected sibling notes that share an index. The post-liwe index is read, parsed and written once per index for ordinary structural-preserving updates, with refreshed descriptions, note order, selection scope and commit contents unchanged.

**Why this priority**: Current normalization reopens, reparses and rewrites the same index once per note even though it has all desired changes.

**Independent Test**: Focused sibling normalization case `test_normalize_refreshes_index_descriptions_in_selected_scope` plus a read/parse/write count or boundary witness in `tests/test_operations_links.py`.

**Acceptance Scenarios**:

1. **Given** a canonical index with multiple selected sibling notes, **When** normalize runs after liwe normalization, **Then** the index document is read/parsed and written once for the grouped updates.
2. **Given** a grouped update whose prior change structurally alters Markdown interpretation, **When** subsequent dependent targets are matched, **Then** the document is reinterpreted as needed so target resolution and duplicate checks remain equivalent to sequential updates.
3. **Given** multiple replacements and missing entries in one index, including sequential alias behavior, **When** grouped normalization runs, **Then** results and diagnostics match the sequential operation without eager validation of unrelated entries.

### User Story 3 - Initialization/update/delete composites remain unchanged (Priority: P2)

A user invokes init/add/update/type move/delete/malformed delete/split/promotion/normalize through the CLI. Scoped commits, path preflights and successful side effects remain as today.

**Why this priority**: The index owner refactor must preserve production command contracts, not only helper behavior.

**Independent Test**: Existing production-path cases in `tests/test_cli_workflows.py`, including `test_normalize_refreshes_index_descriptions_in_selected_scope`, `test_type_update_rejects_missing_index_before_vault_mutation`, `test_normalize_rejects_missing_index_before_vault_mutation`, `test_atomic_add_rollback_on_commit_failure` and `test_add_commits_only_operation_pathspecs`.

**Acceptance Scenarios**:

1. **Given** a CLI command that changes index entries, **When** it succeeds, **Then** user-facing grammar, diagnostics, files and scoped commit paths are unchanged.
2. **Given** a malformed index or missing index preflight failure, **When** the command runs, **Then** it fails at the same boundary without changing the vault.

### User Story 4 - Normalization failure leaves no partial write (Priority: P1)

A user normalizes a vault and a failure occurs after some notes, liwe output or index changes were written, including a post-liwe duplicate-alias failure or a scoped commit failure. The command restores pre-invocation bytes for every path it touched, leaves unrelated pre-existing edits untouched and creates no unintended commit.

**Why this priority**: Baseline SC-002 forbids partial writes after failure, while current normalization writes sequentially with no enclosing rollback.

**Independent Test**: Focused normalize failure fixtures with a post-liwe duplicate alias and with a forced scoped commit failure assert pre-invocation file bytes, preserved unrelated edits, index absent/present state and no unintended commit.

**Acceptance Scenarios**:

1. **Given** a post-liwe index with a stale entry for one selected note and duplicate alias-equivalent entries for a later note, **When** normalize fails on the later duplicate, **Then** reconciled notes, liwe changes and index changes from this invocation are restored to their pre-invocation bytes and the existing duplicate diagnostic is raised.
2. **Given** a failure during the scoped normalization commit, **When** normalize raises, **Then** the touched paths return to pre-invocation bytes, unrelated staged/unstaged work remains and no commit is created.
3. **Given** pre-existing unrelated edits in the working tree, **When** normalization fails, **Then** those edits are not discarded.

### Edge Cases

- Preserve frontmatter offset when mapping parser source positions to physical lines.
- Preserve preorder heading state and bullet-list depth semantics exactly; keep the parser's CommonMark syntax ownership without broadening the OKF grammar, using a regex parser or rendering the whole document.
- Preserve no-final-newline and CRLF append/replace behavior for noncanonical documents.
- Do not add a persistent index cache, regenerate indexes from directory contents or drop author prose.
- No change to liwe's rendering or the Git scoped-commit contract.

## Requirements

### Functional Requirements

- **FR-001**: The OKF index document MUST be the single owner of managed entry recognition, target matching, source positions, insertion/replacement/removal and rendering of managed entries.
- **FR-002**: Managed-entry recognition MUST structurally inspect markdown-it-py `SyntaxTreeNode` containers/children and source maps with the existing dependency. The hand-rolled paired token scan in `_parse_index_entries` MUST be removed while preserving preorder heading state, bullet-list depth and managed-entry rules exactly.
- **FR-003**: Edits MUST use original physical lines, including frontmatter offset and source maps, preserve line endings and nonmanaged bytes, and expose one small index-document edit interface for append, replace/upsert, remove and lookup with existing missing-file, duplicate-target, extensionless alias, alternate-target and append/upsert distinctions.
- **FR-004**: Existing public helper functions MAY delegate to the index owner; internal call paths MUST use the owner and remove `remove_index_link_by_target` from internal callers. Managed entries and physical locations derive from current contents, never a persistent cache or external representation.
- **FR-005**: All named production consumers (initialization/add, note transition, delete, split/promotion and normalization) MUST migrate to the owner. Keep distinct note, metadata, link and commit operations unchanged.
- **FR-006**: Normalization MUST group ordered note updates by parent index and apply them through the index owner after liwe normalization. For ordinary structural-preserving updates, each index MUST be read/parsed and written at most once per invocation. Structural changes that alter Markdown interpretation MUST be reinterpreted before dependent matching; target resolution, duplicate checks, ordering and inserted-entry behavior remain equivalent to sequential updates.
- **FR-007**: Normalization MUST preserve refresh descriptions, selection scope and commit contents. It MUST NOT eagerly validate unrelated entries or alter unrelated author prose.
- **FR-008**: The complete normalization operation MUST satisfy baseline SC-002: on any failure after writes began, including post-liwe index failure or scoped commit failure, every path changed by this invocation returns to its pre-invocation bytes or absence, unrelated pre-existing edits are preserved, and no unintended commit is created. This rollback is part of normalization, not a new generic editor or transaction framework.

### Key Entities

- **OKF index document**: Author-editable Markdown file with managed entries in Concepts/Subdirectories sections and arbitrary nonmanaged content.
- **Managed entry**: One recognized bullet-list entry linking to a target with a description.
- **Grouped index edit**: Ordered updates for one parent index applied in one document operation.
- **Pre-invocation snapshot**: Captured bytes/existence for paths touched by normalization, used to restore on failure.

## Success Criteria

- **SC-001**: One owner defines managed entry recognition and editing; all index writers use it; no hand-rolled Markdown token nesting remains.
- **SC-002**: Canonical sibling normalization reads/parses and writes the post-liwe index once for structural-preserving updates with identical descriptions, ordering, scope and commit contents.
- **SC-003**: All existing `test_operations_links.py` tests pass unweakened, and old/new behavior matches for every listed edge case with nonmanaged bytes preserved.
- **SC-004**: Post-liwe duplicate-alias failure and forced scoped-commit failure restore pre-invocation bytes and absence, preserve unrelated edits and create no unintended commit.

## Assumptions

- markdown-it-py is already installed; no new dependency or generic document abstraction is required.
- Baseline SC-002 is the intended normative contract for the complete normalization boundary; the current failed-prefix behavior is a defect to eliminate, not a behavior to preserve.
