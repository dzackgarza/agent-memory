# Tasks for [OKF index editing](https://github.com/dzackgarza/agent-memory/issues/130)

<!-- itree-task-document:v1:start -->
### Unit 1: T014
Paths: src/agent_memory/okf_index.py, src/agent_memory/operations.py, tests/test_operations_links.py
- [ ] T014 id = "T014"
    order = 0
    prerequisites = []
    requirements = []
    evidence = {"pending":"focused index parser and byte-preservation tests"}
    goals = []
    description = "Add the sole OKF index document owner in src/agent_memory/okf_index.py using markdown-it-py SyntaxTreeNode structural parsing and migrate lookup, append, replace/upsert and remove helpers in src/agent_memory/operations.py"
    acceptance = "just test-file tests/test_operations_links.py passes with all existing link parity tests unweakened and the document owner in use"

### Unit 2: T015
Paths: src/agent_memory/operations.py, src/agent_memory/okf_index.py, tests/test_cli_workflows.py, tests/test_operations_links.py
- [ ] T015 id = "T015"
    order = 1
    prerequisites = ["T014"]
    requirements = []
    evidence = {"pending":"focused consumer and grouped normalization parity"}
    goals = []
    description = "Migrate initialization, transitions, delete, split/promotion and grouped normalization index writers to src/agent_memory/okf_index.py with one parse/write per parent index for structural-preserving updates; add a real normalization boundary parse/write count witness"
    acceptance = "just test-file tests/test_cli_workflows.py test_normalize_refreshes_index_descriptions_in_selected_scope && just test-file tests/test_cli_workflows.py test_normalize_grouped_index_document_parse_and_write_once && just test-file tests/test_cli_workflows.py test_type_update_rejects_missing_index_before_vault_mutation && just test-file tests/test_cli_workflows.py test_normalize_rejects_missing_index_before_vault_mutation && just test-file tests/test_cli_workflows.py test_delete_malformed_note_without_frontmatter && just test-file tests/test_cli_workflows.py test_maintain_split_merge_and_doctor_real_memory_graph passes with one document parse/write per sibling index and unchanged CLI writers"

### Unit 3: T016
Paths: src/agent_memory/operations.py, tests/test_cli_workflows.py
- [ ] T016 id = "T016"
    order = 2
    prerequisites = ["T015"]
    requirements = []
    evidence = {"pending":"focused normalization rollback failure tests"}
    goals = []
    description = "Enclose complete normalize_memories writes in pre-invocation snapshot and failure restoration in src/agent_memory/operations.py preserving unrelated edits and creating no unintended commit; add post-liwe duplicate-alias and scoped-commit failure witnesses"
    acceptance = "just test-file tests/test_cli_workflows.py test_normalize_post_liwe_duplicate_alias_rolls_back_normalization && just test-file tests/test_cli_workflows.py test_normalize_commit_failure_restores_pre_invocation_bytes && just test-file tests/test_cli_workflows.py test_normalize_refreshes_index_descriptions_in_selected_scope && just test-file tests/test_cli_workflows.py test_normalize_rejects_missing_index_before_vault_mutation passes with pre-invocation bytes, absence, preserved unrelated edits and no unintended commit"
<!-- itree-task-document:v1:end -->
