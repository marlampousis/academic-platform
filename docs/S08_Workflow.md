# S08 | Candidate and committee journeys

S07C was fast-forwarded into S08 at 7d5a7ba. The previous regression passed 1,010 tests. Two acceptance items remain open. Demonstrate the Streamlit decision form on synthetic records and obtain supervisor guidance on genuine ties and the last vacancy.

## Data preparation

The local preflight found the four roles in academic_platform_test but no users, active administrator, reference rows or applications. Preserve the regression database. Use a separate local academic_platform_s08 database created from the empty migrated test template. Do not copy development records. Never run schema.sql against PostgreSQL.

From backend, close test database sessions, set `$env:EMAIL_ENABLED = "false"`, then run:

```powershell
python s08_demo.py
python -m unittest discover -s tests -p "test_s08_demo.py" -v
python s08_demo.py --check
```

If all pass and the demo does not exist, run `python s08_demo.py --create`. The local PostgreSQL role needs database creation and template privileges. Enter three different disposable passwords (12 characters minimum, 72 UTF-8 bytes maximum). Each role shares a password only for this isolated local exercise. Keep passwords private. Never expose the demo server. No .env file is edited.

Database creation is separate from the seed transaction. An interrupted or failed transaction can leave an empty database. After diagnosing the error, use --resume-empty only for that empty S08 copy. There is no overwrite or drop option. The default application still points at development. Do not enter demo credentials or record decisions there.

## Local launch after successful creation

The Windows run at 64c1f36 committed 29 synthetic accounts in academic_platform_s08. Never repeat creation or import the ZIP into development. The reference seed produced 388 departments. Its 389 input rows include two Aristotle University departments of Physical Education and Sport Science in different cities with the same Greek name. The current seeder matches on institution and Greek name. Do not rely on that pair for city-specific tests.

Run from backend with the project's virtual environment in both terminals. In terminal A, run `python s08_launch.py check`, then `python s08_launch.py api`. Leave the API running. In terminal B run `python s08_launch.py logins`. This calls /auth/login and /users/me for each demo account and updates its last-login time. Use the existing three role passwords privately. Then run `python s08_launch.py ui` and open http://127.0.0.1:8508. Verify the S08 banner before logging in.

The demo API uses http://127.0.0.1:8008/s08, an ephemeral signing key and a dedicated AcademicPlatform_S08/uploads directory under the user's home. Sessions expire on API restart. Email is off. Keep the exercise synthetic. Use the ordinary login flow only on the demo UI. Ctrl+C stops each process. No changes to the project's .env files are needed.

## Acceptance checks

- [x] Adapt the companion kit and compare the offline cohort with the source. Degree completion and publication status are synthetic declarations, not evidence findings.
- [x] Verify 24 profiles, 18 degrees, 57 publications, 45 teaching rows, 12 projects and 29 login-handler checks on PostgreSQL. Accounts are thesis.c01 through thesis.c24, thesis.r01 through thesis.r04, and thesis.admin, all at example.org.
- [x] Launch the isolated API and UI. HTTP role checks passed for all 29 accounts including the four reviewers. The synthetic administrator dashboard opened.
- [x] Create the three positions through the synthetic administrator. Local IDs from the creation responses were Machine Learning 4785 (C01–08), Financial Economics 4786 (C09–16) and Digital Humanities 4787 (C17–24). IDs vary by database.
- [x] In S08 Documents, preview all three positions and confirm the proposed upload rules. Each POST commits independently. Refresh after an interruption and save only missing rules. Check all 18 on reload. CV, PhD Degree and Publication List are mandatory for this scenario. Teaching Certificate, Research Statement and Other Document are optional. A missing required attachment must block submission. Keep incomplete cases as drafts and run offline comparisons separately. Never manufacture proof to force a submission. Document presence alone does not establish a qualification.
- [x] C01 draft 7719 for position 4785 failed validation without CV, doctorate and publication list. Validation passed with five attachments.
- [x] C01 dashboard confirmed nine saved links. Expect one degree, four publications, three teaching records and one research project. CV remains attached only. The preview checks record values, filenames, types and attachment IDs. Only the guided upload checks file bytes. Review before saving. Do not rerun the standalone Test Kit seed.
- [x] At 085bc8b, 27 focused tests and the candidate workflow integration test passed locally. C01 application 7719 for 4785 was submitted. The read-only check confirmed five original PDFs, nine academic records, nine links and the DRAFT to SUBMITTED event attributed to C01.
- [x] At d8c19b2 the extended candidate workflow passed in academic_platform_test. The specialization and PhD year changed while the submitted JSON stayed unchanged. All 27 focused tests passed and the C01 read-only check passed again.
- [x] C04 draft 7720 on 4785 shows four attachments and six credential links. No PhD file is supplied.
- [x] C04 validation listed only PhD Degree as missing and blocked submission. The separate integration test confirmed HTTP 400, preserved draft and no snapshot or status event. Keep 7720 in draft.
- [x] S08.2.9 passed through the HTTP integration test on academic_platform_test, including duplicate rejection, candidate login, Greek text, academic edits and account rollback.
- [x] S08.2 closed at 0fe9dd85c9b73e7bf25464df14f1f3fe964740e6. Local python run_s07_regression.py at a27e164b850c with SMTP disabled passed 803 non-integration and 235 integration tests, 1,038 total. Zero failures, errors or skips. Working tree clean.
- [x] S08.3 offline PDF text check from backend with python s08_cv_preflight.py "$HOME\\Downloads\\S08_Evidence.zip". Check C01, C04, C07 and C08. This does not measure AI extraction accuracy.
- [ ] Assign R01 chair, R02 member, R03 secretary and keep R04 unassigned.
- [ ] Verify Greek and English AI extraction, missing information, correction, duplicate prevention and explicit candidate confirmation before saving.
- [ ] Run admin eligibility and assignment, reviewer verification, advisory drafts, corrections, conflict, scoring, report lock and export.
- [ ] Record the synthetic committee decision with a minutes reference. Save redacted evidence for success, missing evidence and access denial.

