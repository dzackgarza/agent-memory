# Implementation Plan: One ordered Markdown note-link relation for navigation and export

**Branch**: `004-note-link-relation` | **Date**: 2026-12-15 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/004-note-link-relation/spec.md` and issue [#127](https://github.com/dzackgarza/agent-memory/issues/127).

## Summary

Evaluate the pinned `liwe` 0.3.2 binding first and record the result in `research.md`. Implement the evaluation-selected note-link owner: use/expose upstream IWE adjacency and walk behavior where equivalent, or retain a thin read-only gap adapter only for a documented fixture-backed discrepancy. Migrate `inspect tree`, `inspect links` and `inspect export` to that owner, preserving directional, depth, error, ordering and export semantics with a parse-once/repeated-parent witness.

## Technical Context

**Language/Version**: Python 3.14 with pinned `liwe` 0.3.2 Rust binding

**Primary Dependencies**: markdown-it-py, existing `_iwe` Rust adapter, existing path/scope rules

**Storage**: Existing Markdown files; no persistent graph or index

**Testing**: pytest via `just test-file`; evaluation and relation tests use temporary vaults

**Target Platform**: Linux CLI

**Project Type**: Single project CLI and library

**Performance Goals**: Not stated by the request beyond parsing each in-scope source at most once for adjacency

**Constraints**: Preserve exact CLI output, scope, error timing, raw source semantics and IWE mutation boundary; no eager traversal reads; implementation conditional on recorded evaluation

**Scale/Scope**: Evaluation evidence `research.md`, conditional upstream Rust/Python binding paths or `note_links.py`, `operations.py` projections and focused tests

## Constitution Check

- M1 (thin wrapper/IWE ownership): T006 evaluates and uses pinned IWE adjacency/walk behavior where equivalent. A local read-only projection is permitted only for a recorded capability gap; baseline FR-002 and constitution M1 clarification record that boundary. No second backlink engine or mutation path is added.
- M2 (plain files authoritative): all relations derive from current file bytes; no persistent graph.
- M5 (read-only inspect): inspect and export remain read-only.

No unjustified constitution violation remains after the documented boundary clarification.

## Project Structure

```text
specs/004-note-link-relation/
├── spec.md
├── plan.md
├── research.md     # Pinned IWE evaluation matrix, source evidence, selected owner and exact gap
└── tasks.md
tests/
├── test_iwe_note_link_evaluation.py   # Evaluation fixtures through pinned binding
├── test_note_links.py                 # Selected-owner relation, parse-once and repeated-parent tests
└── test_cli_workflows.py              # Existing navigation/export CLI parity
src/agent_memory/
├── iwe.py, _iwe.pyi                  # Upstream exposure if IWE is equivalent
├── note_links.py                     # Only the fixture-backed gap adapter if IWE lacks behavior
└── operations.py                     # tree, links and export projections delegate; remove old discovery
rust/
├── lib.rs, ops.rs                    # Binding exposure only if IWE is equivalent
```

**Structure Decision**: T006 owns `research.md` and its evaluation tests. T007 chooses/extends the selected owner based on that recorded decision, adding upstream binding paths where IWE is equivalent or `note_links.py` only for the confirmed gap. T008 migrates command projections and removes superseded discovery in either branch.

## Decisions

- **Evaluation decides owner (T006)**: Record one fixture per required semantic behavior through the actual pinned `liwe` binding: fixed key-selected scope, ordered occurrences, duplicate occurrences, missing targets, depth zero, pre-read self exclusion and lazy depth-boundary reads. Record source revision, observed upstream behavior and exact mismatch in `research.md`. Do not implement `note_links.py` before this result is recorded.
- **Upstream branch**: If pinned IWE exposes equivalent inclusion/reference adjacency and bounded walk behavior, expose/use it through `src/agent_memory/iwe.py`, `src/agent_memory/_iwe.pyi`, `rust/lib.rs` and `rust/ops.rs`, and do not create a parallel local relation for that behavior.
- **Gap branch**: If a fixture shows a capability gap, create `src/agent_memory/note_links.py` only for the exact read-only gap recorded in `research.md` and update `plan.md`/`research.md` during implementation with the final gap. Never route this adapter into a mutation/rewrite path.
- **Occurrence model and self exclusion**: Represent occurrences as ordered records from raw source bytes with source key, raw destination, resolved target and fragment-stripped adjacency. Build incoming adjacency once from the key-selected config's project/global roots and lazily read a source only when it becomes a non-self source. Preserve the corrupt-starting-file depth behavior: depth one never reads self, depth two reads it as a source when reached from a valid parent. Tests must instrument parse counts and repeated parent lookups against the selected owner.
- **Scope**: Resolve config once from the requested key with existing `config_for_key` behavior and keep it fixed across the traversal. Incoming sources are that config's project plus global roots sorted by source key, excluding self; outgoing targets resolve relative to the source and may cross roots.
- **Traversal**: Tree preserves path multiplicity and bounded recursive expansion; links visits each key once; both-direction links is the sorted deduplicated union with parent-first record precedence. Keep lazy traversal rather than an eager NetworkX graph. Reuse or remove direction-specific wrappers only where no callers require them.
- **Export**: Project the ordered edge relation from the relation's scan/records; do not reread raw files per node. Preserve duplicate occurrences and existing skipped-record handling.
- **Boundary docs**: Reference the updated `specs/001-memory-cli/spec.md` and constitution clarification when recording the IWE-vs-local adapter decision; do not conflate raw wikilink backlinks or liwe rewrite/delete operations with this relation.

## Risks and Mitigations

- **Pre-committing to local owner**: T006 records the decision in `research.md` before T007; T007/T008 acceptance tests exercise the selected owner and consumers, not an unused module.
- **Scope drift**: Add explicit project/global directional fixtures invoked from a different bound checkout and assert fixed scope across depths.
- **Eager reads**: Keep a lazy-source boundary fixture with malformed unrelated notes and a corrupt starting file.
- **Parity loss in export**: Compare duplicate edges and skipped records before and after removing per-node reparsing.
