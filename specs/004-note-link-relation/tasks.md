# Tasks for [note-link relation](https://github.com/dzackgarza/agent-memory/issues/127)

<!-- itree-task-document:v1:start -->
### Unit 1: T006
Paths: tests/test_iwe_note_link_evaluation.py, specs/004-note-link-relation/research.md
- [ ] T006 id = "T006"
    order = 0
    prerequisites = []
    requirements = []
    evidence = {"pending":"pinned IWE evaluation matrix and recorded owner decision"}
    goals = []
    description = "Add tests/test_iwe_note_link_evaluation.py and record the pinned liwe 0.3.2 evaluation matrix, source evidence, selected owner and exact gap in specs/004-note-link-relation/research.md for key-selected scope, self-read error depth behavior, duplicates, missing targets and lazy traversal"
    acceptance = "just test-file tests/test_iwe_note_link_evaluation.py passes with the pinned IWE evaluation matrix and a recorded owner decision or exact gap in research.md"

### Unit 2: T007
Paths: src/agent_memory/note_links.py, src/agent_memory/iwe.py, src/agent_memory/_iwe.pyi, rust/lib.rs, rust/ops.rs, tests/test_note_links.py, specs/004-note-link-relation/plan.md, specs/004-note-link-relation/research.md
- [ ] T007 id = "T007"
    order = 1
    prerequisites = ["T006"]
    requirements = []
    evidence = {"pending":"selected owner relation and parse-once tests"}
    goals = []
    description = "Implement the evaluation-selected note-link owner: if research.md records IWE equivalence, expose and use upstream adjacency and walk behavior through src/agent_memory/iwe.py, _iwe.pyi and the Rust binding; otherwise implement src/agent_memory/note_links.py only for the recorded gap and update plan/research evidence"
    acceptance = "just test-file tests/test_note_links.py test_note_link_relation_uses_selected_owner && just test-file tests/test_note_links.py test_note_link_incoming_parse_once_and_repeated_parent_uses_inverse passes with the selected owner serving occurrence, adjacency, lazy and parse-once behavior"

### Unit 3: T008
Paths: src/agent_memory/operations.py, src/agent_memory/iwe.py, src/agent_memory/note_links.py, tests/test_note_links.py, tests/test_cli_workflows.py
- [ ] T008 id = "T008"
    order = 2
    prerequisites = ["T007"]
    requirements = []
    evidence = {"pending":"focused CLI parity and parse-once witness"}
    goals = []
    description = "Migrate inspect tree, links and export in src/agent_memory/operations.py to the selected note-link owner, remove repeated full-vault inverse discovery and raw-file reparsing, and preserve export/traversal output parity"
    acceptance = "just test-file tests/test_note_links.py && just test-file tests/test_cli_workflows.py test_inspect_tree_maps_project_memory_hierarchy && just test-file tests/test_cli_workflows.py test_inspect_links_real_vault && just test-file tests/test_cli_workflows.py test_inspect_links_dedupes_reciprocal_index_links && just test-file tests/test_cli_workflows.py test_inspect_links_ignores_links_in_fenced_code_blocks && just test-file tests/test_cli_workflows.py test_inspect_export_profiles_real_vault && just test-file tests/test_cli_workflows.py test_outgoing_link_keys_skips_non_vault_links_and_extracts_vault_links passes with the parse-count/repeated-parent witness and CLI output parity"
<!-- itree-task-document:v1:end -->
