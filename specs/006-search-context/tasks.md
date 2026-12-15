# Tasks for [search context](https://github.com/dzackgarza/agent-memory/issues/129)

<!-- itree-task-document:v1:start -->
### Unit 1: T011
Paths: src/agent_memory/search_context.py, src/agent_memory/operations.py, tests/test_search_context.py, tests/test_cli_workflows.py
- [ ] T011 id = "T011"
    order = 0
    prerequisites = []
    requirements = []
    evidence = {"pending":"focused classification and archive boundary tests"}
    goals = []
    description = "Extract raw document acquisition from note admission and add one invocation-local search context with memoized per-path classification in src/agent_memory/search_context.py; add the bad-tags archived note real-ripgrep fixture"
    acceptance = "just test-file tests/test_search_context.py && just test-file tests/test_cli_workflows.py test_search_returns_good_records_and_malformed_note_findings && just test-file tests/test_cli_workflows.py test_search_bad_tags_archived_note_classified_permissively && just test-file tests/test_cli_workflows.py test_archived_cards_remain_discoverable_without_active_clutter passes with the bad-tags archived note specimen through aggregate and standalone real search"

### Unit 2: T012
Paths: src/agent_memory/search_context.py, src/agent_memory/operations.py, tests/test_search_context.py, tests/test_cli_workflows.py
- [ ] T012 id = "T012"
    order = 1
    prerequisites = ["T011"]
    requirements = []
    evidence = {"pending":"focused search mode and identity parity"}
    goals = []
    description = "Migrate key, metadata, exact, fuzzy and ranked producers in src/agent_memory/operations.py and src/agent_memory/search_context.py to typed hits and one output projection while preserving mode selection, real-engine roots and identity semantics"
    acceptance = "just test-file tests/test_search_context.py && just test-file tests/test_cli_workflows.py test_search_keys_uses_scoped_title_key_matches && just test-file tests/test_cli_workflows.py test_search_content_ranked_uses_scope_roots && just test-file tests/test_cli_workflows.py test_search_content_fuzzy_uses_scope_roots && just test-file tests/test_cli_workflows.py test_search_metadata_filters_real_frontmatter && just test-file tests/test_cli_workflows.py test_search_defaults_to_both_scopes passes with the ranked file/path collision and nonstring path wire cases and real rg/zk/Probe modes"

### Unit 3: T013
Paths: src/agent_memory/search_context.py, src/agent_memory/operations.py, tests/test_search_context.py, tests/test_cli_workflows.py
- [ ] T013 id = "T013"
    order = 2
    prerequisites = ["T012"]
    requirements = []
    evidence = {"pending":"focused Probe decoder and real-engine parity"}
    goals = []
    description = "Replace repeated Probe JSON validation and merge helpers with one typed response decoder preserving opaque fields, skipped_files null semantics, score ordering and result caps while retaining real-engine integration coverage"
    acceptance = "just test-file tests/test_search_context.py && just test-file tests/test_cli_workflows.py test_merge_probe_payloads_treats_absent_skipped_files_as_no_skips && just test-file tests/test_cli_workflows.py test_merge_probe_payloads_rejects_null_skipped_files && just test-file tests/test_cli_workflows.py test_ranked_results_payload_is_stable_when_probe_adds_a_phantom && just test-file tests/test_cli_workflows.py test_search_content_without_mode_runs_the_ranked_search passes with Probe extra-field, missing/null skipped_files, phantom and real ranked parity cases"
<!-- itree-task-document:v1:end -->
