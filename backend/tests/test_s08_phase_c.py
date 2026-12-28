import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from s08_phase_c import collect, main
from s08_review_demo import suggestions


class TestPhaseC(unittest.TestCase):
    def setUp(self):
        printer = patch("builtins.print")
        printer.start()
        self.addCleanup(printer.stop)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.sources = {"A": "text", "B": "text"}
        self.targets = {k: {"expected": dict(specialization=None, degrees=[], publications=[],
                        research_projects=[], teaching_experience=[])} for k in self.sources}
        self.factory = Mock()
        self.extract = self.factory.return_value.extract
        self.extract.return_value = suggestions()

    def run_cases(self, sha="revision"):
        return collect(self.folder, {"commit": sha}, self.sources, self.targets, self.factory)

    def test_completed_skipped(self):
        first = self.run_cases()
        self.factory.reset_mock()
        self.assertEqual(self.run_cases(), first)
        self.factory.assert_not_called()

    def test_changed_commit(self):
        self.run_cases()
        with self.assertRaises(SystemExit):
            self.run_cases("different")

    def test_resume_after_failure(self):
        self.extract.side_effect = [suggestions(), RuntimeError(), suggestions()]
        with self.assertRaises(SystemExit):
            self.run_cases()
        self.run_cases()
        self.assertEqual([x.kwargs["source_id"] for x in self.extract.call_args_list], ["A", "B", "B"])

    def test_offline_default(self):
        from s08_phase_c import HASHES
        with patch("sys.argv", ["runner", "kit", "baseline"]), patch("s08_phase_c.read_kit",
                return_value=({k[:-4]: "" for k in HASHES}, {})), patch("s08_phase_c.replay",
                return_value={}), patch("s08_phase_c.collect") as calls:
            main()
            calls.assert_not_called()
