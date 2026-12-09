import tempfile
import unittest
from pathlib import Path

from blink_rate import BlinkMetrics
from csv_logger import BlinkCsvLogger
from graph_generator import generate_graph


class GraphGeneratorTests(unittest.TestCase):
    def test_creates_png_from_logged_metrics(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            csv_path = Path(temp_dir) / "blink_data.csv"
            graph_path = Path(temp_dir) / "blink_rate_graph.png"
            with BlinkCsvLogger(csv_path) as logger:
                logger.log(BlinkMetrics(0, 1.0, 0.0), 0.3, "metrics")
                logger.log(BlinkMetrics(1, 60.0, 1.0), 0.3, "metrics")

            generate_graph(csv_path, graph_path)

            self.assertTrue(graph_path.is_file())
            self.assertGreater(graph_path.stat().st_size, 0)
            self.assertEqual(graph_path.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")


if __name__ == "__main__":
    unittest.main()
