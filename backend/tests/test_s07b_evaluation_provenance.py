import unittest
from types import SimpleNamespace as Record

from app.ai.services.evaluation_provenance import build_trace, verify_trace


class TestAssessmentTrace(unittest.TestCase):
    def setUp(self):
        self.report = Record(artifact_id=7, run_id=6, matching_draft=Record(application_id=2),
                             citations=Record(source="SUBMISSION_SNAPSHOT"),
                             provenance=Record(approval=Record(id=13)))
        self.args = dict(run=Record(id=8, provider="gemini", model_name="test-only"),
                         report=self.report, application_id=2, source_id=7,
                         history=[dict(event_id=19, artifact_id=7, comment="Private")])

    def test_new_feedback_does_not_change_original_input(self):
        trace = build_trace(**self.args)
        self.args["history"].append(dict(event_id=20, artifact_id=7))
        self.assertEqual(verify_trace(trace.model_dump(), **self.args), trace)
        self.assertEqual(trace.feedback_event_ids, [19])
        self.assertEqual(trace.source_approval_id, 13)
        self.assertNotIn("Private", trace.model_dump_json())

    def test_legacy_matching_has_no_invented_approval(self):
        self.report.citations = self.report.provenance = None
        trace = build_trace(**self.args)
        self.assertEqual(trace.source_evidence, "LEGACY_UNKNOWN")
        self.assertIsNone(trace.source_approval_id)

    def test_missing_original_event(self):
        trace = build_trace(**self.args)
        self.args["history"].clear()
        with self.assertRaises(ValueError):
            verify_trace(trace.model_dump(), **self.args)

    def test_different_source_or_prompt(self):
        trace = build_trace(**self.args)
        for key, value in (("source_run_id", 9), ("source_approval_id", 4),
                           ("prompt_version", "unknown"), ("model_name", "wrong")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                verify_trace({**trace.model_dump(), key: value}, **self.args)

    def test_cross_artifact_feedback_rejected(self):
        self.args["history"][0]["artifact_id"] = 42
        with self.assertRaises(ValueError):
            build_trace(**self.args)
