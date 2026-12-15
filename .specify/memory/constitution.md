# agent-memory Constitution

The existing repository governing sources are [AGENTS.md](../../AGENTS.md),
[CONTRIBUTING.md](../../CONTRIBUTING.md) and [README.md](../../README.md).
Preserve their requirements and acceptance criteria.

Every authorized work unit follows the
[shared native Spec Kit workflow](https://github.com/dzackgarza/ai/blob/main/spec-kit/workflows/README.md).
The global policy supplies the common constitution defaults and required
contribution alignment; the repository-specific principles below govern the
substantive work. The owning issue and its feature artifacts retain
requirements, dependencies, proofs, tests and delivery evidence. No local copy
of the global workflow or Frontier extension is required.

## Sources

| ID | Source |
| --- | --- |
| [RM] | `README.md` (Install And Setup, Normal Workflow, Reading existing plan cards, Search, Inspect, Maintenance, Dependencies) |
| [DT] | `DESIGN-TRANSCRIPT.md` (§1–§8: the original design brief and recommended design) |
| [AR] | `ARCHITECTURE.md` (subsystems, persistence, external delegation) |
| [AG] | `AGENTS.md` (planning migration, review guidelines) |

## Core Principles

### M1. A thin wrapper over existing Markdown tools

The product is a project-aware convenience layer over a plain Markdown vault,
"the agent equivalent of a headless Obsidian vault" [DT]. IWE (through the
`liwe` crate) owns the graph, document reading and rename/delete/edit
algorithms; ripgrep, zk and Probe own search and indexing; Git owns
synchronization and remote authentication; user systemd owns scheduling [AR].
The wrapper owns only project detection, scoping, templates, command
composition, output parsing, failure classification and invocation
parameters. It does not implement a database, embedding stack, parser,
backlink engine or MCP layer [DT §1, §6]. New capability is composed from
those tools before any owned implementation is considered. Read-only CLI
navigation and export may project Markdown link occurrences directly when
the pinned IWE binding lacks the required raw-source, ordering or lazy-read
behavior; the owning feature records the measured gap, and the projection
creates neither a mutation path nor a second backlink engine.

### M2. Plain files are the authority

Markdown notes, indexes and YAML card frontmatter are authoritative user data,
readable and editable with ordinary file-system and search tools [AR, DT].
Derived indexes (zk's notebook index, the shared search index) are rebuilt
from them and never become the source of truth; binding a project does not
refresh the shared search index, and an unrelated index operation does not
block binding [RM].

### M3. One central vault with global and project scopes

A single vault holds global memory and one directory per bound project. A
repository holds only a pointer: an `AGENTS.md` memory key and `.agents`/
`.hermes` symlinks into the vault [RM, DT §5]. Project identity comes from the
GitHub origin remote, else the git root name, else an explicit
`--project-id`; it is resolved through the links, not inferred from an index
record [RM, AR]. Global operations work from an unbound directory through
`AGENT_MEMORY_VAULT` or the shipped default; `project` and `both` scopes
require a bound repository [RM].

### M4. Exact keys and preserved metadata

`retrieve` takes a full vault-relative key; fragments are not a supported
contract, and search is how keys are discovered [RM]. An update preserves the
authoring timestamp and every field it does not change; damaged metadata is
restored only from verified history, never guessed [RM].

### M5. Reading never mutates; maintenance is separate

`inspect` and `search` are read-only. Vault-changing maintenance (`init-global`,
`move`, `split`, `merge`, `squash`, `normalize`) lives under `maintain` [RM].
A dirty vault is an ephemeral error state repaired through the vault-maintenance
workflow on a real failure or request; a dirty worktree alone neither triggers
maintenance nor blocks path-scoped CRUD, and unrelated changes are preserved
[RM, AG].

### M6. Plan cards are legacy records

Work is selected with itree and planned with Spec Kit on the owning GitHub
issue. Existing plan cards are read only to migrate their open obligations to
the owning issues, preserving order, acceptance criteria and evidence [RM, AG].
New plan cards are not a planning surface for this repository's own work.

## Engineering defaults particular to this repository

- **E1. Tier 1.** Tier 1 core behavioral acceptance is the Independent Tests
  of the P1 stories in `specs/001-memory-cli/spec.md`, run against a temporary
  vault and temporary Git repositories, never the user's vault.
- **E2. Feedback loop.** `specs/000-feedback-loop/spec.md` is the one
  specification of the development feedback loop and its timing.

## Governance

Amend in place with a version bump: MAJOR when a principle is removed or
reversed, MINOR when one is added or materially expanded, PATCH for
clarifications.

**Version**: 1.1.0 | **Ratified**: 2026-12-12 | **Last Amended**: 2026-12-15
