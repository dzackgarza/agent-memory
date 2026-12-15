# Implementation Plan: Canonical note wire contract owned by Pydantic models

**Branch**: `003-note-wire-contract` | **Date**: 2026-12-15 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/003-note-wire-contract/spec.md` and issue [#126](https://github.com/dzackgarza/agent-memory/issues/126).

## Summary

Move the canonical note wire schema into the existing Pydantic model family, derive serialization there, replace repeated canonical validation/construction branches with one variant-selection path, and consolidate the raw YAML mapping adapter. Preserve legacy reconciliation, raw-document permissiveness and all CLI side effects.

## Technical Context

**Language/Version**: Python 3.14

**Primary Dependencies**: Pydantic 2.12.0, PyYAML, python-frontmatter, existing operations module

**Storage**: Existing Markdown notes and YAML frontmatter; no new persisted state

**Testing**: pytest through `just test-file`

**Target Platform**: Linux CLI

**Project Type**: Single project CLI and library

**Performance Goals**: Not stated by the request

**Constraints**: No new dependency, no blanket raw-document validation, preserve exact metadata output, YAML representation and diagnostics

**Scale/Scope**: `src/agent_memory/models.py`, `src/agent_memory/operations.py`, note-construction and normalization test paths

## Constitution Check

- M1/M2: Markdown files remain authoritative; the model owns interpretation and serialization only.
- M4: Exact keys and preserved metadata remain mandatory; timestamp/update behavior is unchanged.
- M5: normalize remains under maintenance; no read command mutates.
- E1: existing reconciliation and CLI tests remain the tier-1 acceptance.

No constitution violation requires justification.

## Project Structure

```text
specs/003-note-wire-contract/
├── spec.md
├── plan.md
└── tasks.md
src/agent_memory/
├── models.py       # Canonical note model family, validators, serialization
└── operations.py   # Variant selection, construction, YAML adapter, legacy reconciliation
tests/
├── test_okf_reconciliation.py
└── test_cli_workflows.py
```

**Structure Decision**: Keep the existing model family and operations boundary; add no module or schema layer. `models.py` owns canonical fields, strict literals and JSON-compatible serialization; `operations.py` owns variant selection, document diagnostics, raw mapping adaptation and legacy reconciliation.

## Decisions

- **Model ownership**: Implement a strict `promotable: Literal[False] = False`-style canonical constraint with an explicit strict bool validator so `0`/`1`/strings are rejected. Keep `source` and `confidence` literals authoritative in the model. Use one inherited `model_dump(mode="json")`-based serialization path and remove `base_yaml_payload` and all `to_yaml_payload` methods.
- **Variant selection**: Replace the three repeated constructor/validation branches in `canonical_okf_metadata` with one selector: `origin_project_id` presence first, then project scope, else global. Normalize known enum fields from exact accepted strings before strict validation; let the selected model validate remaining fields, extras and defaults. Catch `ValidationError` and raise path-qualified `MalformedMemoryError` with existing wording.
- **Model-derived keys**: Compute allowed embedded key sets from the model family's fields; delete `reject_unexpected_okf_keys`, `validate_okf_contract_defaults` and `metadata_bool` after all callers migrate.
- **Shared construction and adapter**: Introduce one common construction helper for base canonical fields and use it from `note_metadata`, new-note creation, promotion and pointer paths. Normalize ordinary and embedded YAML mappings through one generic `yaml_metadata_value` adapter. Do not change `reconcile_okf_frontmatter` equality merge behavior or its error timing.
- **Raw boundary**: Keep `read_memory`, inspect, search, legacy plan/update and partial metadata readers permissive. Ensure no canonical model validation is added to raw reads or stored in a new schema. Add the two primary/embedded scalar order assertions plus ordinary canonical integer rejection to reconciliation tests.

## Risks and Mitigations

- **Formatting drift**: Compare serialized bytes for default false fields, enums and nested/date values in focused tests before deleting handwritten payload methods.
- **Legacy asymmetry**: Preserve primary-value retention in `reconcile_okf_frontmatter`; add regression cases for `promotable: false` + embedded `0` and `promotable: 0` + embedded `false`.
- **Scope creep**: Do not redesign card schemas, migrate legacy notes or rewrite IWE rendering.
