# S07B | Academic data and evidence

27 December 2026 · s07b/data-model-enhancements

## Verified checkpoint

On `e08455a0e5d716dac13387c19df75d374d1907a6`, `python run_s07_regression.py` passed 771 unit and 229 integration tests (1,000 total) with zero failures, errors or skips. SMTP was disabled. Both local databases matched head `f51ad20ce684`.

## Completed work

- [x] S07B.1 Validate existing academic and registration fields.
- [x] S07B.2 Add account status and activity timestamps.
- [x] S07B.3 Support owner edits, degree status and optional thesis data. Revisit grades, scales and ECTS only if an approved criterion requires them.
- [x] S07B.4 Add publication metadata and duplicate safeguards.
- [x] S07B.5 Validate research and teaching records and handle overlapping experience.

## S07B.6 Supporting documents (complete)

- [x] Inspect upload and attachment handling.
- [x] Support active document types, CV compatibility, DOCX and failed upload cleanup.
- [x] Pass six focused upload tests and both regression suites.
- [x] Implement owner-only list, link and unlink for degrees, publications, research projects and teaching records.
- [x] Run `python s07b_evidence_migration.py --upgrade-test`. Both restore and migration rehearsals passed. The test upgrade matched all 33 table counts.
- [x] Pass all four tests in `test_s07b_evidence_links.py` and the full 868-test regression.
- [x] Run `python s07b_evidence_migration.py --upgrade-development` and check revision and previous table counts. Retain private backups. Downgrade refuses to discard populated links.
- [x] Validate decision input and reject client-supplied identity and audit metadata. Add a role-configurable assignment check without enabling writes.
- [x] Verify the four decision tests and four PostgreSQL access tests in the full isolated regression.
- [x] All active assigned reviewers (chair, member and secretary) may verify submitted evidence during evaluation. Each records an individual finding.
- [x] Freeze the evidence version at submission. Later profile changes do not rewrite the snapshot.
- [x] Implement internal lookup of a submitted credential and its exact attached file under a server-supplied role policy.
- [x] Pass four selection tests, four PostgreSQL verification target tests and the 904-test regression.
- [x] Implement versioned findings, reviewer identity, committee role, time and rejection reasons. Corrections append a new version. No automatic committee verdict.
- [x] Add endpoints for a reviewer's own history, the submitted file and a new decision. Use expected_version=0 initially and the latest returned version for corrections.
- [x] Rehearse both migrations and upgrade the test database with `python s07b_review_migration.py --upgrade-test`.
- [x] Pass all seven review API tests and the 911-test regression. Verify independent findings, assigned and unassigned access, cancellation, stale versions, immutable history and submitted files.
- [x] Run `python s07b_review_migration.py --upgrade-development` from backend. Confirm the document count, table counts and Alembic revision `d3e870ba426f`. Keep the backup.
- [x] Implement internal per-link summaries from the latest finding per active eligible reviewer. Disagreement takes precedence over incomplete review. Keep committee findings separate from candidate-facing prompts.
- [x] Pass six matching input tests, four PostgreSQL tests and the isolated 921-test regression.
- [x] Implement committee assessment summaries with frozen record IDs and document IDs. Include findings from all active assigned roles. Keep AI draft generation restricted to chairs and members under the existing access rules.
- [x] Save the eligible membership IDs and latest review IDs and versions in the assessment audit. Only send the document-level summaries to the model.
- [x] Pass four summary tests, three PostgreSQL committee input tests and all 934 regression tests.
- [x] Pass all five tests in `test_s07b_committee_inputs.py`. The two new checks compare candidate matching prompts and saved reports before and after private findings, and verify denial of review history access.
- [x] Pass all 966 tests with `python run_s07_regression.py` and SMTP disabled. No new schema change.
- [x] Run the scripted pilot and the live case at `fa9a998` with `gemini-3.5-flash-lite` on 2026-12-27 at 00:31:34 UTC. The live assessment cited project 31, identified document 41's unresolved conflict and left resolution to the committee. It gave no score, rank or eligibility decision.
- [x] Record a quality issue. The only weakness was "Document verification for the listed research project has returned a conflicting status, indicating unresolved discrepancies that require human review." This describes disagreement about evidence. The synthetic record establishes no separate shortcoming.
- [x] Clarify the assessment prompt and add fixture-specific checks for an empty weaknesses list, an uncertainty explanation and the project citation. Keep these checks separate from general production validation.
- [x] Pass all four offline pilot unit tests and the 970-test regression at `6017c4d`.
- [x] Pass the revised offline example and live Gemini pilot at `cb298a2` on 27 December 2026 at 00:44:28 UTC. See [both responses and the manual review](S07B_Disputed_Evidence.md).
- [x] Verify that project 31 remained disputed, the draft left resolution to humans, and missing dates and description were kept separate from weaknesses. No score, invented evidence or eligibility decision appeared.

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
- [x] Validate binding to the submitted credential and file version in PostgreSQL.
- [x] Implement frozen academic inputs for new matching requests after submission. Keep live draft previews and return 409 if submitted evidence is unavailable.
- [x] Verify frozen matching inputs in PostgreSQL. Preserve original course IDs and overlapping research durations after later edits.
- [x] Implement per-report copies of cited academic records for new API-generated matching drafts and submitted matches. Older reports without copies retain the CURRENT_DATABASE_RECORDS source label.
- [x] Pass four citation unit tests, two PostgreSQL citation history tests and all 927 regression tests. S07B.7 complete for new reports.

