import unittest
from unittest.mock import Mock, patch

import s08_cv_pilot as pilot


class TestPilot(unittest.TestCase):
    def test_paired_cases(self):
        self.assertEqual(set(pilot.HASHES), {
            f"R{i:02}_{lang}.pdf" for i in range(1, 7) for lang in ("EN", "EL")
        })

    def test_offline_by_default(self):
        with patch.object(pilot, "read_kit", return_value=({}, {})), patch.object(
            pilot, "run_live"
        ) as live, patch("sys.argv", ["pilot", "example.zip"]), patch("builtins.print"):
            pilot.main()
            live.assert_not_called()

    def test_only_selected_case(self):
        cases = {"R01_EN": "first", "R01_EL": "second"}
        targets = {key: {"expected": {}} for key in cases}
        with patch.object(pilot, "read_kit", return_value=(cases, targets)), patch.object(
            pilot, "run_live"
        ) as live, patch("sys.argv", ["pilot", "example.zip", "--live", "R01_EL"]), patch("builtins.print"):
            pilot.main()
            live.assert_called_once_with("R01_EL", "second", {})

    def test_modified_pdf_stops_before_extraction(self):
        kit = Mock()
        kit.namelist.return_value = list(pilot.HASHES)
        kit.getinfo.return_value.file_size = 5
        kit.read.return_value = b"wrong"
        with patch.object(pilot.zipfile, "ZipFile") as reader, patch.object(
            pilot, "extract_document_text"
        ) as extract:
            reader.return_value.__enter__.return_value = kit
            with self.assertRaisesRegex(ValueError, "hash"):
                pilot.read_kit("bad.zip")
            extract.assert_not_called()
