# Feature Specification: One schema-derived card relationship model

**Feature Branch**: `002-card-relationship-model`

**Created**: 2026-12-15

**Status**: Draft

**Input**: Issue [#125](https://github.com/dzackgarza/agent-memory/issues/125) and its specification analysis finding AM-125-ORDER-FAMILIES-01. This specification preserves the shipped card behavior defined by [specs/001-memory-cli/spec.md](../001-memory-cli/spec.md).

## User Scenarios & Testing

### User Story 1 - One source of card relationship meaning (Priority: P1)

A contributor changes validation, local closure or DAG rendering. Every consumer reads the same relationship definitions and reports the same relationship results, including unresolved targets, cycles, ordering and containment.

**Why this priority**: Independent extraction in validation, closure and rendering can disagree and already drops a declared schema ordering family.

**Independent Test**: `just test-file tests/test_card_validation.py` and `just test-file tests/test_card_dag.py` pass with unchanged existing assertions and exact CLI output parity fixtures.

**Acceptance Scenarios**:

1. **Given** a scanned set of `CardRecord` values and a schema, **When** validation, local closure or DAG rendering runs, **Then** reference, containment, dependency and declared sibling-order relations come from one ephemeral schema-derived model.
2. **Given** an unresolved reference target, **When** validation and closure run, **Then** the target remains a terminal relationship node that blocks unreadable-card findings, while loaded-record membership stays separate.
3. **Given** duplicate link occurrences or identical parent/dependency edges, **When** diagnostics and Mermaid output are produced, **Then** declared order and diagnostic multiplicity match the existing behavior.

### User Story 2 - Every declared ordered-child family is authoritative (Priority: P1)

A schema author declares a parent card type `P`, child types `A` and `B`, and separate ordering fields `a_order` and `b_order`. Both families are admitted by schema validation and both affect sibling validation and DAG sequence rendering.

**Why this priority**: The current `ordered_child_fields` projection keys only by parent type and silently discards every earlier child family.

**Independent Test**: A new parity case in `tests/test_card_validation_parity.py` with two valid ordered child families confirms that each incomplete family is diagnosed and both families render separate sequence edges in `tests/test_card_dag.py`.

**Acceptance Scenarios**:

1. **Given** a valid schema with two ordered child families for one parent type, **When** one family has an omitted child order, **Then** validation diagnoses that family by parent, child type and ordering field.
2. **Given** the same multi-family schema, **When** the DAG renders, **Then** both families render declared-sequence edges and neither becomes a dependency edge.
3. **Given** the built-in singleton families, **When** commands run, **Then** existing output, ordering and archive filtering are unchanged.

### User Story 3 - Explicit ordered semantics survive projections (Priority: P2)

Card consumers see the same deterministic diagnostic order, Mermaid sections, archive filtering and containment/dependency behavior before and after the refactor.

**Why this priority**: This is a behavior-preserving refactor; improving internal ownership must not change card files, schema overrides or CLI contracts.

**Independent Test**: Focused existing tests: `just test-file tests/test_card_validation.py`, `just test-file tests/test_card_validation_parity.py`, `just test-file tests/test_card_dag.py`, and `just test-file tests/test_cli_workflows.py`.

**Acceptance Scenarios**:

1. **Given** mixed references, missing targets, multiple parents, duplicate occurrences, cycles and diamonds, **When** validation and DAG commands run, **Then** JSON keys, diagnostic order and meaning remain equivalent except for the corrected multi-family omission.
2. **Given** archive visibility filtering, **When** sequence edges project onto visible records, **Then** invisible targets are filtered first and consecutive visible entries are connected.

### Edge Cases

- Unreadable referenced cards and cross-project references remain findings with unchanged classification.
- Containment cycles, dependency cycles and diamond ancestry retain existing witnesses; simple-cycle enumeration must not replace DFS back-edge witnesses when output differs.
- Ordered/deduplicated ancestor tags remain in their original chain order; unordered ancestor sets must not replace them.
- Duplicate edges must retain occurrence multiplicity where diagnostics depend on it.
- Projected sequence families with an invisible middle target connect consecutive visible children as today.

## Requirements

### Functional Requirements

- **FR-001**: One invocation-local, schema-derived relationship model MUST be built from scanned `CardRecord` values at the card consumer boundary. It MUST represent directed reference occurrences with field identity and original ordinal, including unresolved targets, and MUST keep loaded-record membership separate from unresolved nodes.
- **FR-002**: The authoritative relationship definitions MUST come from the active schema configuration, not from hard-coded built-in card types or consumer-local field lists. Every schema-declared `ordered_children` family MUST be retained and keyed by parent type, child type and ordering field; no family may overwrite another.
- **FR-003**: The model MUST derive resolved containment, dependency and declared sibling-order projections from the same occurrence set. Declared sequence edges MUST remain distinct from dependency edges.
- **FR-004**: Reference, containment, dependency-cycle, status-hierarchy, sibling-order, filesystem-placement and ancestor-tag validation MUST consume the common model and retain their domain predicates and diagnostics.
- **FR-005**: Local card closure and active/archived/all Mermaid rendering MUST consume the common model. Projection MUST preserve current visible-record filtering and sequence behavior; Mermaid formatting and path/layout rules remain in the renderer.
- **FR-006**: Existing standalone card validation/DAG functions MUST retain their public interfaces by delegating to the common model. Superseded relation extraction and adjacency construction MUST be removed; no new persisted graph, database or general graph framework may be introduced.
- **FR-007**: Ordered occurrence iteration MUST be preserved where grouping by neighbor would change metadata order, duplicate-edge diagnostics or ancestor chains. A maintained graph library may be used for direct graph projections where it preserves these contracts.

### Key Entities

- **CardRecord**: An admitted card record with type, id, path, metadata and body.
- **Relationship occurrence**: One directed schema-declared reference or ordering occurrence with source id, field identity, original ordinal and resolved target when present.
- **Relationship model**: An in-memory projection over a record set and schema that supplies resolved membership, containment, dependency and sibling-order views.
- **Projected graph**: A visible-record projection used by closure and Mermaid rendering.

## Success Criteria

- **SC-001**: Validation, closure and rendering contain no independent relationship extraction or adjacency reconstruction; all consumers use the one schema-derived model.
- **SC-002**: Existing validation, parity, DAG and CLI tests pass without weakening assertions, and representative before/after outputs match except for the corrected multi-family ordering omission.
- **SC-003**: A schema override with two ordered child families validates each family and renders separate sequence edges for both.
- **SC-004**: No second persisted state or generalized internal graph framework is added.

## Assumptions

- Issue #103 (the upstream IWE interface question) is independent and is not modified by this feature.
- NetworkX may be declared as a direct dependency only if it directly replaces bespoke adjacency and traversal code; otherwise a small typed occurrence model is used, without another graph wrapper.
- Existing public CLI commands, card files, schema overrides and JSON output remain authoritative contracts.
