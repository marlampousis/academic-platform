# S07C | Workflow integrity

Branch from `s08/workflow-validation` at `fd67454`. Keep S08 data loading paused. S07B passed 1,000 tests at `e08455a`. Record fresh totals for this branch before merging.

## Policy and client contract

The assigned committee makes the selection. Only SUPER_ADMIN may enter the outcome. Send a nonblank decision_reference (up to 255 characters) alongside decision and optional final_comment on the existing decision PUT. Example for synthetic data only:

```json
{"decision":"SELECTED","decision_reference":"Committee minutes 7/2026, item 4"}
```

The server derives deciding_committee_id from the locked assignment. decided_by and decided_at identify the recording administrator and recording time. A reference records the source of authority. It does not authenticate the minutes or prove a vote took place. Historical results retain null provenance. Downgrade refuses to discard recorded references.

Ranking completion notices are issued once per administrator and assignment, including after retries. Results and in-app notices commit together. SMTP dispatch follows the commit. This does not guarantee delivery after a mail transport failure.

## Local validation from backend

Pause local writers. Keep both database archives and uploads private. Set `$env:EMAIL_ENABLED = "false"`.

- [ ] Verify clean branch and one Alembic head a27e164b850c.
- [ ] Run `python s07c_migration.py --upgrade-test` once from f51ad20ce684. It backs up both databases and rehearses upgrade, downgrade and re-upgrade in temporary copies before upgrading academic_platform_test only. Development stays at f51ad20ce684.
- [ ] Run `python -m unittest discover -s tests/integration -p "test_s07_*.py" -v` and check for denied writes, decision attribution, concurrent retries and rollback.
- [ ] Run `python run_s07_regression.py`. Preserve the output, SHA, database name, revision, totals and skips.
- [ ] Only after a passing regression, run `python s07c_migration.py --upgrade-development`, then `python s07b_final_check.py`. Keep development app stopped until code and database revisions match.
- [ ] Verify any client entering decisions supplies the required reference.
- [ ] Obtain supervisor approval for equal-score ranking and resolution at the vacancy cutoff. Current ranking still gives equal scores distinct positions. Do not select a winner by identifier.
- [ ] Merge only after verification. Recheck S08 test database identity before any kit load.