## S08.3 bilingual pilot

C01, C04, C07 and C08 passed the original offline check at 466afbb. Keep the original ZIP and all existing database records. R01–R06 are fictional CV pairs only, separate from reviewer logins. Do not seed them or attach them to candidates.

- [x] From backend run `python s08_cv_pilot.py "$HOME\Downloads\S08_CV_Pilot_v2.zip"`. This checks 12 fixed PDFs through the AI upload reader. The reference fields cover selected facts only.
- [x] At c7ac05d all 31 focused tests and 12 offline CVs passed locally. R01_EN, gemini-3.5-flash-lite, 2026-12-28T18:49:50Z. Offline replay paired 7/7 records, matched 32/32 selected fields and found an exact excerpt per record. Flood forecasting is supported by the biography. Sensor calibration is an unsupported inference. No approval.
- [x] At 71e233e all 36 focused tests passed. R01_EL, gemini-3.5-flash-lite, 2026-12-28T18:53:37Z. 7/7 records, 7 exact excerpts, 30/32 selected fields. Both degree titles omitted the subject, preserved in field_of_study. Keep the two title mismatches. Research areas were null and the absent ORCID was not flagged. Language and title punctuation vary together, so no causal language claim follows.
- [x] R02 at c9b34af with gemini-3.5-flash-lite, 2026-12-28 18:58 UTC. Both runs paired 7/7 with seven exact excerpts and two courses in 2024-2025. EN 32/32, EL 30/32. Both Greek degree titles shortened while the subject remained in field_of_study. The Greek biography contained the test disclaimer. The 32 selected fields exclude biography. This tests extraction and year counting only.
- [x] R03 at b2490d5 with gemini-3.5-flash-lite, 2026-12-28 19:04 UTC. Both runs reported Bay Research Fund with null amount and currency, 7/7 paired records and seven exact excerpts. EN 32/32, EL 30/32. Greek titles abbreviated again and the disclaimer appeared in the Greek biography. Both issues lists were empty.
- [x] R04 at c37d87b, gemini-3.5-flash-lite, 2026-12-28 19:14 UTC. Both biographies preserved ongoing doctoral study since 2024. Only the MSc appeared in degrees. Each paired 4/4 with four exact excerpts. EN 19/19, EL 18/19 due to the abbreviated MSc title. EL flagged the unknown doctoral institution. EN reported a formatting issue for the correct EUR 70,000 amount. The pilot reminder is separate from model issues. Qualification matching remains untested here.
- [x] R05_EN and R05_EL. The alternative citation describes one publication. Count once.
- [x] R06_EN and R06_EL. Publication year and weekly teaching hours are unknown. No research project is listed. Keep nulls and review any unsupported value.
- [x] Compare titles, dates, roles, budgets, missing fields, duplicates and exact excerpts against source and reference.json. Record model and time. Report record omissions and inventions separately. Compare the same person across languages. These paired cases are a small pilot.
- [ ] Test candidate review, correction, explicit approval and duplicate handling through the application separately.

Comparison matches unique degree types or record titles within these fixtures. It ignores case, whitespace and Unicode composition, compares numeric budgets and includes reference nulls. Ambiguous pairs earn no fields. An exact excerpt establishes text presence only. Research area warnings use literal phrase matching. Manually check paraphrases, extra claims and translations.

### Baseline replay, 28 December 2026

