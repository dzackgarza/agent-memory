# agent-memory

`agent-memory` is a global and project-scoped Markdown memory database for agents. It stores memories and vault-backed plan cards as plain files in an IWE-backed vault and provides CLI operations for creation, retrieval, updates, deletion, search, inspection, and plan-card lifecycle work.

## Execution Contract

Run every `agent-memory` command through this prefix:

```bash
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory
```

Use static inspection before operational work when shipped guidance declares a capability:

```bash
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory --help
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory --version --format json
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory --version --format json --require-capability inspect-paths-kind-v2
```

The version commands report identical manifests when invoked for the same package revision. They do not require a vault, project binding, or optional runtime tools.

## Setup

`just setup` provisions the required runtime tools (`rg`, `zk`, and Probe), prompts for the global vault path, and initializes it through the canonical released command. Git is an OS prerequisite; install it with your OS package manager before setup:

```bash
just setup
```

`just install` is an optional developer setup endpoint. It provisions the same runtime tools and installs the editable `agent-memory` console for checkout development:

```bash
just install
```

Bind a repository to the vault:

```bash
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory init project --vault <vault>
```

This registers the project in the vault's `_meta/projects.toml`, adds an `AGENTS.md` pointer to the project memory key, and symlinks the repository `.agents` and `.hermes` paths to the vault-owned project directory. Existing local `.agents` or `.hermes` contents are merged during initialization. The project id derives from the GitHub origin remote when available and from the git root folder name otherwise; use `--project-id <name>` only to override that value.

### Global Operations from an Unbound Directory

Global-scope operations (`add --scope global`, `search --scope global`, and `doctor`) do not require a bound repository. Inside a bound repository, every scope uses that repository's configured vault. From an unbound directory, global operations resolve the vault from `AGENT_MEMORY_VAULT`, then use `~/.agent-memory-vault` when it is unset:

```bash
export AGENT_MEMORY_VAULT=/path/to/global-vault
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory add --scope global --type advice --title "Cross-repo lesson" --content "..."
```

`project` and `both` scopes require a bound repository.

## Normal Workflow

Create a memory:

```bash
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory add --scope project --type decision --title "Parser choice" --content "Use the existing parser boundary."
```

Memory types are `decision`, `trap`, `advice`, `context`, `reference`, and `plan`.

Search before retrieving an unknown key:

```bash
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory search --scope both "parser"
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory retrieve projects/<project-id>/decisions/parser-choice
```

`retrieve`, `update`, and `delete` require a full vault-relative key:

```bash
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory update projects/<project-id>/decisions/parser-choice --content "Updated Markdown body."
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory delete projects/<project-id>/decisions/parser-choice
```

Validate the current repository setup:

```bash
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory doctor
```

## Plan Cards

Project plan cards live under `projects/<project-id>/plans/`. Card definitions generate their CLI groups, so `feature add`, `plan add`, `phase add`, and `task add` use the same card creation engine. `plan` is a configured card type with validation and DAG rendering; it is not a memory-note write path.

```bash
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory feature add FEATURE-DEMO --set title=Demo --set status=in-progress --set description="Plan card in the vault" --set plans=[[PLAN-DEMO]]
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory plan add PLAN-DEMO --parent FEATURE-DEMO --set title=Plan --set status=in-progress --set parents=[[FEATURE-DEMO]] --set successCriteria=ships --set tasks=[[TASK-DEMO]] --set tags=FEATURE-DEMO
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory phase add PHASE-DEMO --parent PLAN-DEMO --set title=Phase --set status=in-progress --set parents=[[PLAN-DEMO]] --set successCriteria=phase-ships --set tasks=[[TASK-DEMO]] --set tags=FEATURE-DEMO --set tags=PLAN-DEMO
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory task add TASK-DEMO --parent PHASE-DEMO --set title=Task --set status=in-progress --set parents=[[PHASE-DEMO]] --set successCriteria=task-ships --set tags=FEATURE-DEMO --set tags=PLAN-DEMO --set tags=PHASE-DEMO
```

Validate and render the shared DAG:

```bash
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory plan validate
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory plan dag
```

Migrate an existing card tree into the vault:

```bash
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory plan migrate --from .agents/plans
```

Search and retrieve plan cards through the same vault-key surface:

```bash
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory search --scope project "plan card"
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory retrieve projects/<project-id>/plans/features/FEATURE-DEMO/FEATURE-DEMO
```

`plan validate` and `plan dag` load every registered project plans root from vault metadata, so cross-project `dependsOn` references are validated and rendered from one shared graph.

## Search

Default search returns JSON with deduped results and separate key/title, exact-content, fuzzy-content, and ranked-content matches. Use explicit modes when required:

```bash
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory search keys --scope project "parser"
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory search content --scope both --mode exact "literal text"
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory search content --scope both --mode fuzzy "approximate topic"
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory search content --scope both --mode ranked "semantic context"
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory search metadata --scope project --type decision --tag project --created-after 2026-06-13T00:00:00+00:00
```

## Inspect

`inspect` is read-only. Use it for navigation, schema discovery, path enumeration, graph traversal, outline extraction, recency filtering, and graph export:

```bash
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory inspect overview --scope both --format json
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory inspect schema --format json
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory inspect paths --scope project --kind notes --format json
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory inspect tree --scope project --depth 2 --format json
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory inspect links projects/<project-id>/decisions/parser-choice --direction parents --depth 1 --format json
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory inspect outline projects/<project-id>/decisions/parser-choice --format json
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory inspect recent --scope both --since 2026-06-13T00:00:00+00:00 --format json
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory inspect stats --scope both --by type --format json
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory inspect export --scope project --profile map --format graph-json
```

## Maintenance

Maintenance commands are separate from normal CRUD and search work:

```bash
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory maintain init-global --vault <vault>
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory maintain skill vault-maintenance
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory maintain move <key> --to global/traps
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory maintain split <key> --section "Section Title"
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory maintain merge <key> --reference <other-key>
uvx --python 3.14 --from git+https://github.com/dzackgarza/agent-memory agent-memory maintain squash <key> --depth 3
```

When an `agent-memory` command has a commit or validation failure, or vault recovery is explicitly requested, dispatch a dedicated `vault-maintenance` subagent. It owns inspection, repair, validation, commit, and push of affected vault paths while the parent continues unrelated work. A dirty worktree neither triggers maintenance nor blocks path-scoped memory CRUD; preserve unrelated changes.

## Dependencies

Runtime tools:

- `git`
- `rg`
- `npx`
- `@probelabs/probe`
- `zk`

IWE is an in-process implementation dependency and library-provenance component. It is not a user-installed executable.

Setup tools:

- `uv`
- `cargo`
- `gh`
- `gum`
- `tar`
- `trash`

Python dependencies are declared in `pyproject.toml`.
