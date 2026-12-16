# S07 Phase A — Technical inventory audit

Baseline: `df3bb8dcf8b0a9de89d90bb95786c8a6a4b153f8`
Branch: `feature/langchain-ai-layer`
Generated: 2026-12-14T22:25:16.216464+00:00

## Scope and evidence

Source: S07_PLATFORM_INVENTORY.json. This is a static inventory, not a fresh execution of all routes or tests.

## API functionality matrix

| Functional area | Method | Route | OpenAPI security declared |
|---|---|---|---|
| AI Academic Matching | GET | `/ai/applications/{application_id}/matching-artifacts` | Yes |
| AI Academic Matching | POST | `/ai/applications/{application_id}/matching-drafts` | Yes |
| AI Academic Matching | GET | `/ai/matching-artifacts/{artifact_id}` | Yes |
| AI Academic Matching | GET | `/ai/matching-artifacts/{artifact_id}/evidence` | Yes |
| AI Committee Review | GET | `/ai/committee/applications/{application_id}/matching-reports` | Yes |
| AI Committee Review | GET | `/ai/committee/applications/{application_id}/matching-reports/{artifact_id}` | Yes |
| AI Committee Review | GET | `/ai/committee/applications/{application_id}/matching-reports/{artifact_id}/evidence` | Yes |
| AI Committee Review | GET | `/ai/committee/applications/{application_id}/matching-reports/{artifact_id}/reviews` | Yes |
| AI Committee Review | POST | `/ai/committee/applications/{application_id}/matching-reports/{artifact_id}/reviews` | Yes |
| AI Evaluation Drafts | POST | `/ai/committee/applications/{application_id}/evaluation-drafts` | Yes |
| AI Evaluation Drafts | GET | `/ai/committee/applications/{application_id}/evaluation-drafts/{artifact_id}` | Yes |
| AI Evaluation Drafts | POST | `/ai/committee/applications/{application_id}/evaluation-drafts/{artifact_id}/edits` | Yes |
| AI Evaluation Drafts | GET | `/ai/committee/applications/{application_id}/evaluation-drafts/{artifact_id}/export/{export_format}` | Yes |
| AI Evaluation Drafts | GET | `/ai/committee/applications/{application_id}/evaluation-drafts/{artifact_id}/history` | Yes |
| AI Evaluation Drafts | GET | `/ai/committee/applications/{application_id}/evaluation-drafts/{artifact_id}/reviewed` | Yes |
| AI Extraction | POST | `/ai/extractions` | Yes |
| AI Extraction | POST | `/ai/extractions/upload` | Yes |
| AI Extraction | GET | `/ai/extractions/{artifact_id}` | Yes |
| AI Extraction | POST | `/ai/extractions/{artifact_id}/approve` | Yes |
| AI Extraction | PATCH | `/ai/extractions/{artifact_id}/review` | Yes |
| Academic Positions | GET | `/positions/` | No |
| Academic Positions | POST | `/positions/` | Yes |
| Academic Positions | DELETE | `/positions/{position_id}` | Yes |
| Academic Positions | GET | `/positions/{position_id}` | No |
| Academic Positions | PUT | `/positions/{position_id}` | Yes |
| Academic Profiles | POST | `/profiles/` | Yes |
| Academic Profiles | GET | `/profiles/me` | Yes |
| Academic Profiles | PUT | `/profiles/me` | Yes |
| Academic Profiles | GET | `/profiles/{profile_id}` | No |
| Academic Ranks | GET | `/academic-ranks/` | No |
| Academic Ranks | POST | `/academic-ranks/` | No |
| Academic Ranks | DELETE | `/academic-ranks/{rank_id}` | No |
| Academic Ranks | GET | `/academic-ranks/{rank_id}` | No |
| Academic Ranks | PUT | `/academic-ranks/{rank_id}` | No |
| Application Documents | GET | `/applications/{application_id}/documents` | Yes |
| Application Documents | POST | `/applications/{application_id}/documents` | Yes |
| Application Documents | DELETE | `/applications/{application_id}/documents/{application_document_id}` | Yes |
| Application Reviews | GET | `/admin/applications/{application_id}` | Yes |
| Application Reviews | PATCH | `/admin/applications/{application_id}/status` | Yes |
| Application Reviews | GET | `/admin/positions/{position_id}/applications` | Yes |
| Application Status History | GET | `/admin/applications/{application_id}/history` | Yes |
| Applications | POST | `/applications/` | Yes |
| Applications | GET | `/applications/me` | Yes |
| Applications | DELETE | `/applications/{application_id}` | Yes |
| Applications | GET | `/applications/{application_id}` | Yes |
| Applications | POST | `/applications/{application_id}/submit` | Yes |
| Applications | GET | `/applications/{application_id}/validation` | Yes |
| Auth | POST | `/auth/login` | No |
| CV Parser | POST | `/cv-parser/documents/{document_id}/import` | Yes |
| CV Parser | POST | `/cv-parser/documents/{document_id}/preview` | Yes |
| CV Parser | POST | `/cv-parser/documents/{document_id}/structured-preview` | Yes |
| Committee Applications | GET | `/evaluation-committees/{committee_id}/applications` | Yes |
| Committee Applications | POST | `/evaluation-committees/{committee_id}/applications` | Yes |
| Committee Applications | DELETE | `/evaluation-committees/{committee_id}/applications/{assignment_id}` | Yes |
| Committee Applications | GET | `/evaluation-committees/{committee_id}/applications/{assignment_id}` | Yes |
| Committee Applications | PUT | `/evaluation-committees/{committee_id}/applications/{assignment_id}` | Yes |
| Committee Members | GET | `/evaluation-committees/{committee_id}/members` | Yes |
| Committee Members | POST | `/evaluation-committees/{committee_id}/members` | Yes |
| Committee Members | DELETE | `/evaluation-committees/{committee_id}/members/{member_id}` | Yes |
| Committee Members | GET | `/evaluation-committees/{committee_id}/members/{member_id}` | Yes |
| Committee Members | PUT | `/evaluation-committees/{committee_id}/members/{member_id}` | Yes |
| Degrees | POST | `/degrees/` | Yes |
| Degrees | GET | `/degrees/me` | Yes |
| Degrees | GET | `/degrees/profile/{profile_id}` | No |
| Degrees | DELETE | `/degrees/{degree_id}` | Yes |
| Departments | GET | `/departments/` | No |
| Departments | POST | `/departments/` | No |
| Departments | GET | `/departments/institution/{institution_id}` | No |
| Departments | GET | `/departments/{department_id}` | No |
| Document Types | GET | `/document-types/` | No |
| Document Types | POST | `/document-types/` | No |
| Document Types | GET | `/document-types/active` | No |
| Document Types | GET | `/document-types/code/{code}` | No |
| Document Types | DELETE | `/document-types/{document_type_id}` | No |
| Document Types | GET | `/document-types/{document_type_id}` | No |
| Document Types | PUT | `/document-types/{document_type_id}` | No |
| Documents | GET | `/documents/me` | Yes |
| Documents | POST | `/documents/upload` | Yes |
| Documents | POST | `/documents/{document_id}/extract-text` | Yes |
| Email | POST | `/email/test` | Yes |
| Employment Types | GET | `/employment-types/` | No |
| Employment Types | POST | `/employment-types/` | No |
| Employment Types | GET | `/employment-types/code/{code}` | No |
| Employment Types | DELETE | `/employment-types/{employment_type_id}` | No |
| Employment Types | GET | `/employment-types/{employment_type_id}` | No |
| Employment Types | PUT | `/employment-types/{employment_type_id}` | No |
| Evaluation Committees | GET | `/evaluation-committees/` | Yes |
| Evaluation Committees | POST | `/evaluation-committees/` | Yes |
| Evaluation Committees | GET | `/evaluation-committees/position/{position_id}` | Yes |
| Evaluation Committees | DELETE | `/evaluation-committees/{committee_id}` | Yes |
| Evaluation Committees | GET | `/evaluation-committees/{committee_id}` | Yes |
| Evaluation Committees | PUT | `/evaluation-committees/{committee_id}` | Yes |
| Evaluation Criteria | GET | `/evaluation-committees/{committee_id}/criteria` | Yes |
| Evaluation Criteria | POST | `/evaluation-committees/{committee_id}/criteria` | Yes |
| Evaluation Criteria | GET | `/evaluation-committees/{committee_id}/criteria/summary` | Yes |
| Evaluation Criteria | DELETE | `/evaluation-committees/{committee_id}/criteria/{criterion_id}` | Yes |
| Evaluation Criteria | GET | `/evaluation-committees/{committee_id}/criteria/{criterion_id}` | Yes |
| Evaluation Criteria | PUT | `/evaluation-committees/{committee_id}/criteria/{criterion_id}` | Yes |
| Evaluation Reports | GET | `/evaluation-committees/{committee_id}/applications/{assignment_id}/reports` | Yes |
| Evaluation Reports | POST | `/evaluation-committees/{committee_id}/applications/{assignment_id}/reports` | Yes |
| Evaluation Reports | GET | `/evaluation-committees/{committee_id}/applications/{assignment_id}/reports/me` | Yes |
| Evaluation Reports | PUT | `/evaluation-committees/{committee_id}/applications/{assignment_id}/reports/{report_id}` | Yes |
| Evaluation Reports | POST | `/evaluation-committees/{committee_id}/applications/{assignment_id}/reports/{report_id}/submit` | Yes |
| Evaluation Results | GET | `/evaluation-committees/{committee_id}/applications/{assignment_id}/result` | Yes |
| Evaluation Results | PUT | `/evaluation-committees/{committee_id}/applications/{assignment_id}/result/decision` | Yes |
| Evaluation Results | GET | `/evaluation-committees/{committee_id}/ranking` | Yes |
| Evaluation Results | POST | `/evaluation-committees/{committee_id}/ranking/generate` | Yes |
| Evaluation Scores | GET | `/evaluation-committees/{committee_id}/applications/{assignment_id}/scores` | Yes |
| Evaluation Scores | POST | `/evaluation-committees/{committee_id}/applications/{assignment_id}/scores` | Yes |
| Evaluation Scores | GET | `/evaluation-committees/{committee_id}/applications/{assignment_id}/scores/me` | Yes |
| Evaluation Scores | DELETE | `/evaluation-committees/{committee_id}/applications/{assignment_id}/scores/{score_id}` | Yes |
| Evaluation Scores | PUT | `/evaluation-committees/{committee_id}/applications/{assignment_id}/scores/{score_id}` | Yes |
| Institutions | GET | `/institutions/` | No |
| Institutions | GET | `/institutions/{institution_id}` | No |
| Institutions | GET | `/institutions/{institution_id}/departments` | No |
| Metrics | GET | `/metrics/me` | Yes |
| Metrics | GET | `/metrics/profile/{profile_id}` | No |
| Notifications | GET | `/notifications/` | Yes |
| Notifications | POST | `/notifications/deadline-reminders/run` | Yes |
| Notifications | PATCH | `/notifications/read-all` | Yes |
| Notifications | GET | `/notifications/unread` | Yes |
| Notifications | GET | `/notifications/unread-count` | Yes |
| Notifications | PATCH | `/notifications/{notification_id}/read` | Yes |
| ORCID | GET | `/orcid/education/{orcid_id}` | No |
| ORCID | POST | `/orcid/education/{orcid_id}/import` | Yes |
| ORCID | GET | `/orcid/profile/{orcid_id}` | No |
| ORCID | POST | `/orcid/profile/{orcid_id}/import` | Yes |
| ORCID | POST | `/orcid/sync/{orcid_id}` | Yes |
| ORCID | GET | `/orcid/works/{orcid_id}` | No |
| ORCID | POST | `/orcid/works/{orcid_id}/import` | Yes |
| OpenAlex | GET | `/openalex/works/doi` | No |
| OpenAlex | POST | `/openalex/works/import` | Yes |
| OpenAlex | GET | `/openalex/works/search` | No |
| Position Required Documents | GET | `/positions/{position_id}/required-documents` | No |
| Position Required Documents | POST | `/positions/{position_id}/required-documents` | Yes |
| Position Required Documents | DELETE | `/positions/{position_id}/required-documents/{required_document_id}` | Yes |
| Position Required Documents | PUT | `/positions/{position_id}/required-documents/{required_document_id}` | Yes |
| Position Statuses | GET | `/position-statuses/` | No |
| Position Statuses | POST | `/position-statuses/` | No |
| Position Statuses | GET | `/position-statuses/code/{code}` | No |
| Position Statuses | DELETE | `/position-statuses/{position_status_id}` | No |
| Position Statuses | GET | `/position-statuses/{position_status_id}` | No |
| Position Statuses | PUT | `/position-statuses/{position_status_id}` | No |
| Publications | POST | `/publications/` | Yes |
| Publications | GET | `/publications/me` | Yes |
| Publications | GET | `/publications/profile/{profile_id}` | No |
| Publications | DELETE | `/publications/{publication_id}` | Yes |
| Publications | GET | `/publications/{publication_id}` | No |
| Publications | PUT | `/publications/{publication_id}` | Yes |
| Research Projects | POST | `/research-projects/` | Yes |
| Research Projects | GET | `/research-projects/me` | Yes |
| Research Projects | GET | `/research-projects/profile/{profile_id}` | No |
| Research Projects | DELETE | `/research-projects/{project_id}` | Yes |
| Research Projects | GET | `/research-projects/{project_id}` | No |
| Research Projects | PUT | `/research-projects/{project_id}` | Yes |
| Research Summaries | GET | `/summaries/me` | Yes |
| Research Summaries | GET | `/summaries/profile/{profile_id}` | No |
| Roles | GET | `/roles/` | No |
| System | GET | `/` | No |
| System | GET | `/db-test` | No |
| Teaching Experience | POST | `/teaching-experience/` | Yes |
| Teaching Experience | GET | `/teaching-experience/me` | Yes |
| Teaching Experience | GET | `/teaching-experience/profile/{profile_id}` | No |
| Teaching Experience | DELETE | `/teaching-experience/{teaching_id}` | Yes |
| Teaching Experience | GET | `/teaching-experience/{teaching_id}` | No |
| Teaching Experience | PUT | `/teaching-experience/{teaching_id}` | Yes |
| Users | POST | `/users/` | No |
| Users | GET | `/users/me` | Yes |

