"""Candidate review against a synthetic artifact in the rollback-only test DB."""
import unittest

import app.core.model_registry
from app.ai.models import AIArtifact, AIReviewEvent
from app.degrees.models import Degree
from app.profiles.models import AcademicProfile
from app.publications.models import Publication
from db_setup import isolated_api_client
from test_ai_extraction_api import auth_headers, create_candidate
from test_ai_review import create_test_artifact


class TestCandidateReview(unittest.TestCase):
    def prepare(self, client, db):
        owner = create_candidate(db)
        profile = AcademicProfile(user_id=owner.id, specialization="Original",
                                  biography="Candidate biography")
        db.add(profile)
        db.flush()
        self.pid = profile.id
        self.aid = create_test_artifact(db, owner.id).id
        self.headers = auth_headers(owner)
        self.path = f"/ai/extractions/{self.aid}"
        self.client = client
        self.db = db

    def review(self, degree):
        response = self.client.patch(self.path + "/review", headers=self.headers, json={
            "expected_version": 1,
            "reviews": [
                {"collection": "degrees", "record_index": 0, "decision": degree},
                {"collection": "publications", "record_index": 0, "decision": "EDIT",
                 "corrected_data": {"publication_year": 2024}},
            ],
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["version"], 2)

    def approve(self, confirm, status, version=2):
        result = self.client.post(self.path + "/approve", headers=self.headers,
                                  json={"expected_version": version, "confirm": confirm})
        self.assertEqual(result.status_code, status, result.text)

    def check_state(self, years, approvals, version):
        self.db.expire_all()
        profile = self.db.get(AcademicProfile, self.pid)
        self.assertEqual((profile.specialization, profile.biography),
                         ("Original", "Candidate biography"))
        self.assertEqual(self.db.query(Degree).filter_by(profile_id=self.pid).count(), 0)
        publications = self.db.query(Publication).filter_by(profile_id=self.pid).all()
        self.assertEqual([p.publication_year for p in publications], years)
        artifact = self.db.get(AIArtifact, self.aid)
        self.assertEqual(artifact.version, version)
        self.assertEqual(artifact.payload_json["publications"][0]["publication_year"], 2021)
        events = self.db.query(AIReviewEvent).filter_by(artifact_id=self.aid, action="FINAL_APPROVAL")
        self.assertEqual(events.count(), approvals)

    def test_edit_reject_and_confirm_once(self):
        with isolated_api_client() as (client, db):
            self.prepare(client, db)
            self.check_state([], 0, 1)
            self.review("REJECT")
            self.check_state([], 0, 2)
            for value in (False, "yes", 1):
                self.approve(value, 422)
                self.check_state([], 0, 2)
            self.approve(True, 200)
            self.check_state([2024], 1, 3)
            self.approve(True, 409, version=3)
            self.check_state([2024], 1, 3)

    def test_existing_publication_blocks_entire_batch(self):
        with isolated_api_client() as (client, db):
            self.prepare(client, db)
            db.add(Publication(profile_id=self.pid, title="Machine Learning in Education",
                               publication_year=2024))
            db.flush()
            self.review("ACCEPT")
            self.approve(True, 409)
            self.check_state([2024], 0, 2)

    def test_doi_url_blocks_duplicate_without_partial_writes(self):
        with isolated_api_client() as (client, db):
            self.prepare(client, db)
            artifact = db.get(AIArtifact, self.aid)
            publication = dict(artifact.payload_json["publications"][0], doi="10.1234/abc_1")
            artifact.payload_json = dict(artifact.payload_json, publications=[publication])
            db.add(Publication(profile_id=self.pid, title="Alternate citation",
                               doi="https://doi.org/10.1234/ABC_1", publication_year=2024))
            db.flush()
            self.review("ACCEPT")
            self.approve(True, 409)
            self.check_state([2024], 0, 2)
