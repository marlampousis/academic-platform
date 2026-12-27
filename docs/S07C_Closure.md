# S07C | Workflow integrity

Branch from `s08/workflow-validation` at `fd67454`. Keep S08 data loading paused. S07B passed 1,000 tests at `e08455a`. The following checkpoint is based on the local Windows run on 27 December 2026.

## Streamlit regression checkpoint

On 27 December 2026, the clean checkout of `48583cdbfd4fe7b656f79ea7057f25ff3684abfa` passed `python -m unittest discover -s tests -p "test_s07c_committee_decision.py" -v` (5/5). The full `python run_s07_regression.py` run included those tests. SMTP was disabled and `academic_platform_test` matched the single head `a27e164b850c`.

| Suite | Run | Failures | Errors | Skips |
| --- | ---: | ---: | ---: | ---: |
| Unit | 776 | 0 | 0 | 0 |
| PostgreSQL integration | 234 | 0 | 0 | 0 |
| Total | 1,010 | 0 | 0 | 0 |

The live synthetic decision demonstration and supervisor-approved handling of ties remain open.

## Earlier backend checkpoint

Tested commit `ef5a805ec85daf5be56362409c22e734410ef5e8` on a clean checkout. Both restore rehearsals passed upgrade, downgrade and re-upgrade with 37 matching table counts. The development copy retained all five evaluation results. The initial run upgraded only `academic_platform_test`. The follow-up development upgrade at `e09de4a` preserved all five results. Both databases and restored archives passed at `a27e164b850c` with 37 tables, 125 valid indexes, eight monitored triggers and passing constraint checks.

All 19 focused tests passed. These cases are included in the following regression totals. SMTP was disabled.

| Suite | Run | Failures | Errors | Skips |
| --- | ---: | ---: | ---: | ---: |
| Unit | 771 | 0 | 0 | 0 |
| PostgreSQL integration | 234 | 0 | 0 | 0 |
| Total | 1,005 | 0 | 0 | 0 |

## Policy and client contract

The assigned committee makes the selection. Only SUPER_ADMIN may enter the outcome. Send a nonblank decision_reference (up to 255 characters) alongside decision and optional final_comment on the existing decision PUT. Example for synthetic data only:

```json
{"decision":"SELECTED","decision_reference":"Committee minutes 7/2026, item 4"}
```

The server derives deciding_committee_id from the locked assignment. decided_by and decided_at identify the recording administrator and recording time. A reference records the source of authority. It does not authenticate the minutes or prove a vote took place. Historical results retain null provenance. Downgrade refuses to discard recorded references.

Ranking completion notices are issued once per administrator and assignment, including after retries. Results and in-app notices commit together. SMTP dispatch follows the commit. This does not guarantee delivery after a mail transport failure.

## Local validation from backend

Pause local writers. Keep both database archives and uploads private. Set `$env:EMAIL_ENABLED = "false"`.

- [x] Verify clean branch and one Alembic head a27e164b850c.
- [x] Run `python s07c_migration.py --upgrade-test` once from f51ad20ce684. It backs up both databases and rehearses upgrade, downgrade and re-upgrade in temporary copies before upgrading academic_platform_test only. Development stays at f51ad20ce684.
- [x] Run `python -m unittest discover -s tests/integration -p "test_s07_*.py" -v` and check for denied writes, decision attribution, concurrent retries and rollback.
- [x] Run `python run_s07_regression.py`. Preserve the output, SHA, database name, revision, totals and skips.
- [x] Run `python s07c_migration.py --upgrade-development` and `python s07b_final_check.py --backup`. Both restore rehearsals and the single Alembic head check passed.
- [x] Update the Streamlit administrator form. Five isolated tests using mocked Streamlit and HTTP passed, including validation against the real Pydantic decision schema.
- [x] Run the complete regression on the updated client revision. All 1,010 tests passed.
- [ ] During the isolated demo, confirm blank-reference rejection and a successful synthetic committee entry through the live UI. Never record a development decision for a smoke test.
- [ ] Obtain supervisor approval for equal-score ranking and resolution at the vacancy cutoff. Current ranking still gives equal scores distinct positions. Do not select a winner by identifier.
- [ ] Merge only after verification. Recheck S08 test database identity before any kit load.
