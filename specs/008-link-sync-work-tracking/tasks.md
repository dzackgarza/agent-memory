# Tasks for [link, sync and work tracking](https://github.com/dzackgarza/agent-memory/issues/131)

<!-- itree-task-document:v1:start -->
### Unit 1: T017
Paths: tests/test_iwe_link_parity.py
- [ ] T017 id = "T017"
    order = 0
    prerequisites = []
    requirements = []
    evidence = {"pending":"pinned IWE link behavior fixture matrix"}
    goals = []
    description = "Add tests/test_iwe_link_parity.py covering every claimed local link-rewrite and section-index behavior through the actual pinned IWE binding for rename, extract, inline, delete and normalize"
    acceptance = "just test-file tests/test_iwe_link_parity.py passes and records each passing behavior or confirmed upstream gap"

### Unit 2: T018
Paths: src/agent_memory/operations.py, src/agent_memory/iwe.py, rust/ops.rs, tests/test_iwe_link_parity.py, tests/test_operations_links.py, tests/test_cli_workflows.py
- [ ] T018 id = "T018"
    order = 1
    prerequisites = ["T017"]
    requirements = []
    evidence = {"pending":"focused link parity tests and removed duplicate helpers"}
    goals = []
    description = "Remove duplicate local link rewriting and section-index maintenance in src/agent_memory/operations.py where pinned IWE passes, retaining at most a thin fixture-backed adapter for confirmed gaps in the existing IWE binding path and preserving established note link behavior"
    acceptance = "just test-file tests/test_iwe_link_parity.py && just test-file tests/test_operations_links.py && just test-file tests/test_cli_workflows.py test_project_memory_update_rewrites_inbound_wikilinks_on_key_change && just test-file tests/test_cli_workflows.py test_delete_requires_backlink_disposition_and_can_repoint_inbound_links && just test-file tests/test_cli_workflows.py test_maintain_split_rewrites_section_fragment_backlinks && just test-file tests/test_cli_workflows.py test_maintain_merge_repoints_inbound_reference_wikilinks passes with duplicate rewriters removed and confirmed gap adapters preserved"

### Unit 3: T019
Paths: tests/test_sync_contract.py
- [ ] T019 id = "T019"
    order = 2
    prerequisites = []
    requirements = []
    evidence = {"pending":"real Git manual-edit and conflict handoff fixtures"}
    goals = []
    description = "Add tests/test_sync_contract.py using temporary vaults and bare remotes to verify issue #6 manual-edit publication, same-line two-clone conflict preservation and handoff, continued main sync, status/doctor facts and missing credential diagnostics"
    acceptance = "just test-file tests/test_sync_contract.py passes with the #6 manual-edit publication, conflict handoff and continued main sync fixtures"

### Unit 4: T020
Paths: src/agent_memory/operations.py, tests/test_sync_contract.py, tests/test_cli_workflows.py
- [ ] T020 id = "T020"
    order = 3
    prerequisites = ["T019"]
    requirements = []
    evidence = {"pending":"replacement sync adapter contract tests"}
    goals = []
    description = "Replace the redundant synchronization engine and systemd renderer ownership with a standard tool or service plus the smallest adapter in src/agent_memory/operations.py while preserving sync CLI and doctor status contracts"
    acceptance = "just test-file tests/test_sync_contract.py && just test-file tests/test_cli_workflows.py test_sync_run_commits_and_pushes_vault_worktree_changes && just test-file tests/test_cli_workflows.py test_sync_run_pushes_conflict_branch_and_restores_main_when_rebase_conflicts && just test-file tests/test_cli_workflows.py test_sync_install_status_and_remove_systemd_timer_from_unbound_directory && just test-file tests/test_cli_workflows.py test_doctor_reports_sync_auto_status_after_systemd_install passes without the timer-only autostash push recipe and with continued main-branch synchronization"

### Unit 5: T021
Paths: specs/008-link-sync-work-tracking/research.md
- [ ] T021 id = "T021"
    order = 4
    prerequisites = []
    requirements = []
    evidence = {"pending":"verified caller and moved-record inventory"}
    goals = []
    description = "Record the read-only inventory of actual callers and open moved records for card/queue/plan work tracking with concrete file/record evidence and verify obligation transfer in specs/008-link-sync-work-tracking/research.md without deleting the portable Markdown vault or unported capabilities"
    acceptance = "grep -q 'Caller inventory' specs/008-link-sync-work-tracking/research.md && grep -q 'Moved-record inventory' specs/008-link-sync-work-tracking/research.md && grep -q 'Transfer verification' specs/008-link-sync-work-tracking/research.md && test -s specs/008-link-sync-work-tracking/research.md && just test-file tests/test_card_system.py passes with all unported card work tracking preserved and evidence-backed inventory sections recorded"
<!-- itree-task-document:v1:end -->
