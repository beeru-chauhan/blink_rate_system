import csv
import tempfile
import unittest
from pathlib import Path

from blink_rate import BlinkMetrics
from csv_logger import CSV_COLUMNS, BlinkCsvLogger


class BlinkCsvLoggerTests(unittest.TestCase):
    def test_writes_event_and_periodic_metrics_rows(self) -> None:
        metrics = BlinkMetrics(blink_count=1, elapsed_sec=2.5, blink_rate_bpm=24.0)
        with tempfile.TemporaryDirectory() as temp_dir:
            csv_path = Path(temp_dir) / "blink_data.csv"
            with BlinkCsvLogger(csv_path) as logger:
                logger.log(metrics, 0.18, "blink")
                logger.log(metrics, 0.27, "metrics")

            with csv_path.open(newline="", encoding="utf-8") as data_file:
                reader = csv.DictReader(data_file)
                self.assertEqual(tuple(reader.fieldnames), CSV_COLUMNS)
                rows = list(reader)

        self.assertEqual([row["event"] for row in rows], ["blink", "metrics"])
        self.assertEqual([row["blink_count"] for row in rows], ["1", "1"])
        self.assertTrue(all(row["timestamp"] for row in rows))
        self.assertEqual([row["ear"] for row in rows], ["0.1800", "0.2700"])


if __name__ == "__main__":
    unittest.main()
