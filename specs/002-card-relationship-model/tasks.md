# Tasks for [card relationship model](https://github.com/dzackgarza/agent-memory/issues/125)

<!-- itree-task-document:v1:start -->
### Unit 1: T001
Paths: src/agent_memory/cards/relationship.py, tests/test_card_validation_parity.py, pyproject.toml, uv.lock
- [ ] T001 id = "T001"
    order = 0
    prerequisites = []
    requirements = []
    evidence = {"pending":"multi-family fixture and output parity"}
    goals = []
    description = "Add the schema-derived card relationship occurrence model, its direct multi-family fixture and any declared graph dependency in src/agent_memory/cards/relationship.py, tests/test_card_validation_parity.py and pyproject.toml"
    acceptance = "just test-file tests/test_card_validation_parity.py passes with the multi-family ordered_children fixture using the new relationship model"

### Unit 2: T002
Paths: src/agent_memory/cards/validation.py, tests/test_card_validation.py, tests/test_card_validation_parity.py
- [ ] T002 id = "T002"
    order = 1
    prerequisites = ["T001"]
    requirements = []
    evidence = {"pending":"focused validation tests"}
    goals = []
    description = "Migrate reference, containment, dependency, status, sibling-order, filesystem and ancestry validation in src/agent_memory/cards/validation.py to the common relationship model while preserving diagnostics"
    acceptance = "just test-file tests/test_card_validation.py && just test-file tests/test_card_validation_parity.py passes with unchanged assertions and deterministic diagnostic order"

### Unit 3: T003
Paths: src/agent_memory/cards/dag.py, src/agent_memory/operations.py, tests/test_card_dag.py, tests/test_cli_workflows.py
- [ ] T003 id = "T003"
    order = 2
    prerequisites = ["T002"]
    requirements = []
    evidence = {"pending":"focused DAG and CLI parity checks"}
    goals = []
    description = "Migrate local_card_closure and DAG rendering in src/agent_memory/cards/dag.py and src/agent_memory/operations.py to the common relationship model, preserving visibility, Mermaid output and CLI parity"
    acceptance = "just test-file tests/test_card_dag.py && just test-file tests/test_cli_workflows.py test_card_dag_contains_only_local_reference_closure && just test-file tests/test_cli_workflows.py test_archived_cards_remain_discoverable_without_active_clutter passes with separate sequence edges for every declared ordering family"
<!-- itree-task-document:v1:end -->
