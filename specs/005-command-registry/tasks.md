# Tasks for [command registry](https://github.com/dzackgarza/agent-memory/issues/128)

<!-- itree-task-document:v1:start -->
### Unit 1: T009
Paths: src/agent_memory/cli.py, src/agent_memory/operations.py, tests/test_cli_workflows.py
- [ ] T009 id = "T009"
    order = 0
    prerequisites = []
    requirements = []
    evidence = {"pending":"focused CLI schema, help, collision and startup parity"}
    goals = []
    description = "Consolidate command registration onto Cyclopts in src/agent_memory/cli.py and derive static membership and inspect-schema command lists from the same registration path without a second name registry; add focused collision-bearing domain schema and help/validation cases"
    acceptance = "just test-file tests/test_cli_workflows.py test_inspect_schema_advertises_plan_progress_command && just test-file tests/test_cli_workflows.py test_inspect_schema_operation_uses_explicit_cwd_for_project_schema && just test-file tests/test_cli_workflows.py test_inspect_schema_collision_domain_schema_vs_cli && just test-file tests/test_cli_workflows.py test_inspect_schema_advertises_configured_global_vault_card_types_when_unbound && just test-file tests/test_cli_workflows.py test_inspect_schema_advertises_packaged_defaults_when_no_vault_initialized && just test-file tests/test_cli_workflows.py test_generated_plan_add_help_uses_project_plan_card_schema && just test-file tests/test_cli_workflows.py test_root_list_global_memory_type_does_not_require_project_card_schema && just test-file tests/test_cli_workflows.py test_cli_misuse_diagnostics passes with generated command help and schema advertisement parity"

### Unit 2: T010
Paths: src/agent_memory/operations.py, src/agent_memory/cards/storage.py, tests/test_cli_workflows.py, tests/test_card_storage.py
- [ ] T010 id = "T010"
    order = 1
    prerequisites = ["T009"]
    requirements = []
    evidence = {"pending":"focused card add and rollback tests"}
    goals = []
    description = "Share one card-create, path-scoped commit and rollback operation in src/agent_memory/operations.py and preserve pre-existing empty directories using created-directory provenance from src/agent_memory/cards/storage.py; add forced commit-failure cases for project card add, generated type add and queue add"
    acceptance = "just test-file tests/test_card_storage.py && just test-file tests/test_cli_workflows.py test_card_add_persists_status_set_defaults_and_explicit_statuses && just test-file tests/test_cli_workflows.py test_queue_add_and_list_round_trip_across_projects && just test-file tests/test_cli_workflows.py test_card_add_commit_failure_preserves_preexisting_empty_directories && just test-file tests/test_cli_workflows.py test_queue_add_commit_failure_preserves_preexisting_empty_directories passes with all add routes using one create-commit-rollback boundary"
<!-- itree-task-document:v1:end -->
