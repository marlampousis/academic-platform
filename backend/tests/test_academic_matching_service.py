
import copy
import json
import unittest
from types import SimpleNamespace

from app.ai.schemas.matching import PositionRequirements
from app.ai.schemas.candidate_context import (
    CandidateAcademicContext,
)
from app.ai.services.academic_matching_service import (
    AcademicMatchingService,
    AcademicMatchingError,
)


class FakeRunnable:
    def __init__(self, result):
        self.result = result

    def invoke(self, prompt):
        self.prompt = prompt
        return copy.deepcopy(self.result)


class TestAcademicMatchingService(unittest.TestCase):

    def setUp(self):
        self.candidate = CandidateAcademicContext.model_validate({
            "profile_id": 2,
            "user_id": 5,
            "degrees": [
                {
                    "id": 7,
                    "degree_type": "PhD",
                    "title": "PhD in Computer Science",
                    "institution_name": "Example University",
                }
            ],
            "publications": [],
            "research_projects": [],
            "teaching_experience": [],
        })

        self.context = SimpleNamespace(
            application_id=11,
            position=SimpleNamespace(
                position_id=18,
                title="Assistant Professor in AI",
            ),
            candidate=self.candidate,
        )

        self.requirements = PositionRequirements.model_validate({
            "position_id": 18,
            "position_title": "Assistant Professor in AI",
            "requirements": [
                {
                    "requirement_id": "REQ-001",
                    "category": "DEGREE",
                    "priority": "REQUIRED",
                    "description": "PhD in Computer Science",
                    "source_excerpt": "PhD in Computer Science",
                }
            ],
        })

    def valid_result(self):
        return {
            "application_id": 999,
            "position_id": 999,
            "profile_id": 999,
            "summary": "Candidate has a relevant PhD.",
            "requires_human_review": True,
            "matches": [
                {
                    "requirement_id": "REQ-001",
                    "finding": "SUPPORTED",
                    "explanation": "Relevant PhD is listed.",
                    "evidence": [
                        {
                            "collection": "degrees",
                            "record_id": 7,
                        }
                    ],
                }
            ],
        }

    def run_match(self, result):
        return AcademicMatchingService(
            FakeRunnable(result)
        ).match(
            context=self.context,
            requirements=self.requirements,
        )

    def test_valid_matching_draft(self):
        result = self.run_match(self.valid_result())

        self.assertEqual(result.application_id, 11)
        self.assertEqual(result.position_id, 18)
        self.assertEqual(result.profile_id, 2)
        self.assertEqual(len(result.matches), 1)

    def test_other_candidate_evidence_rejected(self):
        result = self.valid_result()
        result["matches"][0]["evidence"][0][
            "record_id"
        ] = 999

        with self.assertRaises(AcademicMatchingError):
            self.run_match(result)

    def test_missing_requirement_rejected(self):
        result = self.valid_result()
        result["matches"] = []

        with self.assertRaises(AcademicMatchingError):
            self.run_match(result)

    def test_supported_finding_without_evidence_rejected(self):
        result = self.valid_result()
        result["matches"][0]["evidence"] = []

        with self.assertRaises(AcademicMatchingError):
            self.run_match(result)

    def test_insufficient_evidence_allowed(self):
        result = self.valid_result()
        result["matches"][0]["finding"] = (
            "INSUFFICIENT_EVIDENCE"
        )
        result["matches"][0]["evidence"] = []
        result["matches"][0]["uncertainty"] = (
            "Degree information is incomplete."
        )

        output = self.run_match(result)

        self.assertEqual(
            output.matches[0].finding.value,
            "INSUFFICIENT_EVIDENCE",
        )

    def test_human_review_is_required(self):
        result = self.valid_result()
        result["requires_human_review"] = False

        with self.assertRaises(AcademicMatchingError):
            self.run_match(result)

    def test_mismatched_position_rejected(self):
        self.requirements.position_id = 17

        with self.assertRaises(ValueError):
            self.run_match(self.valid_result())


    def test_insufficient_evidence_requires_explanation(self):
        result = self.valid_result()

        result["matches"][0]["finding"] = (
            "INSUFFICIENT_EVIDENCE"
        )
        result["matches"][0]["evidence"] = []
        result["matches"][0]["uncertainty"] = None

        with self.assertRaises(AcademicMatchingError):
            self.run_match(result)

    def test_partial_support_requires_uncertainty(self):
        result = self.valid_result()

        result["matches"][0]["finding"] = (
            "PARTIALLY_SUPPORTED"
        )
        result["matches"][0]["uncertainty"] = "   "

        with self.assertRaises(AcademicMatchingError):
            self.run_match(result)

    def test_duplicate_evidence_reference_rejected(self):
        result = self.valid_result()

        result["matches"][0]["evidence"].append({
            "collection": "degrees",
            "record_id": 7,
        })

        with self.assertRaises(AcademicMatchingError):
            self.run_match(result)

    def test_unsupported_requires_uncertainty_explanation(self):
        result = self.valid_result()

        result["matches"][0]["finding"] = "UNSUPPORTED"
        result["matches"][0]["uncertainty"] = None

        with self.assertRaises(AcademicMatchingError):
            self.run_match(result)

    def test_unsupported_with_explanation_allowed(self):
        result = self.valid_result()

        result["matches"][0]["finding"] = "UNSUPPORTED"
        result["matches"][0]["uncertainty"] = (
            "Available records suggest a different "
            "specialization. Related-field eligibility "
            "requires human assessment."
        )

        output = self.run_match(result)

        self.assertEqual(
            output.matches[0].finding.value,
            "UNSUPPORTED",
        )

    def test_unknown_degree_with_end_year_requires_review(self):
        self.candidate.degrees[0].end_year = 2022
        draft = self.run_match(self.valid_result())
        self.assertEqual(draft.matches[0].finding.value, "INSUFFICIENT_EVIDENCE")
        self.assertTrue(draft.matches[0].uncertainty)
        self.assertNotEqual(draft.summary, self.valid_result()["summary"])

    def test_ongoing_degree_preserves_citation_without_confirming_award(self):
        self.candidate.degrees[0].degree_status = "IN_PROGRESS"
        draft = self.run_match(self.valid_result())
        self.assertEqual(draft.matches[0].finding.value, "INSUFFICIENT_EVIDENCE")
        self.assertEqual(draft.matches[0].evidence[0].record_id, 7)
        self.assertTrue(draft.requires_human_review)

    def test_completed_declaration_allows_provisional_support(self):
        self.candidate.degrees[0].degree_status = "COMPLETED"
        draft = self.run_match(self.valid_result())
        self.assertEqual(draft.matches[0].finding.value, "SUPPORTED")
        self.assertTrue(draft.requires_human_review)

    def test_research_relevance_is_separate_from_completion(self):
        from app.ai.schemas.matching import RequirementCategory
        self.requirements.requirements[0].category = RequirementCategory.RESEARCH
        self.candidate.degrees[0].degree_status = "IN_PROGRESS"
        self.assertEqual(self.run_match(self.valid_result()).matches[0].finding.value, "SUPPORTED")

    def test_thesis_prompt_is_bounded_and_preserves_original(self):
        degree = self.candidate.degrees[0]
        degree.thesis_title = "Ανάλυση κινδύνου"
        degree.thesis_keywords = ["Risk", "Ανάλυση"]
        degree.thesis_abstract = "α" * 2001
        fake = FakeRunnable(self.valid_result())
        AcademicMatchingService(fake).match(context=self.context, requirements=self.requirements)
        payload = json.loads(fake.prompt.split("<candidate_data>")[1].split("</candidate_data>")[0])
        sent = payload["degrees"][0]
        self.assertEqual(sent["id"], 7)
        self.assertEqual(sent["thesis_title"], degree.thesis_title)
        self.assertEqual(sent["thesis_keywords"], degree.thesis_keywords)
        self.assertTrue(sent["abstract_truncated"])
        self.assertEqual(len(sent["thesis_abstract"]), 2000)
        self.assertEqual(len(degree.thesis_abstract), 2001)


    def publication_match(self, papers, description="Published work", cited=(21,)):
        from app.ai.schemas.matching import RequirementCategory
        from app.ai.schemas.candidate_context import PublicationEvidence

        self.candidate.publications = [PublicationEvidence.model_validate({
            "title": "Risk", "id": index, **data
        }) for index, data in enumerate(papers, start=21)]
        req = self.requirements.requirements[0]
        req.category = RequirementCategory.PUBLICATION
        req.description = req.source_excerpt = description
        raw = self.valid_result()
        raw["summary"] = "Claimed publication support"
        raw["matches"][0].update(explanation="Publication listed", evidence=[
            {"collection": "publications", "record_id": key} for key in cited
        ])
        fake = FakeRunnable(raw)
        output = AcademicMatchingService(fake).match(context=self.context, requirements=self.requirements)
        self.sent = json.loads(fake.prompt.split("<candidate_data>")[1].split("</candidate_data>")[0])
        return output.matches[0]

    def test_published_record_and_keywords_reach_prompt(self):
        match = self.publication_match([dict(publication_status="PUBLISHED", keywords=["Αγορά"])])
        self.assertEqual(match.finding.value, "SUPPORTED")
        self.assertEqual(self.sent["publications"][0]["keywords"], ["Αγορά"])

    def test_unconfirmed_stages_require_review(self):
        for status in ("SUBMITTED", "ACCEPTED", "PREPRINT", "RETRACTED", "UNKNOWN"):
            match = self.publication_match([dict(publication_status=status, publication_year=2020)])
            self.assertEqual(match.finding.value, "INSUFFICIENT_EVIDENCE")
            self.assertTrue(match.uncertainty)

    def test_review_and_authorship_declarations(self):
        for wording, key, value in (("Peer-reviewed work", "peer_reviewed", True),
                                    ("Δημοσίευση με κριτές", "peer_reviewed", True),
                                    ("First author", "author_position", 1),
                                    ("Corresponding author", "is_corresponding_author", True)):
            paper = dict(publication_status="PUBLISHED")
            self.assertEqual(self.publication_match([paper], wording).finding.value, "INSUFFICIENT_EVIDENCE")
            paper[key] = value
            self.assertEqual(self.publication_match([paper], wording).finding.value, "SUPPORTED")

    def test_same_doi_is_sent_once_without_mutating_sources(self):
        papers = [dict(publication_status="PUBLISHED", doi=doi)
                  for doi in ("10.1234/abc", "https://doi.org/10.1234/ABC")]
        match = self.publication_match(papers, cited=(21, 22))
        self.assertEqual(match.finding.value, "INSUFFICIENT_EVIDENCE")
        self.assertEqual([p["id"] for p in self.sent["publications"]], [21])
        self.assertEqual(len(self.candidate.publications), 2)

    def test_conflicting_retraction_is_visible(self):
        match = self.publication_match([dict(publication_status=s, doi="10.1234/abc")
                                        for s in ("PUBLISHED", "RETRACTED")])
        self.assertEqual(match.finding.value, "INSUFFICIENT_EVIDENCE")
        self.assertTrue(self.sent["publications"][0]["conflicting_records"])

    def test_missing_and_invalid_dois_are_not_merged(self):
        self.publication_match([{}, {}, {"doi": "legacy"}, {"doi": "legacy"}])
        self.assertEqual(len(self.sent["publications"]), 4)

    def test_publication_claim_without_publication_citation(self):
        from app.ai.schemas.matching import RequirementCategory
        self.requirements.requirements[0].category = RequirementCategory.PUBLICATION
        draft = self.run_match(self.valid_result())
        self.assertEqual(draft.matches[0].finding.value, "INSUFFICIENT_EVIDENCE")


    def test_experience_summary_in_prompt(self):
        from datetime import date
        from app.ai.schemas.candidate_context import TeachingEvidence, ResearchProjectEvidence
        self.context.submitted_on = date(2025, 1, 10)
        self.candidate.teaching_experience = [
            TeachingEvidence(id=i, course_title="Finance", academic_year="2023-2024")
            for i in [3, 4]
        ]
        self.candidate.research_projects = [
            ResearchProjectEvidence(id=6, title="Project", start_date=date(2025, 1, 9),
                                    end_date=date(2025, 2, 1))
        ]
        fake = FakeRunnable(self.valid_result())
        AcademicMatchingService(fake).match(context=self.context, requirements=self.requirements)
        payload = json.loads(fake.prompt.split("<candidate_data>")[1].split("</candidate_data>")[0])
        summary = payload["experience_summary"]
        self.assertEqual(summary["teaching_ids_by_year"], {"2023-2024": [3, 4]})
        self.assertEqual(summary["project_calendar_days"], 2)
        self.assertEqual(summary["project_spans"][0]["record_ids"], [6])


if __name__ == "__main__":
    unittest.main()
