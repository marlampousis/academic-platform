from io import BytesIO
import unittest
from unittest.mock import patch

from app.documents.file_limits import EvidenceTooLarge, read_limited


class TestFileLimits(unittest.TestCase):
    def test_exact_remaining_size(self):
        self.assertEqual(read_limited(BytesIO(b"abc"), 3), b"abc")
        with self.assertRaises(EvidenceTooLarge):
            read_limited(BytesIO(b"abcd"), 3)

    def test_individual_limit_reads_only_one_extra_byte(self):
        stream = BytesIO(b"abcdef")
        with patch("app.documents.file_limits.MAX_FILE_BYTES", 3):
            with self.assertRaises(EvidenceTooLarge):
                read_limited(stream, 100)
        self.assertEqual(stream.tell(), 4)
