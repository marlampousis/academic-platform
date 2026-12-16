# S06 — AI-Assisted Academic Evaluation Workflow

## 1. Objective

The objective of Sprint S06 was to implement a transparent, evidence-based and human-supervised academic evaluation workflow within the Intelligent Academic Credentials Platform.

The system assists evaluation committee members by generating structured academic assessments based on candidate-submitted credentials, academic position requirements and official evaluation criteria.

AI-generated assessments remain advisory and do not replace human academic judgment or official committee decisions.

## 2. Implemented functionality

- Structured AI-assisted academic evaluation.
- Criterion-level academic assessments.
- Academic evidence references.
- Identification of missing information and uncertainty.
- Preservation of the original AI-generated assessment.
- Human corrections to individual evaluation criteria.
- Version-controlled reconstruction of reviewed evaluations.
- Auditable correction history with reviewer identity, timestamps and reasons.
- Authorization based on committee membership and assignment.
- Editing restrictions following official report submission.
- PostgreSQL transaction locking and optimistic version validation.
- Academic metadata enrichment.
- DOCX and PDF report generation.
- Authenticated document export endpoints.
- Streamlit evaluation review and download functionality.

## 3. Technical architecture

The implementation uses the following technologies:

| Technology | Purpose |
|---|---|
| FastAPI | Backend API and authorization |
| PostgreSQL | Academic records, artifacts and audit history |
| SQLAlchemy | Database access and transaction management |
| LangChain | AI model integration |
| Gemini | Structured AI-assisted academic evaluation |
| Pydantic | Structured output and data validation |
| Streamlit | Reviewer-facing demonstration interface |
| python-docx | DOCX document generation |
| ReportLab | PDF document generation |
| unittest | Automated regression and integration testing |

## 4. Evaluation workflow

1. The candidate submits academic credentials.
2. Academic records are matched against position requirements.
3. An authorized committee reviewer requests an AI-assisted evaluation.
4. The AI generates structured assessments for the evaluation criteria.
5. The original AI assessment is preserved as an artifact.
6. Committee reviewers inspect the assessment and its evidence references.
7. Authorized reviewers may correct individual criteria.
8. Each correction is recorded as an auditable event.
9. The current reviewed assessment is reconstructed from the original artifact and validated correction history.
10. The reviewer may export the validated assessment in DOCX or PDF format.
11. Official scoring and committee decisions remain separate from the AI-assisted assessment.

## 5. Transparency and human oversight

The implementation preserves the original AI-generated assessment and records human corrections separately.

Each correction includes the reviewer identity, affected criterion, previous content, revised content, correction reason, timestamp and version transition.

AI-generated reports identify candidate-submitted academic claims, highlight uncertainty and indicate where independent verification is required. The platform does not independently certify the authenticity of academic credentials.

The system does not autonomously determine candidate suitability, submit official evaluation reports or make recruitment decisions.

## 6. Concurrency protection

PostgreSQL transaction locks protect concurrent editing and official report submission.

Optimistic version validation prevents reviewers from unknowingly overwriting newer corrections.

Document exports reconstruct a validated evaluation snapshot. If a concurrent correction introduces an inconsistent artifact version and audit history during reconstruction, the request is rejected.

A previously validated snapshot remains internally consistent even if a subsequent correction is committed during document rendering.

## 7. Document exports

Both DOCX and PDF documents include:

- Candidate and academic position information.
- Institution and department information.
- Evaluation committee details.
- Exporting reviewer identity.
- Evaluation artifact identifiers.
- Original and current evaluation versions.
- Original AI-generated summary.
- Reviewed evaluation criteria.
- Academic evidence references.
- Human correction history.
- AI provider and model provenance.
- Export timestamp.
- Advisory assessment disclaimer.

Documents are generated in memory without additional AI model calls or modifications to the original evaluation.

## 8. API endpoints

GET /ai/committee/applications/{application_id}/evaluation-drafts/{artifact_id}/export/docx

GET /ai/committee/applications/{application_id}/evaluation-drafts/{artifact_id}/export/pdf

Both endpoints require the expected_version query parameter and authenticated reviewer access.

Unauthorized requests, invalid artifacts, inconsistent audit histories and stale evaluation versions are rejected.

## 9. Testing results

Validation date: 14 December 2026.