## Backend modules

| Module | Python files | Models | Routers | Services |
|---|---:|---:|---:|---:|
| academic_positions | 4 | 1 | 1 | 1 |
| academic_ranks | 4 | 1 | 1 | 1 |
| ai | 58 | 1 | 4 | 41 |
| application_documents | 4 | 1 | 1 | 1 |
| application_reviews | 3 | 0 | 1 | 1 |
| application_status_history | 4 | 1 | 1 | 1 |
| applications | 4 | 1 | 1 | 1 |
| auth | 4 | 0 | 1 | 1 |
| committee_applications | 4 | 1 | 1 | 1 |
| committee_members | 4 | 1 | 1 | 1 |
| core | 4 | 0 | 0 | 0 |
| cv_parser | 3 | 0 | 1 | 1 |
| degrees | 4 | 1 | 1 | 1 |
| departments | 4 | 1 | 1 | 1 |
| document_types | 4 | 1 | 1 | 1 |
| documents | 5 | 1 | 1 | 1 |
| email | 3 | 0 | 1 | 1 |
| employment_types | 4 | 1 | 1 | 1 |
| evaluation_committees | 4 | 1 | 1 | 1 |
| evaluation_criteria | 4 | 1 | 1 | 1 |
| evaluation_reports | 4 | 1 | 1 | 1 |
| evaluation_results | 4 | 1 | 1 | 1 |
| evaluation_scores | 4 | 1 | 1 | 1 |
| institutions | 4 | 1 | 1 | 1 |
| metrics | 3 | 0 | 1 | 1 |
| notifications | 6 | 1 | 1 | 2 |
| openalex | 3 | 0 | 1 | 0 |
| orcid | 3 | 0 | 1 | 0 |
| position_required_documents | 4 | 1 | 1 | 1 |
| position_statuses | 4 | 1 | 1 | 1 |
| profiles | 4 | 1 | 1 | 1 |
| publications | 4 | 1 | 1 | 1 |
| research_projects | 4 | 1 | 1 | 1 |
| roles | 4 | 1 | 1 | 1 |
| seed | 8 | 0 | 0 | 0 |
| summaries | 3 | 0 | 1 | 1 |
| teaching_experience | 4 | 1 | 1 | 1 |
| users | 4 | 1 | 1 | 1 |

