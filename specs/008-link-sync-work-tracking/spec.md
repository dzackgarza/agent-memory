# Feature Specification: Simplify vault link, sync and work tracking without dropping contracts

**Feature Branch**: `008-link-sync-work-tracking`

**Created**: 2026-12-15

**Status**: Draft

**Input**: Issue [#131](https://github.com/dzackgarza/agent-memory/issues/131), its corrected scope and provenance review, and the original synchronization contract in issue [#6](https://github.com/dzackgarza/agent-memory/issues/6). This specification preserves the shipped behavior in [specs/001-memory-cli/spec.md](../001-memory-cli/spec.md) and does not authorize deleting the portable Markdown knowledge vault or unported work tracking.

## User Scenarios & Testing

### User Story 1 - Link maintenance is delegated only after behavior fixtures pass (Priority: P1)

A vault user renames, splits, moves or deletes notes and expects all established Markdown and wikilink behavior to remain. A maintainer evaluates the actual pinned IWE binding (`liwe`) against every case the local rewrite and section-index helpers claim to handle, keeps at most a thin adapter for a confirmed gap and removes duplicate rewriting only where the pinned operation passes the fixture.

**Why this priority**: Two link-maintenance engines act on the same files with no measured division of labour.

**Independent Test**: New focused fixtures run each link-maintenance behavior through the actual pinned IWE binding in `tests/test_iwe_link_parity.py`; existing link/note/index tests in `tests/test_cli_workflows.py` and `tests/test_operations_links.py` remain unchanged.

**Acceptance Scenarios**:

1. **Given** an IWE-supported rename/extract/inline/delete/normalize operation, **When** vault links or indexes reference a moved/removed note, **Then** the fixture records whether the pinned binding alone preserves the established Markdown-link behavior.
2. **Given** a pinned IWE capability gap, **When** a local adapter remains, **Then** the failing fixture and exact gap are cited; no second general rewriter is retained without a gap.
3. **Given** all fixtures pass through pinned IWE or the confirmed thin adapter, **When** duplicate `rewrite_*`/section-index writer code is removed, **Then** CLI behavior and raw wikilink/backlink semantics remain unchanged.

### User Story 2 - Automatic publication and recoverable conflict handoff satisfy #6 (Priority: P1)

A user edits vault notes manually, sometimes on two machines. Automatic synchronization commits and publishes the manual edit. When two clones edit the same lines, both versions remain recoverable through the specified conflict branch/PR handoff, and main-branch synchronization continues without leaving the vault blocked.

**Why this priority**: The superseded timer recipe did not commit manual edits; `git pull --rebase --autostash` followed by `git push` can exit successfully while publishing none of the edit.

**Independent Test**: Focused real-Git fixtures in `tests/test_sync_contract.py` with temporary vaults and bare remotes verify manual-edit publication, same-line two-clone divergence, conflict branch/PR/handoff diagnostics and continued main sync. Existing sync/doctor cases in `tests/test_cli_workflows.py` remain unchanged.

**Acceptance Scenarios**:

1. **Given** an uncommitted manual edit in the vault worktree, **When** synchronization runs, **Then** the edit is committed and appears on the remote main branch.
2. **Given** two clones modify the same line of a note and both synchronize, **When** divergence occurs, **Then** both versions are preserved in a conflict branch plus GitHub PR/handoff with diagnostics, the local main branch recovers to a usable state, and a later main-branch edit still synchronizes.
3. **Given** synchronization status or doctor is requested, **Then** vault path, initialization, remote, branch, cleanliness, auto-sync installation/enablement, last attempt/success/failure and `gh` availability are reported without inventing successful sync state.
4. **Given** a standard tool/service is adopted with a thin adapter, **When** a systemd timer or watcher triggers it, **Then** it commits before integration/publication and does not masquerade as bidirectional sync with an autostash-only push recipe.

### User Story 3 - Retiring live work tracking requires verified transfer (Priority: P1)

A maintainer considers retiring card/queue/plan work tracking because GitHub issues and itree own live work. Before any retirement, every actual caller and every open card record is inventoried and open obligations are moved with IDs, order, prerequisites, acceptance criteria and evidence preserved, and the transfer is verified. The portable Markdown knowledge vault remains.

**Why this priority**: Cards were explicitly commissioned and may hold unmigrated obligations; deleting the tracker or vault by assumption loses work.

**Independent Test**: Read-only caller and vault-record inventory is retained with transfer verification; existing card/work-tracking tests remain green for any retained capability.

**Acceptance Scenarios**:

1. **Given** any live card/queue/plan tracking code, **When** retirement is proposed, **Then** an inventory names every caller and record affected and identifies every open obligation moved to GitHub/itree.
2. **Given** open card records or unmigrated callers remain, **When** the work is reviewed, **Then** live capability is preserved and the issue stays open; no unsupported deletion or closure occurs.
3. **Given** all obligations are verified transferred, **When** retirement proceeds, **Then** note content remains in the portable Markdown vault, existing note commands and legacy reading contracts are preserved, and #125/#128 are not closed by assumption.

### Edge Cases

- Preserve manual edits made while the vault repository is dirty; do not publish a success result when the remote lacks the edit.
- Preserve conflict diagnostics and both conflicting versions; do not leave main blocked or force-push over remote work.
- Preserve sync status honesty when credentials or `gh` authentication are missing.
- Do not touch the user's central vault during tests or planning; use temporary vaults and temporary Git repositories.
- Treat links handled by IWE, `zk` queries and read-only note navigation as distinct owners; do not conflate raw wikilinks with Markdown link projections from #127.

## Requirements

### Functional Requirements

- **FR-001**: Link maintenance MUST be evaluated through the actual pinned IWE binding, not only the IWE CLI, with a failing fixture for every behavior claimed by local `rewrite_wikilinks_*`/`rewrite_wikilink_*` or section-index writing before any such code is removed.
- **FR-002**: Duplicate link rewriting and section-index writing MUST be removed only where pinned IWE operations preserve the established Markdown-link and index behavior. Retain at most a thin adapter for a confirmed upstream gap and cite its failing fixture. Preserve rename/extract/inline/delete normal behavior and the liwe mutation/retrieve boundary.
- **FR-003**: Automatic synchronization MUST satisfy issue #6: manual vault edits are committed and published, same-line edits in two clones preserve both versions through the specified conflict branch/PR handoff, later main-branch synchronization continues, and doctor/status report the listed vault, Git, auto-sync and `gh` facts honestly.
- **FR-004**: Use a standard tool/service plus the smallest required adapter where possible. The chosen mechanism MUST commit manual edits before integration/push and MUST NOT merely run `git pull --rebase --autostash` plus `git push` as an acceptance substitute. Do not remove the existing sync capability until the replacement passes the #6 fixtures.
- **FR-005**: Any retirement of live work cards/queue/plan tracking MUST be preceded by an inventory of actual callers and moved records and verified transfer of open obligations to GitHub/itree, preserving task IDs, order, prerequisites, acceptance criteria and evidence.
- **FR-006**: Preserve the portable Markdown knowledge vault, note/index behavior and all unported card/work-tracking capabilities. Issues #125 and #128 remain independent owner refactors until migration evidence warrants a scope decision.
- **FR-007**: Planning and verification MUST use temporary vaults and temporary Git repositories, not the user's central vault; do not modify vault data unnecessarily.

### Key Entities

- **Vault link maintenance**: Pinned IWE binding operations versus local link/section-index convenience helpers.
- **Automatic synchronization**: Trigger, commit, integrate/publish, conflict branch/PR handoff, status and doctor reporting.
- **Work-tracking obligation**: Card/queue/plan record or caller to migrate with IDs, order, prerequisites, acceptance and evidence.

## Success Criteria

- **SC-001**: Every claimed local link-rewriting behavior has a fixture against the pinned IWE binding; only fixture-backed gaps retain a thin adapter and duplicate rewriters are removed where IWE passes.
- **SC-002**: Real-Git fixtures demonstrate manual-edit publication, same-line divergence preservation with conflict handoff, continued main sync and honest status/doctor reporting under #6.
- **SC-003**: No live work-tracking capability or portable Markdown vault data is deleted before a verified inventory and obligation transfer; #125/#128 remain independent.
- **SC-004**: Tests and planning touch only temporary vaults/repositories; no timer-only recipe is used as acceptance evidence.

## Assumptions

- Corrected scope in issue #131 supersedes the original deletion phases and timer recipe; the retained original proposal is provenance only.
- Existing synchronization contract #6 remains binding; standard Git/GitHub tooling and user systemd scheduling may compose the replacement with a minimal adapter.
- Planning and implementation use existing repository tests and temporary fixtures; no Docker or Lean build is required.
