# Implementation Plan: One invocation-local search context and typed backend boundary

**Branch**: `006-search-context` | **Date**: 2026-12-15 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/006-search-context/spec.md` and issue [#129](https://github.com/dzackgarza/agent-memory/issues/129).

## Summary

Introduce one invocation-local search context with memoized path classification, migrate search producers to typed hit records and a single output projection, decode Probe once at a typed boundary, and preserve all engine-specific ordering, scope, archive and payload contracts.

## Technical Context

**Language/Version**: Python 3.14

**Primary Dependencies**: Pydantic 2.12.0, existing ripgrep/zk/Probe subprocess integrations

**Storage**: Existing Markdown files and derived external indexes; no persistent search cache

**Testing**: pytest via `just test-file`

**Target Platform**: Linux CLI

**Project Type**: Single project CLI and library

**Performance Goals**: Not stated by the request beyond single context resolution and at-most-once classification per distinct path

**Constraints**: Preserve exact JSON, ordering, errors and engine semantics; no canonical metadata validation on external hits

**Scale/Scope**: `src/agent_memory/operations.py`, new `src/agent_memory/search_context.py`, search tests

## Constitution Check

- M1: keeps ripgrep, zk and Probe as search engines; adds no engine, database or plugin framework.
- M2: external indexes remain derived; files are read per invocation.
- M5: search remains read-only and the memoized cache lives only inside one invocation.
- E1: existing search and CLI tests remain acceptance.

No constitution violation requires justification.

## Project Structure

```text
specs/006-search-context/
├── spec.md
├── plan.md
└── tasks.md
src/agent_memory/
├── search_context.py   # New invocation-local context, classification cache, typed hits, Probe decoder
└── operations.py       # Public search operations, producer integration, CLI projections
tests/
├── test_search_context.py   # New focused wire/boundary tests
└── test_cli_workflows.py    # Existing search/archive/CLI parity tests
```

**Structure Decision**: Put the search context, typed hit representation, archive classification use and Probe response decoder in `search_context.py`; keep public commands, tree/note classification policy and LLM/external process invocation in `operations.py`.

## Decisions

- **Raw read vs admission**: Split the existing `card_listing_fields_for_path` policy into raw document acquisition/parse and `NoteRecord` admission. Cache raw parsed document per path even when admission fails; classification uses the permissive reader's metadata (including archived) and keeps invalid archived-field errors. Listing and search reuse the same classification policy; search context caches only within a read-only command.
- **Typed hits**: Use a small internal record with canonical key, classification path, per-mode payload and ordered source; do not define parallel public schemas. Preserve existing `NoteRecord` for note searches. Deduplicate/sort/select on typed fields, then pass through one projection preserving optional/extra fields.
- **Ranked file/path collision**: Decode consumed `file` as required string and optional `path` as present string-or-error. Emit result key from `file`, classify/evaluate visibility from `path` when present else `file`, and retain both fields in output according to existing spread/omission. Keep arbitrary extra fields intact.
- **Probe decoder**: Define typed Pydantic models or equivalent small boundary for consumed fields only (`results`, `skipped_files`, `score`, excerpt/file fields as consumed), with extra fields allowed and preserved. Decode once per subprocess output. Validate at the stage that uses a field and translate malformed consumed fields to existing error text/types. Preserve missing versus explicit null skipped_files, phantom dropping and version agreement.
- **Ordering**: Keep each public producer's actual selection order explicit: combined key/exact/fuzzy dedup by key then limit then archive filtering then per-source projection; standalone fuzzy visibility before limit without combined dedup; exact project plan root; ranked per-root token budget, stable score sort, result cap before phantom filtering, sorted skipped excerpts independent cap and post-visibility count.
- **Consumer wiring**: Aggregate and standalone functions share internal producers and context; remove `search_record_path`, repeated dict assertions and duplicate scope resolution paths. Any compatibility helper delegates directly.
- **Governance**: Search stays a read-only projection over existing raw-document semantics; do not couple to #126 canonical normalization.

## Risks and Mitigations

- **Archive classification regression**: Add bad-tags archived note fixture through aggregate and standalone exact search with active/archived visibility, including scan finding and archived identity.
- **Ranked identity ambiguity**: Add wire-boundary fixture with `file` A active and optional `path` B archived, plus nonstring `path` error, independent of live Probe output.
- **Opaque field/type preservation**: Add decoder test with arbitrary extra fields, numeric types and omissions; compare output before/after on real engines and controlled fixtures.
