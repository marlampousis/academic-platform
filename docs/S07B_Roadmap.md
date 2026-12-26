# S07B | Academic data and evidence

26 December 2026 · s07b/data-model-enhancements

## Verified checkpoint

On `137e98a6b14c40b428470e1ced7db9dc5de49563`, `python run_s07_regression.py` passed 728 unit and 168 integration tests (896 total, including all three submission races) with zero failures, errors or skips. SMTP was disabled. The test database `academic_platform_test` matched head `c92df64a710e`. Development reached `c92df64a710e` at `b9048b4`. Both document records were preserved and all 34 table counts matched.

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
- [x] Freeze the evidence version at submission. Later profile changes do not rewrite the snapshot.
- [x] Implement internal lookup of a submitted credential and its exact attached file under a server-supplied role policy. No verification endpoint or decision writes are enabled.
- [ ] Run the four selection tests and four PostgreSQL verification target tests. Run full regression with SMTP disabled. Expect 904 tests if discovery is unchanged.
- [ ] Store verification state, verifier, timestamp and rejection reason. Preserve history on edits or unlinking.
- [ ] Test assigned and unassigned reviewers, cancellation, ownership, direct requests and unchanged data after denial.
- [ ] Pass evidence IDs and verification state into matching. Missing proof should prompt review. Never infer verification from an upload.
- [ ] Rehearse any further schema changes and rerun regression.

## S07B.7 Immutable application snapshots

- [x] S07B.7 Implement read-only draft metadata collection. Include only attached documents and scope credential links to them.
- [x] Pass the five PostgreSQL draft evidence tests and full regression (881 total).
- [x] Add storage for one immutable snapshot per application with ordered binary file copies. No historical backfill.
- [x] Run `python s07b_snapshot_migration.py --upgrade-test`. Both restore rehearsals passed upgrade, downgrade and re-upgrade. The development copy retained two document records. The test upgrade matched 34 table counts.
- [x] Pass all five snapshot storage tests and the full 886-test regression.
- [x] Run `python s07b_snapshot_migration.py --upgrade-development` and confirm development matches head `c92df64a710e`. Retain the private backup.
- [x] Implement one transaction for snapshot, status and in-app notification. Lock the application before validation, attachment edits and draft deletion. Limit uploads to 20 MiB each and submitted evidence to 50 MiB total.
- [x] Validate file-size boundaries, HTTP submission, rollback, duplicate submission and competing lock requests. The corrected candidate workflow and all 893 tests passed.
- [x] Verify duplicate submission and both orderings of attachment removal and submission through commit. All three PostgreSQL races passed.
- [x] Pass 896 tests with zero failures, errors or skips.
- [ ] Bind stored reviewer decisions to the submitted credential and file version.
- [ ] Use frozen evidence for AI matching and prove later edits cannot change earlier evaluations. Flag missing historical snapshots for review.

## Remaining sprint work

- [ ] S07B.8 Version approved requirements with source excerpts, priorities, approver and time. Apply one version consistently across candidates.
- [ ] S07B.9 Link AI runs to evidence and requirement versions, provider, model, prompt version, raw findings and corrections.
- [ ] S07B.10 Verify migration history, backups and regression evidence. Review the diff before merging into feature/langchain-ai-layer.

All active committee members including the secretary score. Verification authority is a separate decision. Leave equal-score policy pending supervisor guidance. Keep the current frontend during S07B.
