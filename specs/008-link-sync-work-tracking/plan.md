# Implementation Plan: Simplify vault link, sync and work tracking without dropping contracts

**Branch**: `008-link-sync-work-tracking` | **Date**: 2026-12-15 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/008-link-sync-work-tracking/spec.md` and issue [#131](https://github.com/dzackgarza/agent-memory/issues/131).

## Summary

Evaluate and remove redundant link maintenance only after fixtures through the pinned IWE binding prove behavior parity; replace synchronization with a standard tool/service plus minimal adapter that satisfies all #6 manual-edit publication and conflict-handoff requirements; and keep live work tracking and the portable Markdown vault until a verified caller/record inventory and obligation transfer supports any retirement.

## Technical Context

**Language/Version**: Python 3.14 with pinned `liwe` Rust binding and existing Rust adapter

**Primary Dependencies**: GitHub `gh`, Git, existing user systemd scheduling/lifecycle CLIs and liwe binding; no new orchestration framework

**Storage**: Existing vault Markdown and Git repository; conflict branches and PR handoff use Git/GitHub

**Testing**: pytest through `just test-file`, using temporary vaults and temporary Git repositories

**Target Platform**: Linux CLI with user systemd

**Performance Goals**: Not stated by the request

**Constraints**: Preserve #6 synchronization contract, link/index behavior, portable Markdown vault, work-tracking records and all existing CLI contracts; no broad suites or user-vault mutation

**Scale/Scope**: `src/agent_memory/operations.py`, `src/agent_memory/iwe.py`, `rust/ops.rs` only if pinned binding requires a thin adapter, tests, and read-only inventory evidence

## Constitution Check

- M1 (thin wrapper): prefer IWE for link maintenance and standard Git/GitHub/systemd tooling for sync; retain only fixture-backed thin adapters.
- M2 (plain files authoritative): keep portable Markdown vault and note/card files authoritative; no deletion of user knowledge.
- M5 (maintenance separate): sync remains a Git/maintenance concern; planning/testing uses temporary repos.
- M6 (cards legacy records): migrate open obligations before retiring any tracker; preserve work tracking until verified.

No constitution violation requires justification.

## Project Structure

```text
specs/008-link-sync-work-tracking/
├── spec.md
├── plan.md
├── research.md          # Verified caller/record inventory and replacement decision evidence
└── tasks.md
src/agent_memory/
├── operations.py        # Thin sync adapter, CLI/doctor/status and retained link adapter only for gaps
└── iwe.py               # Existing pinned binding facade; extend only if required
rust/ops.rs              # Existing binding adapter if pinned IWE call needs exposure
tests/
├── test_iwe_link_parity.py   # New pinned-IWE link behavior fixtures
├── test_sync_contract.py     # New #6 real-Git publication/conflict/status fixtures
└── existing link/sync/card tests
```

**Structure Decision**: Keep compatibility commands (`sync run/status/install/enable/disable/remove`, doctor status) as thin adapters over the selected maintained tool/service. Keep `operations.py`/`iwe.py` changes limited to confirmed pinned binding gaps and deletion of duplicate helpers after parity proof. Retain a research/inventory artifact for #131 evidence rather than a separate tracker.

## Decisions

- **Link fixture matrix first**: Record one fixture per claimed behavior of `rewrite_wikilinks_in_text`, `rewrite_wikilink_files`, `rewrite_non_index_wikilink_files`, `rewrite_wikilink_paths`, `rewrite_wikilinks`, `wikilink_rewrite_map` and `write_section_indexes`. Run each through the actual pinned `liwe` binding (`iwe.py`/Rust adapter) for rename/extract/inline/delete/normalize, not only CLI output. Delete duplicate rewriting only for passing cases; for real gaps, retain the smallest adapter and cite the failing fixture in the plan/research evidence. Do not change card link semantics or raw wikilink behavior outside this matrix.
- **Synchronization replacement**: Evaluate maintained tools/services (for example a systemd timer calling a standard Git sync tool/adapter versus the existing minimal composition) against #6 fixtures. The acceptance baseline is behavior, not the superseded recipe: manual edit committed and pushed; same-line two-clone conflict preserves both versions in a conflict branch plus PR/handoff; main branch recovers and later sync continues; doctor/status reports path, init, remote, branch, cleanliness, auto-sync install/enable/active state, last sync attempt/success/failure and `gh` auth. Prefer small Git/GitHub composition with a timer/service trigger and minimal CLI adapter; do not keep an internal sync engine/state file if a standard tool plus adapter covers the contract, and do not delete it until fixtures pass.
- **Real-Git tests**: Use temporary vaults, temporary bare remotes and controlled Git identities/config; never use `~/.agent-memory-vault` or the user's real remote. Fixtures must cover manual edit before trigger, same-line divergence across two clones, conflict branch/PR diagnostics, main continuation and missing credential/`gh` failure reporting.
- **Work-tracking inventory and transfer**: Perform a read-only inventory of all actual callers of `src/agent_memory/cards/` and card/queue/plan/migration operations, plus moved records in the vault if any. Map each open obligation to GitHub/itree preserving IDs, order, prerequisites, acceptance and evidence; verify the transfer on the issue before retiring anything. Keep the portable Markdown vault and legacy note commands; keep #125/#128 independent. If any obligation or caller remains, preserve live capability and leave #131 open rather than assuming completion.
- **No timer-only shortcut**: A timer or file watcher may trigger synchronization, but the implementation under test must commit manual edits before integration/push and perform the conflict handoff; `git pull --rebase --autostash` followed by `git push` is explicitly not acceptance evidence.

## Risks and Mitigations

- **Silent data loss in sync**: Test uncommitted manual edits and assert remote content, not just exit status.
- **Conflict deadlock**: Test both versions preserved and subsequent main sync after conflict handoff.
- **Premature deletion of cards/links**: Gate deletion on fixture/inventory evidence and keep portable vault data intact.
- **Binding capability uncertainty**: Verify through pinned binding and record exact gap fixtures rather than assuming IWE CLI behavior equals binding behavior.