## Final sprint milestones

### S07B.8 Shared position requirements (complete)

- [x] Confirm that only SUPER_ADMIN may approve requirements. Committee scoring and evidence review permissions remain unchanged.
- [x] Prepare a detached version payload and validate position identity, source text, priorities and duplicates. Eleven focused tests passed locally.
- [x] Pass all 945 regression tests.
- [x] Add storage for immutable source and requirement versions, active SUPER_ADMIN reference and database timestamp. Seven tests and the migration cycle passed against a minimal PostgreSQL fixture.
- [x] Run `python s07b_requirement_migration.py --upgrade-test`. Both restored archives passed upgrade, downgrade and re-upgrade. The development copy retained all 11 positions. All 36 table counts matched after upgrade. The test database reached `e4a712bc5930` and passed all seven focused tests and the 952-test regression.
- [x] Back up, rehearse and upgrade development with `python s07b_requirement_migration.py --upgrade-development`.
- [x] Add SUPER_ADMIN extraction, approval and latest-version routes. Approval compares the submitted source and expected version under a position lock. A temporary PostgreSQL run with mocked auth and extraction passed eight tests. Two simultaneous writes returned 201 and 409.
- [x] Verify all eight approval API tests and both regression suites (960 passed).
- [x] Add an independent-session approval race test and an exact-version reader for the original advert and criteria. Eleven storage and concurrency tests passed with a minimal PostgreSQL fixture.
- [x] Verify all 19 requirement integration tests and both suites (964 passed).
- [x] Confirm that draft previews may change until the first submitted application match. A position represents one round. Locking applies to subsequent matches and previews.
- [x] Add lock storage and a transactional selection helper. The migration cycle and 16 focused tests passed on a minimal PostgreSQL fixture. Existing reports do not create retroactive locks.
- [x] Run `python s07b_lock_migration.py --upgrade-test`. Both archive rehearsals passed. The restored development copy preserved 11 positions and matched all 37 table counts after upgrade. All 24 focused tests and the 975-test regression passed.
- [x] Run `python s07b_lock_migration.py --upgrade-development` and confirm the persisted position count, table counts and Alembic head.
- [x] Connect the route and test both orderings of simultaneous approvals and matches with isolated PostgreSQL sessions.

For a position, POST `/positions/{position_id}/requirements/extract` to obtain a draft. Review and edit only `position_requirements`, then POST the complete review body to `/positions/{position_id}/requirements/approve`. A 409 requires a fresh review. GET `/positions/{position_id}/requirements/latest` reads the most recent approval. Extraction does not persist a draft. Candidate matching reads the approved advert and criteria. Draft previews follow newer approvals until the first submitted match. Once the submitted inputs validate, the lock commits before the provider call and survives a provider outage. Missing evidence rolls back a staged lock. New matching artifacts record the approval ID, position ID and version.

- [x] Pass 20 matching router tests, 31 requirement tests and the 982-test regression. Both candidate and approval race scenarios passed.

### S07B.9 AI traceability (complete)

- [x] Record the run ID, configured provider and model, matching prompt version, approval reference and evidence source inside new candidate matching artifacts. Submitted matches reference the immutable application snapshot and capture time. Draft previews retain cited evidence only.
- [x] Validate new traces against the run and original approval on retrieval. Check submitted snapshot time and locked version. Preserve legacy reports without inventing metadata.
- [x] Verify all 10 matching integration tests and both suites (987 passed).
- [x] Add an internal assessment trace to new API-generated committee drafts. Record run, provider, model, prompt version, matching artifact and run, known approval ID and original feedback event IDs. Exclude known draft previews. Label sources without citations LEGACY_UNKNOWN.
- [x] Verify committee provenance after a corrected finding, including the original draft and verification versions. All 993 tests passed.
- [x] Harden edit replay against invalid JSON identity types. All 12 replay tests passed locally.
- [x] Pass 12 reconstruction tests, eight committee input integration tests and 1,000 regression tests. Verify two edits, stale edit rejection, private history restrictions and unchanged original content after changes to the degree, advert and reviewer finding.

### S07B.10 Final checks (complete)

- [x] Compare feature/langchain-ai-layer at f4f9129 to 5dd4840. The sprint was 227 commits ahead and zero behind with 143 changed files. All 141 changed Python files compiled and the static scan found no duplicate definitions in the same scope.
- [x] Remove a repeated evidence validation block. Both supported and partially supported findings still require references.
- [x] Exercise the final checker against synthetic PostgreSQL databases with the eight S07B migrations. Rehearse both archives and verify detection of a disabled trigger.
- [x] Run `python s07b_final_check.py --backup`. Both archives restored successfully. Each database passed checks for 37 tables, 125 valid indexes, eight monitored triggers and constraints.
- [x] Verify the external uploads separately. Both document paths resolve and both backup copies match their respective originals by SHA-256. The two records have identical file content and distinct workflow statuses. Preserve both records. Git ignores the upload directory.
- [x] Complete the final regression recorded above with SMTP disabled.
- [x] Fast-forward `feature/langchain-ai-layer` from `f4f9129` to `e08455a` (230 commits). Local and remote matched with a clean working tree. The merge left main unchanged.

Follow-up: configure a stable upload root independent of the server working directory. Until then start the backend from the backend directory and back up external uploads separately from PostgreSQL.

All active committee members including the secretary score. All three roles can also verify evidence independently. Leave equal-score policy pending supervisor guidance. Keep the current frontend during S07B.