## Frontend source inventory

| File | Lines | Declared functions |
|---|---:|---:|
| `demo/academic_matching.py` | 362 | 2 |
| `demo/ai_review.py` | 519 | 1 |
| `demo/app.py` | 2044 | 10 |
| `demo/committee_review.py` | 473 | 3 |
| `demo/evaluation_edit_form.py` | 61 | 2 |
| `demo/evaluation_export.py` | 352 | 4 |
| `demo/evaluation_review.py` | 655 | 7 |

## Test inventory

| Test file | Integration | Declared methods |
|---|---|---:|
| `tests/integration/test_ai_approval.py` | Yes | 8 |
| `tests/integration/test_ai_approval_api.py` | Yes | 8 |
| `tests/integration/test_ai_document_upload_api.py` | Yes | 5 |
| `tests/integration/test_ai_extraction_api.py` | Yes | 11 |
| `tests/integration/test_ai_persistence.py` | Yes | 7 |
| `tests/integration/test_ai_review.py` | Yes | 8 |
| `tests/integration/test_ai_review_api.py` | Yes | 6 |
| `tests/integration/test_api_database_override.py` | Yes | 2 |
| `tests/integration/test_candidate_application_workflow.py` | Yes | 1 |
| `tests/integration/test_database_connection.py` | Yes | 2 |
| `tests/integration/test_evaluation_concurrency.py` | Yes | 3 |
| `tests/integration/test_evaluation_export_api.py` | Yes | 18 |
| `tests/integration/test_postgresql_locking.py` | Yes | 1 |
| `tests/integration/test_transaction_isolation.py` | Yes | 2 |
| `tests/test_academic_matching_service.py` | No | 12 |
| `tests/test_ai_committee_matching_router.py` | No | 36 |
| `tests/test_ai_extraction_schema.py` | No | 5 |
| `tests/test_ai_extraction_service.py` | No | 5 |
| `tests/test_ai_matching_router.py` | No | 19 |
| `tests/test_ai_matching_schemas.py` | No | 4 |
| `tests/test_application_admin_http_permissions.py` | No | 8 |
| `tests/test_application_matching_context_service.py` | No | 4 |
| `tests/test_application_status_transaction.py` | No | 3 |
| `tests/test_assignment_lifecycle.py` | No | 2 |
| `tests/test_benchmark_json.py` | No | 9 |
| `tests/test_candidate_context_service.py` | No | 5 |
| `tests/test_committee_http_permissions.py` | No | 28 |
| `tests/test_committee_matching_access_service.py` | No | 16 |
| `tests/test_committee_permissions.py` | No | 5 |
| `tests/test_committee_review_history_service.py` | No | 8 |
| `tests/test_committee_review_service.py` | No | 5 |
| `tests/test_committee_review_ui.py` | No | 5 |
| `tests/test_committee_review_validation_service.py` | No | 6 |
| `tests/test_document_extraction_service.py` | No | 7 |
| `tests/test_evaluation_assignment_lock_service.py` | No | 4 |
| `tests/test_evaluation_docx_service.py` | No | 15 |
| `tests/test_evaluation_draft_artifact_service.py` | No | 5 |
| `tests/test_evaluation_draft_context_service.py` | No | 7 |
| `tests/test_evaluation_draft_criteria_service.py` | No | 7 |
| `tests/test_evaluation_draft_edit_eligibility_service.py` | No | 4 |
| `tests/test_evaluation_draft_edit_history_service.py` | No | 5 |
| `tests/test_evaluation_draft_edit_router.py` | No | 15 |
| `tests/test_evaluation_draft_edit_service.py` | No | 10 |
| `tests/test_evaluation_draft_edit_validation_service.py` | No | 9 |
| `tests/test_evaluation_draft_evidence_service.py` | No | 7 |
| `tests/test_evaluation_draft_input_service.py` | No | 7 |
| `tests/test_evaluation_draft_persistence_service.py` | No | 9 |
| `tests/test_evaluation_draft_quality_service.py` | No | 5 |
| `tests/test_evaluation_draft_retrieval_service.py` | No | 10 |
| `tests/test_evaluation_draft_review_context_service.py` | No | 9 |
| `tests/test_evaluation_draft_review_schema.py` | No | 9 |
| `tests/test_evaluation_draft_reviewed_service.py` | No | 4 |
| `tests/test_evaluation_draft_router.py` | No | 17 |
| `tests/test_evaluation_draft_schema.py` | No | 6 |
| `tests/test_evaluation_draft_service.py` | No | 9 |
| `tests/test_evaluation_draft_validation_service.py` | No | 7 |
| `tests/test_evaluation_draft_version_service.py` | No | 8 |
| `tests/test_evaluation_edit_form.py` | No | 6 |
| `tests/test_evaluation_export_metadata_service.py` | No | 21 |
| `tests/test_evaluation_export_service.py` | No | 16 |
| `tests/test_evaluation_export_ui.py` | No | 20 |
| `tests/test_evaluation_interaction_ui.py` | No | 8 |
| `tests/test_evaluation_pdf_service.py` | No | 19 |
| `tests/test_evaluation_report_submission_service.py` | No | 4 |
| `tests/test_evaluation_review_ui.py` | No | 6 |
| `tests/test_evaluator_02.py` | No | 4 |
| `tests/test_evaluator_03.py` | No | 6 |
| `tests/test_evaluator_04.py` | No | 9 |
| `tests/test_evaluator_05.py` | No | 6 |
| `tests/test_evaluator_08.py` | No | 8 |
| `tests/test_evaluator_09.py` | No | 6 |
| `tests/test_evaluator_12.py` | No | 5 |
| `tests/test_langchain_adapter.py` | No | 12 |
| `tests/test_matching_evidence_service.py` | No | 5 |
| `tests/test_matching_persistence_service.py` | No | 5 |
| `tests/test_matching_retrieval_service.py` | No | 7 |
| `tests/test_position_context_service.py` | No | 4 |
| `tests/test_position_http_permissions.py` | No | 8 |
| `tests/test_position_requirements_service.py` | No | 9 |
| `tests/test_ranking_atomicity.py` | No | 3 |
| `tests/test_ranking_completeness.py` | No | 4 |
| `tests/test_ranking_finalization.py` | No | 2 |
| `tests/test_ranking_read_only.py` | No | 1 |
| `tests/test_report_lifecycle.py` | No | 2 |
| `tests/test_report_submission_consistency.py` | No | 3 |
| `tests/test_score_lifecycle.py` | No | 2 |
| `tests/test_scoring_criteria_integrity.py` | No | 5 |
| `tests/test_submitted_score_endpoints.py` | No | 3 |
| `tests/test_submitted_score_lock.py` | No | 3 |

