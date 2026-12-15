# Feature Specification: One invocation-local search context and typed backend boundary

**Feature Branch**: `006-search-context`

**Created**: 2026-12-15

**Status**: Draft

**Input**: Issue [#129](https://github.com/dzackgarza/agent-memory/issues/129) and its specification findings AM-129-RANKED-IDENTITY-01 and AM-129-SCAN-ARCHIVE-01. This specification preserves the shipped search behavior in [specs/001-memory-cli/spec.md](../001-memory-cli/spec.md).

## User Scenarios & Testing

### User Story 1 - One context and one classification per path (Priority: P1)

An agent runs a combined search that queries key, exact, fuzzy and ranked sources. The command resolves scope, configuration, limits and roots once; each distinct path is classified at most once using an already parsed raw document when available.

**Why this priority**: Aggregate and standalone paths currently resolve context repeatedly, reread notes for classification and reconstruct identity from output JSON.

**Independent Test**: Focused cases `test_search_defaults_to_both_scopes`, `test_search_keys_uses_scoped_title_key_matches`, `test_search_content_ranked_uses_scope_roots`, `test_search_returns_good_records_and_malformed_note_findings` and new context tests in `tests/test_search_context.py`.

**Acceptance Scenarios**:

1. **Given** an aggregate search including ranked results, **When** it runs, **Then** scope/configuration resolution happens once and one context is shared by key, metadata, exact, fuzzy and ranked producers.
2. **Given** a path already read as a `NoteRecord`, **When** classification is needed, **Then** the context reuses its parsed document and does not reread the file.
3. **Given** a syntactically valid note whose tags scalar prevents `NoteRecord` admission, **When** exact content matches it, **Then** the scan finding is reported, keys omit it, active exact results omit it, and archived visibility includes it using the permissive archived classification.
4. **Given** an invalid `archived` field, **When** classification runs, **Then** the existing error is raised rather than treating the path as unclassifiable.

### User Story 2 - Identity and mode payload are typed before final JSON (Priority: P1)

A search producer normalizes hit identity once and retains each mode's native public payload differences. Sorting, deduplication and archive selection use typed attributes; final JSON projection preserves optional/extra fields and omission rules.

**Why this priority**: JSON dict reconstruction loses the distinction between emitted result key and legacy classification path and forces repeated assertions.

**Independent Test**: Focused wire-boundary test with a ranked excerpt carrying both `file` and `path`, differing archive states and a present nonstring path, plus existing ranking/export tests.

**Acceptance Scenarios**:

1. **Given** a retained ranked excerpt with positive score, string `file` naming active note A and optional `path` naming archived note B, **When** ranking projects results, **Then** the emitted key derives from `file` (A), classification uses the present `path` (B), active selection omits the result and archived matches identify B.
2. **Given** a retained excerpt with a present nonstring `path`, **When** the wire decoder processes it, **Then** the existing nonstring path error is preserved.
3. **Given** fuzzy or ranked results, **When** JSON is emitted, **Then** fuzzy does not gain an extra source field and ranked does not gain a path field.

### User Story 3 - One typed Probe response decoder (Priority: P1)

A user gets ranked search results and skipped-file diagnostics from Probe. The response is decoded once per subprocess output with strict validation only for consumed fields and preserved opaque extras.

**Why this priority**: Repeated `json_child`/`json_int`/`json_string`/`probe_score` validation and dict merging hand loose mappings between stages.

**Independent Test**: Focused cases `test_merge_probe_payloads_treats_absent_skipped_files_as_no_skips`, `test_merge_probe_payloads_rejects_null_skipped_files`, `test_ranked_results_payload_is_stable_when_probe_adds_a_phantom`, and new decoder tests in `tests/test_search_context.py`.

**Acceptance Scenarios**:

1. **Given** a Probe response with arbitrary extra result fields and numeric types, **When** decoded and projected, **Then** those fields and types survive and only consumed fields are validated.
2. **Given** missing `skipped_files`, explicit null `skipped_files` and zero-score empty-code phantom records, **When** processing runs, **Then** existing absence/null errors, phantom drop behavior and skipped-file output are unchanged.
3. **Given** multiple root responses, **When** merged, **Then** stable score ordering, summed token limits, result cap before phantom filtering, sorted skipped excerpts with independent cap and post-visibility counts are preserved.

### User Story 4 - Engine-specific selection, limits and roots remain distinct (Priority: P2)

An agent searches specific engines and scopes. Existing engine differences remain observable and unchanged.

**Why this priority**: A shared filter can accidentally flatten intentionally distinct selection rules.

**Independent Test**: Existing search scope/mode, archive and default ranked cases in `tests/test_cli_workflows.py` plus focused parity tests in `tests/test_search_context.py`.

**Acceptance Scenarios**:

1. **Given** combined search, **When** results are selected, **Then** key/exact/fuzzy lists are deduplicated first by key, limited before archive filtering and projected separately; standalone fuzzy filters visibility before limiting and does not apply combined fuzzy deduplication.
2. **Given** exact content search, **When** roots are selected, **Then** project plans remain an additional exact root while zk and Probe keep their existing roots and per-root token budgeting.
3. **Given** mixed Probe backend versions, **When** results merge, **Then** version agreement behavior is unchanged.

### Edge Cases

- Classification cache lifetime is one read-only invocation and never crosses invocations or writes.
- Scan findings from failed key/type admission do not imply failed raw document acquisition or failed archive classification.
- Preserve malformed-note findings, paths with colons, duplicate paths across sources, archive lists and summary/finding omission rules.
- Do not apply canonical note metadata validation to external search hits.

## Requirements

### Functional Requirements

- **FR-001**: Resolve scope, configuration, result/token limits and selected roots once at the public search operation boundary into one invocation-local context used by key, metadata, exact, fuzzy, ranked and aggregate search.
- **FR-002**: Extract card listing classification from reading the document and share it with listing and search. The context MUST cache per-path classification including unsuccessful classification for one invocation, reuse a `NoteRecord` parsed document when present and lazily read other paths.
- **FR-003**: Raw-document acquisition and `NoteRecord` admission MUST remain separate in the context. A scan finding from failed admission MUST retain any parsed raw document for permissive archive classification, while failed raw parse and invalid `archived` field keep their distinct behavior. No canonical metadata validation is added to search hits.
- **FR-004**: Producers MUST normalize canonical key/path once into a small typed internal hit with the mode-specific payload. Sorting, deduplication and classification MUST use typed attributes rather than reading final JSON dicts. One output projection MUST preserve optional/extra fields and omission rules, without adding fields to fuzzy or ranked payloads.
- **FR-005**: Preserve ranked legacy identity semantics: emitted result key derives from the required string `file`; archive classification prefers a present `path` over `file`; a present nonstring `path` raises the existing error; optional `path` remains an extra emitted field when present.
- **FR-006**: Decode each Probe subprocess response once at its boundary using Pydantic 2.12.0 validation or a smaller typed boundary. Validate strictly only consumed fields at the stage that consumes them, preserve opaque result fields/numeric types/omissions, distinguish missing from explicit null `skipped_files`, require excerpt `file` only where projection uses it and preserve phantom dropping/error translation.
- **FR-007**: Preserve combined key/exact/fuzzy deduplication and limit order before archive filtering, standalone fuzzy visibility-before-limit without combined deduplication, exact project-plan root, per-root ranked token budgeting, version agreement, stable tie ordering, result cap before phantom filtering, sorted skipped excerpts with independent cap and post-visibility counts.
- **FR-008**: Aggregate search MUST call the same internal producers as individual commands instead of public operations that repeat context resolution. Superseded identity extraction, duplicate context/selection glue and repeated Probe validation helpers MUST be removed; compatibility helpers delegate to the typed implementation.

### Key Entities

- **Search context**: Invocation-local resolved scope, configuration, limits, roots and memoized path classification.
- **Search hit**: Typed internal record with canonical key/path, source/mode payload and classification/archive state.
- **Probe response boundary**: Typed decoder for consumed ranked results and skipped-file entries that preserves opaque fields.

## Success Criteria

- **SC-001**: Aggregate search including ranked resolves scope/configuration once and classifies each distinct path at most once while reusing loaded parsed documents.
- **SC-002**: Public CLI output remains unchanged across all modes, including key/path versus key/file, source fields, skipped-file null placeholders, opaque Probe fields, archive lists, summaries, findings and ordering.
- **SC-003**: The bad-tags archived-note specimen and the ranked `file`/`path` collision specimen pass through real search paths and preserve existing behavior.
- **SC-004**: One Probe response decoder replaces repeated handwritten validators and merge paths; no persistent index, plugin system or search engine replacement is added.

## Assumptions

- Search remains read-only and external engines remain ripgrep, zk and Probe with their existing distinct semantics.
- The raw-document reader keeps its permissive contract; #126 owns canonical note normalization and is not a prerequisite.
