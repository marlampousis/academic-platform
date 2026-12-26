# S07B | Academic data and evidence

26 December 2026 · s07b/data-model-enhancements

## Verified checkpoint

On `065825490e9bed376b6878261b09c1bed55575a4` the clean isolated run of `python run_s07_regression.py` passed 726 unit and 155 integration tests (881 total) with zero failures, errors or skips. The five focused draft-evidence tests are included. PostgreSQL database `academic_platform_test` matched revision `b71e309ad264` with SMTP disabled. Development reached `b71e309ad264` at commit `4322198`. Both document records were preserved and all 33 table counts matched.

## Completed work

- [x] S07B.1 Validate existing academic and registration fields.
- [x] S07B.2 Add account status and activity timestamps.
- [x] S07B.3 Support owner edits, degree status and optional thesis data. Revisit grades, scales and ECTS only if an approved criterion requires them.
- [x] S07B.4 Add publication metadata and duplicate safeguards.
- [x] S07B.5 Validate research and teaching records and handle overlapping experience.

## S07B.6 Supporting documents

- [x] Inspect upload and attachment handling.
- [x] Support active document types, CV compatibility, DOCX and failed upload cleanup.
- [x] Pass six focused upload tests and both regression suites.
- [x] Implement owner-only list, link and unlink for degrees, publications, research projects and teaching records.
- [x] Run `python s07b_evidence_migration.py --upgrade-test`. Both restore and migration rehearsals passed. The test upgrade matched all 33 table counts.
- [x] Pass all four tests in `test_s07b_evidence_links.py` and the full 868-test regression.
- [x] Run `python s07b_evidence_migration.py --upgrade-development` and check revision and previous table counts. Retain private backups. Downgrade refuses to discard populated links.
- [x] Validate decision input and reject client-supplied identity and audit metadata. Add a role-configurable assignment check without enabling writes.
- [x] Verify the four decision tests and four PostgreSQL access tests in the full isolated regression.
- [ ] Define who may verify evidence and in which application context. Keep a candidate's link separate from a verification decision.
- [ ] Freeze the evidence version at submission before enabling writes. Coordinate with S07B.7 so a profile edit cannot silently change the record under review.
- [ ] Store verification state, verifier, timestamp and rejection reason. Preserve history on edits or unlinking.
- [ ] Test assigned and unassigned reviewers, cancellation, ownership, direct requests and unchanged data after denial.
- [ ] Pass evidence IDs and verification state into matching. Missing proof should prompt review. Never infer verification from an upload.
- [ ] Rehearse any further schema changes and rerun regression.

## Remaining sprint work

- [x] S07B.7 Implement read-only draft metadata collection. Include only attached documents and scope credential links to them.
- [x] Pass the five PostgreSQL draft evidence tests and full regression (881 total).
- [x] Add storage for one immutable snapshot per application with ordered binary file copies. No historical backfill. The public submission handler is still unchanged.
- [ ] Run `python s07b_snapshot_migration.py --upgrade-test` from backend. Confirm rehearsal and test revision `c92df64a710e` with development still at `b71e309ad264`.
- [ ] Run the five tests in `test_s07b_snapshot_storage.py` and full regression with SMTP disabled. Expect 886 tests if discovery is unchanged.
- [ ] After validation, upgrade development. Connect storage to submission in one transaction, coordinate attachment edits, bound file sizes and test concurrent requests.
- [ ] S07B.7 Freeze submitted credentials and document versions. Prove edits and unlinking cannot change a submitted case or earlier evaluation.
- [ ] S07B.8 Version approved requirements with source excerpts, priorities, approver and time. Apply one version consistently across candidates.
- [ ] S07B.9 Link AI runs to evidence and requirement versions, provider, model, prompt version, raw findings and corrections.
- [ ] S07B.10 Verify migration history, backups and regression evidence. Review the diff before merging into feature/langchain-ai-layer.

All active committee members including the secretary score. Verification authority is a separate decision. Leave equal-score policy pending supervisor guidance. Keep the current frontend during S07B.
