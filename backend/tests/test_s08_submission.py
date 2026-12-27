import hashlib
import unittest

from s08_submission_check import check_snapshot, TYPES, cohort


class TestSubmission(unittest.TestCase):
    def setUp(self):
        self.payload = dict(application_id=1, position_id=2, schema_version=1,
                            profile=dict(id=3, specialization="Machine Learning"), documents=[])
        self.files = []
        self.hashes = {}
        for i, (group, code) in enumerate([*TYPES.items(), (None, "CV")], 1):
            name = f"C01_{code}.pdf"
            data = name.encode()
            self.files.append(data)
            self.hashes[name] = hashlib.sha256(data).hexdigest()
            self.payload["documents"].append(dict(id=i, document_type_code=code,
                                                  file_name=name, size_bytes=len(data)))
            if group:
                self.payload[group] = [dict(record, id=n, document_ids=[i])
                                       for n, record in enumerate(cohort()[0]["records"][group], 1)]

    def check(self):
        check_snapshot(self.payload, self.files, 1, 2, 3, self.hashes)

    def test_exact_submission(self):
        self.check()

    def test_wrong_document_link(self):
        self.payload["degrees"][0]["document_ids"] = [5]
        with self.assertRaises(SystemExit):
            self.check()

    def test_modified_bytes(self):
        self.files[0] = b"X" + self.files[0][1:]
        with self.assertRaises(SystemExit):
            self.check()

    def test_changed_record(self):
        self.payload["publications"][0]["publication_year"] = 2000
        with self.assertRaises(SystemExit):
            self.check()
