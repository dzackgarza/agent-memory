# Contribution lessons

Each policy records a class of mistake. An identifier does not change after it is
assigned. Add a policy when a defect shows a new class.

The other rules of this repository are in [AGENTS.md](AGENTS.md), [README.md](README.md), the [constitution](.specify/memory/constitution.md).

## SYNC — Concurrent vault edits

### SYNC001 — Preserve edits made during Git operations

An editor can save while Git fetches or pushes. A hard reset after a
conflict push can erase that save. Only abort a rebase stopped on
unmerged entries. Preserve later changes when restoring the main branch.
Report the published commit and the current working tree state separately.
Exercise both with real Git repositories in `tests/test_sync_contract.py`.

### SYNC002 — Isolate CLI state in tests

A temporary clone still shares the user's sync status file by default.
Give each CLI test its own `XDG_STATE_HOME`. Check the saved success and
conflict records inside that directory.

A policy has a category, a stable identifier, a bad contribution and its good replacement:

```text
## TEST: tests

### TEST001: assert the observable result of the user action

- Bad: set an internal completion flag and assert that it is set.
- Good: perform the user action and assert the resulting observable output.
```
