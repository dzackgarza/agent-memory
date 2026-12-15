# Feature Specification: One ordered Markdown note-link relation for navigation and export

**Feature Branch**: `004-note-link-relation`

**Created**: 2026-12-15

**Status**: Draft

**Input**: Issue [#127](https://github.com/dzackgarza/agent-memory/issues/127) and its specification findings AM-127-INVERSE-SCOPE-01, AM-127-INVERSE-SELF-02 and AM-127-IWE-DELEGATION-03. This specification preserves the shipped note-navigation behavior in [specs/001-memory-cli/spec.md](../001-memory-cli/spec.md).

## User Scenarios & Testing

### User Story 1 - One invocation-local note-link relation (Priority: P1)

An agent runs `inspect tree`, `inspect links` or `inspect export` on a vault. One owner computes ordered Markdown link occurrences, source-key resolution and forward/reverse adjacency for that invocation. Repeated parent lookups reuse the inverse relation instead of rescanning the vault per frontier node.

**Why this priority**: Duplicate parsing and per-target full-vault discovery are the architectural defect and can diverge across commands.

**Independent Test**: `just test-file tests/test_note_links.py` exercises the selected relation owner and its parse-once/repeated-parent witness, while the existing navigational cases in `tests/test_cli_workflows.py` pass with exact CLI output parity.

**Acceptance Scenarios**:

1. **Given** an in-scope multi-depth incoming traversal, **When** a frontier expands, **Then** each in-scope file is parsed at most once for adjacency and repeated parent lookups use the inverse relation; a real relation witness records the parse count and repeated-parent behavior.
2. **Given** outgoing-only inspection, **When** a target lies outside the initial enumeration, **Then** it is resolved lazily and unrelated files are not eagerly read.
3. **Given** duplicate links, self-links, reciprocal links, relative paths, reference-style links or fragments, **When** tree/links/export runs, **Then** raw-source occurrences, stripping of fragments for adjacency, ordering and multiplicity match the established contract.

### User Story 2 - Directional scope, depth and read boundaries are preserved (Priority: P1)

A user invokes navigation from a checkout bound to project A while requesting a key in project B or a global key, with depth limits and malformed files. The command keeps its established scope and error behavior.

**Why this priority**: An inverse index can widen scope, eagerly read the excluded self file or change depth-boundary errors.

**Independent Test**: Focused CLI cases in `tests/test_cli_workflows.py` and `tests/test_note_links.py` cover project/global scope, self-read error depth behavior and depth-zero validation.

**Acceptance Scenarios**:

1. **Given** a requested key in project B and invocation from a checkout bound to A, **When** incoming parents are found, **Then** the key-selected project configuration (B plus global) owns the incoming source scope; project A is excluded. For a global key, the invocation's bound project is retained if present, else global alone, and the selected config stays fixed at all depths.
2. **Given** a corrupt starting Markdown file with a valid parent linking to it, **When** depth-one parents are requested, **Then** the parent is returned because the starting file is excluded before its source bytes are read; when depth two reaches that file as a non-self source, the existing decode failure occurs.
3. **Given** depth zero, **When** navigation runs, **Then** the starting path is validated as today and no traversal occurs.

### User Story 3 - Export projects the scanned occurrence relation (Priority: P2)

An agent exports map, context or archive JSON. The export projects the same ordered edge relation onto its successfully scanned record set without dropping duplicate occurrences or reinterpreting raw document bytes as body-only Markdown.

**Why this priority**: Export currently rereads each node's raw file to recover edges even though the scan already read it.

**Independent Test**: Focused export-profile cases in `just test-file tests/test_cli_workflows.py` and skipped-record/duplicate occurrence fixtures in `tests/test_note_links.py`.

**Acceptance Scenarios**:

1. **Given** a vault export with skipped records, **When** export runs, **Then** edges use the scanned ordered occurrences for admitted records and do not silently add or drop duplicates.
2. **Given** malformed unrelated notes, **When** only a different path is requested, **Then** unrelated malformed notes are not eagerly parsed and existing diagnostics remain unchanged.

### User Story 4 - Pinned IWE evaluation selects the relation owner (Priority: P1)

A maintainer evaluates the pinned `liwe` 0.3.2 inclusion/reference adjacency and bounded walk capabilities through the actual Rust binding before choosing the implementation owner. The evaluation, decision and any measured gap are recorded in `specs/004-note-link-relation/research.md`; implementation tasks are conditional on that recorded result.

**Why this priority**: M1 and baseline FR-002 assign graph/read operations to IWE, and issue #127 previously prescribed a local graph without measuring the pinned library.

**Independent Test**: `just test-file tests/test_iwe_note_link_evaluation.py` exercises the pinned binding against the required scope, order, multiplicity, missing-target, depth-zero and lazy/error semantics and asserts the recorded decision; the selected implementation tests then exercise the chosen owner.

**Acceptance Scenarios**:

1. **Given** the pinned IWE binding exposes equivalent adjacency/walk behavior, **When** implementation proceeds, **Then** the binding is extended/used through `src/agent_memory/iwe.py`, `src/agent_memory/_iwe.pyi`, `rust/lib.rs` and `rust/ops.rs` as needed, and no duplicate local relation is created for that behavior.
2. **Given** the pinned binding lacks required raw-source, ordering, multiplicity or lazy-read behavior, **When** a local read-only adapter is retained, **Then** `specs/004-note-link-relation/research.md` and the plan record the failing fixture and exact discrepancy, only the documented gap is implemented (for example in `src/agent_memory/note_links.py`), and no mutation path or second backlink engine is introduced.

### Edge Cases

- Tree preserves path multiplicity and bounded recursive expansion; links visits each key once.
- Both-direction links is the sorted deduplicated union of parents and children with parent-first record precedence, not an undirected walk or per-direction minimum.
- Card keys and missing paths are not valid traversal records; missing targets at and beyond depth boundaries follow existing validation timing.
- Comments, unsupported Markdown forms and non-vault targets are filtered using existing markdown-it-py and vault-relative path rules; raw file text is the source of truth.

## Requirements

### Functional Requirements

- **FR-001**: One selected note-link owner MUST compute ordered Markdown link occurrences from raw source, resolve source-relative targets to vault-relative keys and expose forward and reverse adjacency for one invocation.
- **FR-002**: The occurrence stream MUST preserve source order, duplicate occurrences and missing targets separately from the unique-neighbor relation used for reachability.
- **FR-003**: Incoming adjacency MUST be derived once from the scoped source occurrence stream for that invocation, not by scanning the vault for each frontier node. Each in-scope source is parsed at most once for adjacency, and repeated parent lookups use the inverse relation.
- **FR-004**: Outgoing-only inspection MUST remain lazy and may resolve targets outside the initial enumeration without eager validation of unrelated files.
- **FR-005**: The scope owner MUST be the project configuration selected from the requested key, fixed for the entire traversal. Incoming sources are that project and global roots ordered by source key, excluding self; outgoing edges resolve relative to the source and may cross roots within the vault. The starting path's source bytes MUST NOT be read for self-exclusion until it is needed as a non-self source.
- **FR-006**: `inspect tree`, `inspect links` and `inspect export` MUST consume the selected relation owner and preserve CLI arguments, JSON shape and order, scope, depth, target errors, reciprocal/self links, duplicate occurrences, project/global relative links and map/context/archive export profiles.
- **FR-007**: Export MUST project the selected ordered edge relation onto its scanned record set without rereading raw files or dropping duplicates; malformed-record diagnostics and skipped records remain as today.
- **FR-008**: Raw wikilink backlinks and mutation/rewrite behavior (`delete`, `move`, rewrite paths and liwe binding) are separate relationships and MUST remain unchanged.
- **FR-009**: Before fixing the implementation owner, evaluate the pinned `liwe` 0.3.2 inclusion/reference adjacency and walk APIs through the existing Rust boundary against the required semantics. Record the evaluation matrix, source evidence, selected owner and exact remaining discrepancy in `specs/004-note-link-relation/research.md`. Use upstream behavior where equivalent; implementation tasks MUST be conditional on that recorded decision and MUST NOT pre-commit to a local projection. Do not add a new generic graph framework or an eager graph conversion that reads unrelated files.
- **FR-010**: Superseded inverse discovery, direction-specific wrappers without callers and duplicate read/parse steps MUST be removed. Standalone helper functions required by tests or callers delegate to the selected relation owner.

### Key Entities

- **Link occurrence**: One ordered raw-source Markdown link occurrence with source key, raw destination, resolved vault-relative target or unresolved marker.
- **Note-link relation**: Invocation-local relation over the scoped source occurrence stream with forward/reverse adjacency and lazy extension for outgoing targets.
- **Traversal result**: Bounded tree, links or export projection derived from the relation.

## Success Criteria

- **SC-001**: One selected owner supplies note-link adjacency to tree, links and export; one multi-depth incoming traversal parses each in-scope file at most once for adjacency and repeated parent lookups use the inverse relation, proven by a witness test.
- **SC-002**: Exact before/after CLI outputs match for duplicate edges, cycles, unequal parent/child depths, missing targets at and beyond depth boundaries, out-of-scope incoming vs outgoing links, malformed unrelated notes and export skipped records.
- **SC-003**: Scope and self-read error witnesses pass: key-selected project scope stays fixed, and the corrupt starting-file case returns a depth-one parent and fails at depth two.
- **SC-004**: The pinned IWE evaluation is recorded in `research.md`, the implementation is conditional on that decision, and any retained local read-only adapter has a documented, fixture-backed capability gap with no second mutation/backlink engine.

## Assumptions

- markdown-it-py and existing vault-relative path rules remain the Markdown syntax and path-resolution basis for any retained read-only gap adapter.
- NetworkX is not added for this feature unless a lazy projection removes owned traversal without changing behavior; a narrow lazy traversal is preferred to eager graph construction.
- The governing baseline specification and constitution clarification permit a documented read-only CLI gap adapter where pinned IWE lacks equivalent raw-source/lazy semantics.