| Test suite | Tests | Result |
|---|---:|---|
| General regression suite | 601 | Passed |
| PostgreSQL integration suite | 82 | Passed |
| Export API integration tests | 18 | Passed |
| Streamlit export tests | 20 | Passed |
| Final export concurrency scenarios | 2 | Passed |

The targeted test groups are included within their respective regression suites and must not be added again when calculating test totals.

Manual document downloads were successfully demonstrated for both DOCX and PDF.

The final PostgreSQL cleanup verification confirmed zero remaining records in the five checked synthetic fixture categories.

## 10. Security considerations and limitations

- Authentication and committee authorization are enforced by the backend.
- Export requests validate the requested evaluation version.
- Confidential documents are not intended for public distribution.
- Logout clears Streamlit session state.
- Manual account-switch acceptance testing was successfully completed on 16 December 2026.
- Previously prepared evaluation documents were not displayed after switching reviewer accounts or returning to the original reviewer account.
- Fresh document preparation is required following a new login and evaluation retrieval.
- Logout does not independently revoke previously issued JWTs.
- Previously downloaded documents remain under the user's control.
- PDF rendering depends on suitable Unicode fonts being available.
- Exported descriptive academic metadata represents information retrieved at export time.
- The implemented tests establish behaviour for the tested scenarios, not comprehensive production security certification.
- AI assessments remain subject to human review and independent verification.

## 11. Implementation checkpoints

| Git commit | Implementation |
|---|---|
| b8cef8a | PostgreSQL evaluation concurrency and submission race tests |
| 7eda825 | Streamlit evaluation interaction regression tests |
| f0b06f7 | Validated academic evaluation export data service |
| c8c1c1f | DOCX generation and tests |
| bbb4eed | Unicode PDF generation and regression tests |
| a111142 | Academic metadata and report formatting |
| 995e3e6 | Authenticated exports and PostgreSQL integration tests |
| 685cce3 | Streamlit exports and concurrent snapshot validation |

## 12. Conclusion

Sprint S06 establishes an AI-assisted academic evaluation workflow that emphasizes transparency, traceability, evidence integrity and human oversight.

The implementation, automated regression testing, PostgreSQL concurrency validation, document export verification and final manual session isolation acceptance have been completed successfully.

The platform preserves the original AI-generated assessment, supports auditable human corrections and provides version-controlled academic evaluation documents without replacing official committee decisions.

Further development should focus on the remaining platform workflows, overall system integration, experimental evaluation and thesis documentation rather than expanding the scope of the completed evaluation module.

## 13. Final manual acceptance validation

Validation date: 16 December 2026

Result: PASSED

Manual session isolation validation was performed using two existing reviewer accounts through the Streamlit interface.

13.1. Validation scenario

Authentication as the original authorized reviewer.

Retrieval of Committee 3, Application 3 and Evaluation Artifact 16.

Confirmation of reviewed version 3 and two existing human corrections.

Successful preparation of a DOCX evaluation document.

Confirmation that the Download DOCX button was displayed.

Logout without downloading the prepared document.

Authentication as a different reviewer.

Confirmation that the previously prepared document was not displayed in the second reviewer's session.

Confirmation that further AI draft corrections were locked for the reviewer whose official evaluation report had already been submitted.

Logout and authentication as the original reviewer.

Successful retrieval of the existing evaluation.

Confirmation that the previously prepared document and correction reason were no longer displayed and that fresh document preparation was required.

13.2. Validation results

Validation criterion

Result

Reviewer authentication

Passed

Evaluation artifact retrieval

Passed

Evaluation version preservation

Passed

Human correction count preservation

Passed

DOCX preparation

Passed

Logout behaviour

Passed

Account-switch export-state isolation

Passed

Post-submission correction restrictions

Passed

Correction form state reset

Passed

Fresh document preparation requirement

Passed

The evaluation retained reviewed version 3 and two existing human corrections throughout the observed acceptance scenario.

This validation confirms the expected user-interface session isolation and export-state reset behaviour for the tested account-switch scenario. It does not establish JWT revocation, unauthorized-access protection for every endpoint or comprehensive production security certification.

13.3. Sprint closure

All planned S06 implementation tasks, automated regression tests, PostgreSQL concurrency tests, document export validations and the final manual session isolation acceptance scenario have been completed.

S06 implementation and acceptance status: COMPLETED.