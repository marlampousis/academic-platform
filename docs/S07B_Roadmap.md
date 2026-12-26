# S07B | Academic data and evidence

26 December 2026 · s07b/data-model-enhancements

## Verified checkpoint

On fd9c194 the clean isolated run of `python run_s07_regression.py` passed 722 unit and 142 integration tests with zero failures, errors or skips. The six upload tests are included. PostgreSQL database `academic_platform_test` matched revision `a6c53720bfe1` with SMTP disabled.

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
- [x] Implement owner-only list, link and unlink for degrees, publications, research projects and teaching records. Code through 46f7f99 awaits PostgreSQL validation.
- [ ] From backend run `python s07b_evidence_migration.py --upgrade-test`. Require both backup restores and upgrade, downgrade and re-upgrade rehearsals to pass before test upgrade to `b71e309ad264`. Keep development at the prior revision.
- [ ] With email disabled run the four tests in `test_s07b_evidence_links.py` and both regression suites. Expect 868 tests if discovery is unchanged. Record the actual totals and SHA.
- [ ] After success, run the guarded development upgrade and check revision and previous table counts. Retain private backups. Downgrade refuses to discard populated links.
- [ ] Define who may verify evidence and in which application context. Keep a candidate's link separate from a verification decision.
- [ ] Store verification state, verifier, timestamp and rejection reason. Preserve history on edits or unlinking.
- [ ] Test assigned and unassigned reviewers, cancellation, ownership, direct requests and unchanged data after denial.
- [ ] Pass evidence IDs and verification state into matching. Missing proof should prompt review. Never infer verification from an upload.
- [ ] Rehearse any further schema changes and rerun regression.

## Remaining sprint work

- [ ] S07B.7 Freeze submitted credentials and document versions. Prove edits and unlinking cannot change a submitted case or earlier evaluation.
- [ ] S07B.8 Version approved requirements with source excerpts, priorities, approver and time. Apply one version consistently across candidates.
- [ ] S07B.9 Link AI runs to evidence and requirement versions, provider, model, prompt version, raw findings and corrections.
- [ ] S07B.10 Verify migration history, backups and regression evidence. Review the diff before merging into feature/langchain-ai-layer.

All active committee members including the secretary score. Verification authority is a separate decision. Leave equal-score policy pending supervisor guidance. Keep the current frontend during S07B.
