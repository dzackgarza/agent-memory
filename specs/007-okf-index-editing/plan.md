# Implementation Plan: Parser-owned OKF index editing and normalization boundary

**Branch**: `007-okf-index-editing` | **Date**: 2026-12-15 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/007-okf-index-editing/spec.md` and issue [#130](https://github.com/dzackgarza/agent-memory/issues/130).

## Summary

Move managed OKF index entry recognition and edits into one index-document owner built on markdown-it-py `SyntaxTreeNode`, migrate all index writers and grouped normalization to it, and enclose complete normalization writes in pre-invocation snapshot/restore rollback satisfying baseline SC-002.

## Technical Context

**Language/Version**: Python 3.14

**Primary Dependencies**: markdown-it-py 4.x `SyntaxTreeNode`, existing legacy reconciliation and liwe binding

**Storage**: Existing Markdown notes/indexes and vault Git; no new persistent index

**Testing**: pytest via `just test-file`

**Target Platform**: Linux CLI

**Project Type**: Single project CLI and library

**Performance Goals**: Not stated by the request beyond one parse/write per index for ordinary grouped normalization

**Constraints**: Preserve physical bytes, line endings, grammar, diagnostics, scoped commits and liwe rendering; preserve unrelated edits on failure

**Scale/Scope**: New `src/agent_memory/okf_index.py`, operations consumers/normalization, link/index tests and CLI failures

## Constitution Check

- M1: markdown-it-py owns CommonMark syntax; the index owner keeps only OKF domain rules and byte-preserving edits.
- M2: Markdown index files remain authoritative; entries derive from current contents and no persistent index is kept.
- M5: normalize remains maintenance under `maintain`; inspect/search are unaffected.
- E1: existing `test_operations_links.py` and CLI baseline tests remain acceptance, extended with SC-002 failure evidence.

No constitution violation requires justification.

## Project Structure

```text
specs/007-okf-index-editing/
├── spec.md
├── plan.md
└── tasks.md
src/agent_memory/
├── okf_index.py    # New sole owner for managed index entries and edits
└── operations.py   # Public helpers delegate; consumers and normalization use owner
tests/
├── test_operations_links.py
└── test_cli_workflows.py
```

**Structure Decision**: Add `okf_index.py` for parsed-node structural recognition and byte-preserving document edits. Keep note metadata reconciliation, liwe normalization and Git commits in their existing owners.

## Decisions

- **Parser delegation**: Parse the index body (after frontmatter offset) with existing markdown-it-py. Use `SyntaxTreeNode` structural nodes and `.map` source maps to identify headings, bullet-list depth and canonical one-line managed items. Preserve current preorder heading state (only `Concepts` and `Subdirectories` active), depth-one bullet-list semantics, link-open first child and `" - "` text rule. Do not broaden grammar, use regex or whole-document renderer.
- **Edit interface**: Define a small index-document object/state derived from file bytes and parsed entries that supports lookup, append, replace/upsert and removal with existing `require_index`, alternate targets, extensionless alias matching, duplicate-target errors, CRLF/no-final-newline behavior and byte preservation. Existing helpers delegate. Remove `remove_index_link_by_target` from internal paths.
- **Grouped normalization**: After `iwe.normalize`, group ordered reconciled note updates by parent index. Apply updates in order using the index owner: update a known canonical line in memory, and if a change alters Markdown structure, reparse the updated text before later target-dependent matching. Write each touched index once on the ordinary path. Do not prevalidate unrelated entries.
- **Normalization rollback**: Before the first write in `normalize_memories`, capture pre-invocation bytes and existence for the complete set of files this invocation may change: selected notes, all affected parent indexes and the actual paths returned/changed by liwe normalization, plus any derived vault path write that participates in the command. On any exception after writes begin (reconciliation write, liwe, index batch, zk refresh or scoped commit failure), restore exactly those captured bytes/existence and preserve unrelated worktree/staged entries; ensure no commit is created on failure. Implement this in the normalization operation using direct snapshot/restore helpers, not a generic transaction framework.
- **Failure ordering**: Keep preflight checks (missing index, frontmatter reconciliation failures) before writes as today. Roll back successful prefix writes when a later reconciliation/liwe/index/commit step fails so the complete command has no partial write. Keep duplicate alias diagnostics equivalent to the sequential operation.
- **Consumers**: Migrate initialization/add, transition, delete, split/promotion and normalize calls to the owner; keep public helpers as direct delegation for tests/callers.

## Risks and Mitigations

- **Parser parity**: Compare current and new parsed entry results across every fixture in `test_operations_links.py`, adding frontmatter apparent links, nested/ordered lists, blockquotes, multiline items, emphasis/code, secondary links, duplicate aliases, extensionless targets, CRLF and unterminated final lines.
- **Batch write count**: Add a focused normalization witness that counts index parses/writes for multiple sibling notes (or equivalent boundary instrumentation) while asserting refreshed descriptions, order and commit contents.
- **Rollback correctness**: Add post-liwe duplicate-alias failure and forced scoped-commit failure fixtures asserting pre-invocation bytes, preserved unrelated edits and no unintended commit.
