# Implementation Plan: One schema-derived card relationship model

**Branch**: `002-card-relationship-model` | **Date**: 2026-12-15 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/002-card-relationship-model/spec.md` and issue [#125](https://github.com/dzackgarza/agent-memory/issues/125).

## Summary

Replace repeated card relationship extraction and adjacency construction with one ephemeral, schema-derived relationship model over `CardRecord` scans. Validation, local closure and DAG rendering consume the model while preserving card files, schema overrides, diagnostics, ordering, archive visibility and Mermaid output. The plan preserves every admitted `ordered_children` family, including multiple families per parent type.

## Technical Context

**Language/Version**: Python 3.14 and existing PyO3/Rust workspace

**Primary Dependencies**: Pydantic 2.12.0, existing Cyclopts CLI, optional direct NetworkX dependency only if the occurrence projection uses `MultiDiGraph`

**Storage**: Existing Markdown card files and YAML schema; no new persisted state

**Testing**: pytest through `just test-file` focused recipe

**Target Platform**: Linux CLI

**Project Type**: Single project CLI and library

**Performance Goals**: Not stated by the request

**Constraints**: Preserve public CLI output, deterministic diagnostic order, existing tests, schema override behavior and no new generic graph framework

**Scale/Scope**: Card validation, local closure and DAG rendering consumers in `src/agent_memory/cards/` and `src/agent_memory/operations.py`

## Constitution Check

- M1 (thin wrapper): relationship semantics are schema-derived and consume existing parsed card data; no new storage or parser owner is introduced.
- M2 (plain files authoritative): the model is an ephemeral in-memory projection over scanned files.
- M5 (reading/maintenance separation): validation and rendering remain read-only; no commit or profile change.
- E1 (tier 1): existing card validation, parity, DAG and CLI tests remain the acceptance baseline.

No constitution violation requires justification.

## Project Structure

### Documentation

```text
specs/002-card-relationship-model/
├── spec.md
├── plan.md
└── tasks.md
```

### Source Code

```text
src/agent_memory/cards/
├── relationship.py      # New relationship occurrence/model owner
├── config.py            # Existing schema definitions; unchanged unless config contract needs exposure
├── validation.py        # Migrated validation consumers and diagnostics
├── dag.py               # Mermaid rendering from the common model
└── ...
src/agent_memory/operations.py  # local_card_closure and DAG coordination use the model
tests/
├── test_card_validation.py
├── test_card_validation_parity.py
├── test_card_dag.py
└── test_cli_workflows.py
```

**Structure Decision**: Add one cohesive `cards/relationship.py` owner and migrate `cards/validation.py`, `cards/dag.py` and the two consumers in `operations.py`. Keep diagnostic formatting and domain predicates in their existing owners.

## Decisions

- **Model and occurrence identity**: Build occurrences from each record's schema-declared reference and ordering fields in original ordinal order. Include field identity, ordinal, source id, raw target and resolved target when loaded; retain unresolved targets as terminal nodes. Keep admitted record membership separate.
- **Schema-derived families**: Derive ordered families as `(parent_type, child_type, field_name)` from every valid `CardTypeSpec.ordered_children` entry. Replace the lossy `ordered_child_fields` dict comprehension. Validation without a schema override must match existing defaults; a valid two-family override must retain both.
- **Graph projection**: Use NetworkX `MultiDiGraph` only when it yields direct projection and closure delegation without changing occurrence order or diagnostics; declare it in `pyproject.toml` if adopted. Otherwise keep a small typed occurrence-index model. Do not introduce another graph library or persist the graph.
- **Ordered traversal**: Preserve ordered occurrence iteration where multiplicity or neighbor grouping changes output. Retain the existing small DFS back-edge diagnostic walk over ordered canonical edges when NetworkX events cannot preserve output; otherwise delegate traversal where equivalent.
- **Projection**: Project visibility by filtering selected records/targets and connecting consecutive visible entries for sequence families, matching current DAG behavior. Preserve deterministic sorted/deduplicated ancestor chains.
- **Standalone API**: Existing functions such as `validate_cards`, `render_dag`, query/closure helpers remain callable and delegate to the model; remove obsolete extraction helpers after callers migrate.

## Risks and Mitigations

- **Ordering regressions**: Capture exact output fixtures for mixed references, missing targets, multiple parents, duplicate occurrences, cycles and archive-filtered sequences before replacing consumers.
- **Multi-family schema omission**: Add an independent schema override fixture with parent `P`, child types `A` and `B`, and distinct `wikilink_list` order fields; assert diagnostics and separate sequence edges.
- **Constitution/ownership boundary**: Keep validation and rendering separate from note-link and IWE mutation work; do not change `#103` or note metadata.
