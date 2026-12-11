"""Dependency-free tests of the collector's message validation."""
import importlib.util
import json
from datetime import datetime
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location(
    "collector", Path(__file__).resolve().parents[1] / "local/collector/collector.py"
)
collector = importlib.util.module_from_spec(spec)
spec.loader.exec_module(collector)


class ReadingValidationTests(unittest.TestCase):
    topic = "classroom/classroom-vm/random_number"
    sample = {
        "sample_id": "de0638ee-29f0-47a1-bfb1-c12c4adfa604",
        "source": "classroom-vm",
        "random_value": 73,
        "measured_at": "2026-12-11T09:00:00+02:00",
    }

    def parse(self, topic=None, **changes):
        data = dict(self.sample, **changes)
        return collector.parse_reading(json.dumps(data).encode(), topic or self.topic)

    def test_valid_reading_and_utc_conversion(self):
        self.assertEqual(self.parse(), (self.sample["sample_id"], "classroom-vm", 73,
                                        datetime(2026, 12, 11, 7), self.topic))

    def test_range_boundaries(self):
        for value in (1, 100):
            with self.subTest(value=value):
                self.assertEqual(self.parse(random_value=value)[2], value)

    def test_invalid_random_values(self):
        for value in (0, 101, -5, 1.5, 73.0, "73", True, None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.parse(random_value=value)

    def test_topic_mismatch(self):
        with self.assertRaises(ValueError):
            self.parse(topic="classroom/other/random_number")

    def test_invalid_source(self):
        with self.assertRaises(ValueError):
            self.parse(source="invalid/source")

    def test_invalid_uuid(self):
        with self.assertRaises(ValueError):
            self.parse(sample_id="not-a-uuid")

    def test_missing_timezone(self):
        with self.assertRaises(ValueError):
            self.parse(measured_at="2026-12-11T07:00:00")

    def test_malformed_json(self):
        with self.assertRaises(ValueError):
            collector.parse_reading(b"not JSON", self.topic)

    def test_missing_field(self):
        with self.assertRaises(KeyError):
            collector.parse_reading(b'{}', self.topic)

    def test_excessive_payload(self):
        with self.assertRaises(ValueError):
            collector.parse_reading(b" " * 4097, self.topic)


if __name__ == "__main__":
    unittest.main()