At 97eae71, 48 focused tests passed. R05 returned one publication per language. R06 kept missing years and hours null and returned no project. Both Greek biographies copied the footer, also observed in R02 and R03. Original R05 and R06 terminal capture showed UTF-8 bytes interpreted as CP437. The replay archive reverses that conversion.

Run `python s08_replay_baseline.py "$HOME\Downloads\S08_CV_Pilot_v2.zip" "$HOME\Downloads\S08_Baseline_v1.zip"` in backend. Keep the two ZIP files outside Git. Results use gemini-3.5-flash-lite, one run per PDF. 68 paired records had exact excerpts. EN 158/158, EL 148/158, total 306/316 selected fields. All ten mismatches involved abbreviated degree titles. Biography and research areas are outside that metric. Six pairs with differing title conventions cannot establish language superiority.

- [x] Verify in isolated API integration tests that a candidate can correct or reject a suggestion while retaining original output and that no academic rows change before explicit approval. Test duplicate prevention and repeat approval.
- [ ] Test explicit degree status, missing information and footer filtering separately from the baseline. Retain the original references and scoring method.

### S08.3.9 candidate approval

- [x] Local baseline replay at 5e5c68c matched 306/316 fields with 68 paired records and exact excerpts.
- [x] At c827007 both candidate review integration tests and eight approval checks passed on academic_platform_test at a27e164b850c. Full suite 827 + 237 = 1,064 passed, zero skips, email disabled. Check that the rejected degree stays absent, only the corrected publication is approved, original year remains intact and duplicate or repeat approval cannot partially save.
- [ ] Verify the candidate UI separately. The API accepts JSON booleans only for confirm. Profile biography is outside the four record collections and needs separate review.

### S08.3 Phase A · C08 manual exercise

Keep C01 submission 7719 and C04 blocked draft 7720 intact. Restart the isolated API and UI with email disabled. Run `python s08_review_demo.py` from backend to check the empty C08 record collections. With `--create` this adds a synthetic run, extraction and excerpts in academic_platform_s08. Repeating returns the existing ID. Exclude this scripted case from model metrics.

- [x] C08 artifact 12300 was IN_REVIEW at version 2 with zero academic records. The approved summary shows the rejected PhD, corrected year 2021 → 2024 and accepted Greek course.
- [ ] Treat the test disclaimer and inferred research area as unsuitable for the profile. Profile correction is manual and outside credential approval.
- [x] At 7848976 the demo reached APPROVED version 4 with one publication and one teaching record, zero degrees and zero projects. C01 snapshot and history still passed. 54 focused tests passed on Windows.
- [x] At ce5b9b0 the C08 read-only audit confirmed publication 1175 (original 2021, official 2024), teaching record 372, blank profile text and one final approval following REJECT, EDIT and ACCEPT. C01 passed again and 59 focused tests passed on Windows.
- [x] At 57df473 the offline preview showed the excluded PhD, corrected year and accepted Greek course. 63 focused tests and C08 audit passed on Windows. The preview made no writes.
- [x] At e5f03a8 the C16 editor stored three decisions with zero official records at version 2. Approval of 12301 reached version 3 with one final event, publication 1176 (2021 corrected to 2024), teaching record 373, no degree or project and blank profile text. C08 and C01 checks passed. Both controlled exercises are excluded from model metrics.
- [x] Phase A closed at 354ed8e. C16 manual biography verified with blank research areas and original extraction preserved. C08 and C01 passed. Profile rejection leaves the existing value and has no separate audit event. Use --verify-profile for C16 from here on.
- [x] python run_s07_regression.py on academic_platform_test at a27e164b850c with SMTP disabled passed 849 + 237 = 1,086 tests, zero skips, errors or failures.
- [x] B.1 at 817f6eb passed 78 focused tests, C16, C08, C01 and offline baseline replay (306/316, 68 exact excerpts). Live status quality and dropdown exercise pending. UNKNOWN is the default. Explicit status is a claim requiring review. Phrase checks can miss paraphrases or misattribute context. Keep pilot scoring unchanged and assess status separately. Replay the baseline before running new live cases.
- [x] B.2–B.3 at 0ff4733 passed 86 focused tests, C16, C08, C01 and offline replay (306/316 and 68 exact excerpts). New extractions keep research topics only from explicit English or Greek headings (same line or first following line). This can omit narrative descriptions and longer lists. Recognized pilot notices and page labels are filtered. Evidence validation still uses original source text. Greek degree completion includes Ολοκληρώθηκε. No historical artifacts are rewritten.
- [x] B.4 at 75fe656 passed 92 tests and C16/C08/C01 checks. Archived diagnostic restored 10 Greek titles (306 to 316 of 316), English unchanged. To check full printed titles with `python s08_title_check.py "$HOME\Downloads\S08_CV_Pilot_v2.zip" "$HOME\Downloads\S08_Baseline_v1.zip"`. This replays the baseline and checks a title-only transformation on the same development cases. Do not report it as a new model run or independent evaluation. The original short title is retained in an issue, the evidence is unchanged and no translations or equivalences are inferred.
- [x] Phase B at 052a59a passed 874 + 238 = 1,112 tests with zero failures, errors or skips on academic_platform_test at a27e164b850c with SMTP disabled. The 98 focused and three candidate integration checks are subsets. C16, C08 and C01 passed. B.5–B.6 cover candidate warnings for missing fields and possible duplicates, DOI URL conflicts and rollback. Similar records remain available for review. Live warning display still needs manual inspection.
- [ ] Phase C repeats the same 12 PDFs with unchanged scoring. Compare field and excerpt counts, document limitations and chart the differences.