## Findings

| ID | Priority | Finding | Status / next action |
|---|---|---|---|
| A01 | P0 | 13 reference-data write routes lack declared OpenAPI security | Inspect router dependencies and test authorization with isolated fixtures. Not a confirmed vulnerability. |
| A02 | P0 | Profile and credential read routes lack declared security | Determine intended public/private policy and enforce it consistently. |
| A03 | P1 | Duplicate test method name in test_evaluator_05.py | Inspect class scope and definitions before renaming or deduplicating. |
| A04 | P1 | No degree update operation registered | Implement if required during S08.3. |
| A05 | P0 | Ranking completeness includes active members without an explicit role filter; ranking query includes all committee assignments | Verify secretary/cancelled assignment rules and router guards. |
| A06 | P1 | Ranking sort lacks explicit secondary tie-break in supplied function | Establish intended tie policy before modification. |
| A07 | P0 | Final decision service checks PENDING before commit | Verify concurrent finalization and vacancy constraints. |
| A08 | P1 | Benchmark filenames contain repeated run labels | Identify official campaign, preserve failures and avoid cherry-picking. |

## Closure status

Inventory generation and structural analysis complete. Repository acceptance pending review and commit. Functional verification, exact role permissions, full lifecycle testing, and benchmark result analysis remain open. No application code or database changes were performed.
