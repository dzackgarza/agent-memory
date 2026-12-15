# Feature Specification: Canonical note wire contract owned by Pydantic models

**Feature Branch**: `003-note-wire-contract`

**Created**: 2026-12-15

**Status**: Draft

**Input**: Issue [#126](https://github.com/dzackgarza/agent-memory/issues/126) and its specification analysis finding AM-126-RECONCILE-BOOL-01. This specification preserves the shipped note behavior and the raw-document boundary defined by [specs/001-memory-cli/spec.md](../001-memory-cli/spec.md).

## User Scenarios & Testing

### User Story 1 - One declaration of the canonical note schema (Priority: P1)

A contributor needs to know the fields, types, defaults and variant keys of a canonical note. The existing Pydantic model family declares them once; serialization and validation come from that model family rather than repeated field lists and procedural checks.

**Why this priority**: The note wire schema is currently declared both in Pydantic and in handwritten serializers and validators that can drift.

**Independent Test**: `just test-file tests/test_okf_reconciliation.py` and focused cases in `just test-file tests/test_cli_workflows.py` pass after new notes, promotion, pointers and normalization produce the same metadata.

**Acceptance Scenarios**:

1. **Given** any supported note variant, **When** the canonical metadata is written, **Then** keys, values, order and YAML representation come from one inherited serialization method using Pydantic's JSON-compatible dump.
2. **Given** invalid field types, wrong enum strings, missing fields, unknown keys or invalid defaults on the canonical merged mapping, **When** canonical validation runs, **Then** it raises the existing path-qualified `MalformedMemoryError` diagnostics.
3. **Given** a canonical merged mapping with `promotable: 0`, **When** validation runs, **Then** it rejects the non-bool value even though Python treats zero as false.

### User Story 2 - Legacy merge behavior and permissive reads remain intact (Priority: P1)

A user has legacy Markdown notes with custom metadata, partial metadata or embedded legacy frontmatter blocks. Ordinary reads remain permissive. Embedded-block reconciliation preserves its existing primary-value retention and conflict behavior.

**Why this priority**: Applying strict canonical validation to every raw read or changing the legacy merge would break existing notes.

**Independent Test**: `just test-file tests/test_okf_reconciliation.py` and the legacy/custom metadata cases in `just test-file tests/test_cli_workflows.py`.

**Acceptance Scenarios**:

1. **Given** a canonical note with primary `promotable: false` and embedded `promotable: 0`, **When** reconciliation merges them, **Then** the existing equality-based merge keeps the primary value and the merged mapping is accepted.
2. **Given** primary `promotable: 0` and embedded `promotable: false`, **When** reconciliation runs, **Then** the existing primary retention keeps `0` and canonical validation rejects the merged mapping.
3. **Given** a partial or legacy document with custom fields, **When** it is read, inspected or searched, **Then** it is not converted into a full canonical note and its existing metadata and timestamp behavior remain.

### User Story 3 - Shared construction and one YAML mapping adapter (Priority: P2)

New project/global notes, promoted notes and pointers use one common-field construction and variant-selection path. Ordinary and embedded raw mappings use one generic YAML metadata adapter.

**Why this priority**: Duplicated constructor arguments and mapping adaptation are the remaining duplicate ownership after schema serialization moves to Pydantic.

**Independent Test**: Focused CLI cases covering add, update, type move, promotion/normalize and malformed metadata continue to match output and side effects.

**Acceptance Scenarios**:

1. **Given** origin project, project scope or global scope inputs, **When** a canonical note is constructed, **Then** variant selection applies the existing precedence: origin project id, then project scope, otherwise global.
2. **Given** a promotion pointer or promoted note, **When** it is created, **Then** its distinct timestamp, tag, origin and pointer policies are preserved through the shared construction path.
3. **Given** embedded and ordinary YAML mappings, **When** they are adapted, **Then** one generic adapter normalizes dates, nested values and scalar types with existing contextual errors.

### Edge Cases

- Preserve exact acceptance/rejection for enum string values, wrong YAML scalar types, nonstring tag items, missing fields and omitted/default/invalid literals including numeric and string lookalikes.
- Preserve variant-specific extra-key rejection and legacy embedded-block unknown-key/conflict failures before any write.
- Preserve accepted odd historical scope/variant combinations and do not add strict validation to `read_memory`, `inspect`, `search` or legacy paths.
- Preserve field ordering and default inclusion as emitted today, including explicit false/default values and enum string values.

## Requirements

### Functional Requirements

- **FR-001**: The existing Pydantic note model family MUST be the sole declaration of canonical note fields, types, defaults, fixed literals and variant-specific keys. `promotable` MUST be a strict false literal on canonical validation; non-bool wire inputs MUST be rejected even if a library literal comparison would accept a numeric lookalike.
- **FR-002**: All note variants MUST use one inherited serialization method or one `model_dump(mode="json")` write boundary. `base_yaml_payload` and per-variant field-by-field payload constructors MUST be deleted, while field ordering and default inclusion remain unchanged.
- **FR-003**: Canonical metadata validation MUST use one variant-selection step with existing precedence (`origin_project_id` present, else project scope, else global), normalize accepted enum strings exactly as today before strict `model_validate`, and translate validation failures to existing path-qualified `MalformedMemoryError` diagnostics.
- **FR-004**: Allowed embedded keys MUST be derived from the model family rather than a duplicated field set. `validate_okf_contract_defaults`, `reject_unexpected_okf_keys` and `metadata_bool` MUST be removed when their responsibilities move to the models and shared validation.
- **FR-005**: New-note construction, promoted notes, pointers and normalize MUST use one common-field construction path while preserving distinct timestamp, tag, origin, pointer and variant policies.
- **FR-006**: Ordinary and embedded raw-frontmatter mapping adaptation MUST share one generic YAML metadata adapter, preserving contextual errors, date/time normalization and nested values. Existing `reconcile_okf_frontmatter` merge and conflict semantics MUST remain unchanged.
- **FR-007**: Raw document reading MUST remain deliberately permissive. Ordinary reads, inspect, search, legacy plan/update paths and partial notes MUST NOT receive blanket canonical validation, default filling or field stripping.
- **FR-008**: Strict false admission applies to the canonical merged mapping after legacy reconciliation. It does not authorize rejecting an embedded occurrence already discarded by the existing equality-based merge.

### Key Entities

- **Canonical note metadata**: A variant-specific Pydantic model with declared fields, strict types, defaults and literal constraints.
- **Raw document mapping**: A permissively decoded YAML mapping from ordinary or embedded frontmatter that is not yet a canonical note.
- **Merged canonical mapping**: The mapping produced by legacy reconciliation and then validated against the selected canonical variant model.

## Success Criteria

- **SC-001**: Canonical field definitions and YAML payload shape are declared only in the Pydantic model family; superseded procedural validation and serializers are deleted.
- **SC-002**: New notes, updates, promotions, pointers and normalize emit the same metadata keys, values, order and YAML text as before.
- **SC-003**: Existing reconciliation and CLI tests pass unweakened, including the two `promotable` primary/embedded order cases and ordinary integer rejection.
- **SC-004**: Raw reads remain permissive and no new dependency, secondary schema or public command change is introduced.

## Assumptions

- Pydantic 2.12.0's existing `model_dump(mode="json")` and field/model validators provide the required serialization and validation behavior.
- The legacy merge asymmetry (`false` plus embedded `0` succeeds; `0` plus embedded `false` fails the canonical merged check) is preserved as current behavior, not redefined by this feature.
