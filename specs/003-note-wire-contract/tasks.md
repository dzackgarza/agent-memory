# Tasks for [note wire contract](https://github.com/dzackgarza/agent-memory/issues/126)

<!-- itree-task-document:v1:start -->
### Unit 1: T004
Paths: src/agent_memory/models.py, tests/test_okf_reconciliation.py
- [ ] T004 id = "T004"
    order = 0
    prerequisites = []
    requirements = []
    evidence = {"pending":"focused model and reconciliation tests"}
    goals = []
    description = "Make the existing Pydantic note model family declare canonical fields, strict fixed-false validation and one inherited JSON-compatible serializer in src/agent_memory/models.py"
    acceptance = "just test-file tests/test_okf_reconciliation.py passes with canonical model serialization and strict false validation cases"

### Unit 2: T005
Paths: src/agent_memory/operations.py, tests/test_okf_reconciliation.py, tests/test_cli_workflows.py
- [ ] T005 id = "T005"
    order = 1
    prerequisites = ["T004"]
    requirements = []
    evidence = {"pending":"focused CLI and reconciliation parity"}
    goals = []
    description = "Replace repeated canonical validation, construction and YAML mapping helpers in src/agent_memory/operations.py with model-driven variant selection, shared construction and one generic adapter while retaining legacy reconciliation and permissive reads"
    acceptance = "just test-file tests/test_okf_reconciliation.py && just test-file tests/test_cli_workflows.py test_type_only_update_preserves_legacy_plan_metadata_and_indexes && just test-file tests/test_cli_workflows.py test_title_and_content_update_preserve_authoring_timestamp && just test-file tests/test_cli_workflows.py test_update_restores_explicit_historical_metadata passes with both primary/embedded promotable order cases, ordinary canonical integer rejection and legacy CLI metadata preservation"
<!-- itree-task-document:v1:end -->