### Phase C protocol

From backend run `python s08_phase_c.py "$HOME\Downloads\S08_CV_Pilot_v2.zip" "$HOME\Downloads\S08_Baseline_v1.zip"` offline. Append `--live` for Gemini. Run one process at a time. Resume with identical inputs and commit. Keep the first successful result per case and disclose failures. No database or email actions.

The comparison uses six paired synthetic profiles in two languages, the same model alias and unchanged scorer. Compare selected field agreement against the original 306/316, paired records, exact excerpts and extra records by language. Preserve missing and unexpected records in the report. Separately inspect completion, inferred interests, notices, missing fields and duplicates. Review excerpts manually. These development cases informed the improvements. Repeated measurements on them cannot establish generalization or language superiority. The archived 316/316 title-only diagnostic is separate from fresh runs. Outputs are pipeline results after postprocessing, not raw provider responses.


### S08.4 Administrative review

- [x] Super admin observed C01 application 7719 under review for 4785 and C04 draft 7720. Preserve the draft.
- [ ] Restart both S08 launchers. Filter by UNDER_REVIEW and inspect the submitted PDFs, links and history. The original s08_submission_check.py expects SUBMITTED and is only for the earlier stage.
- [ ] Compare the award, distinct relevant publications and distinct teaching years against the brief. Project experience is desirable. The checkboxes record inspection in the UI only. Include reasons in the saved decision.
- [ ] Reload with filter ALL. Check the decision, actor, date and comment. Verify closure separately before committee setup, criteria, weights, membership, assignment and evaluation start.

The S08-only evidence endpoint expects the synthetic kit and one demo administrator. File checks do not establish eligibility. The checklist is not an API enforcement mechanism. The walkthrough below records the observed demo outcomes.


### S08.4 walkthrough results

Position 4785 closed (4787) with deadline 2027-01-31 unchanged. The admin screenshots show 7719, 7721 and 7725 eligible, 7722–7724 rejected and 7720 still a draft. The C04 validation showed both the missing PhD and closed position. C01 and C03 histories included the decision reasons. Committee 4779 is active with four reviewers and assignments 7714, 7715 and 7716 in evaluation.

### S08.5 reviewer walkthrough

R01 saw all three assignments and four criteria. The initial C01 view showed no saved matching report and no scores for R01. A default numeric input did not establish the presence of a draft.

Restart the S08 API and UI. In committee 4779 inspect the submitted evidence for each assignment before scoring. Check C01 (5 PDFs, 9 records), C02 (4, 5), C07 (5, 6, including Greek text). The S08 panel requires an active reviewer on that committee, an eligible submission and an assignment in evaluation. The secretary scores and reads evidence. Existing AI access is limited to chair and members. The draft selector lists successful runs for the selected assignment. Opening a draft uses the existing authorization and integrity checks. No generation is triggered by the panel.

Proposed synthetic rubric for discussion before recording scores (0–10 per criterion). Apply the same rules in both languages. These anchors measure documented scope, not academic quality or impact.

| Criterion | Weight | Pilot anchors |
|---|---:|---|
| Qualifications | 20% | 10 for the verified completed field-specific PhD. If it is unclear, pause and reconcile eligibility. |
| Publications | 35% | 6 for two distinct relevant published works, 8 for three, 10 for four or more. |
| Teaching | 25% | 6 for two distinct academic years, 8 for three, 10 for four or more. Count each year once. |
| Research projects | 20% | 0 if no participation is documented in a complete submission, 5 for one documented relevant project, 10 for two or more. This criterion is optional for eligibility. |

If evidence is inaccessible, pause instead of recording zero. Cite document IDs in the justification. Record AI suggestions separately from official scores. In a single-operator simulation, four reviewer accounts do not represent four independent experts.

Pending live checks include reviewer evidence, denied access, saved AI drafts, corrections, concurrent edits, scoring, locking and exports.
