import unittest

from blink_rate import BlinkRateEngine


class BlinkRateEngineTests(unittest.TestCase):
    def test_counts_only_after_minimum_closed_frames_and_reopening(self) -> None:
        engine = BlinkRateEngine(ear_threshold=0.2, min_closed_frames=2)
        self.assertFalse(engine.update(0.3, 0.0))
        self.assertFalse(engine.update(0.1, 0.1))
        self.assertFalse(engine.update(0.1, 0.2))
        self.assertTrue(engine.update(0.3, 0.3))
        self.assertEqual(engine.blink_count, 1)

    def test_missing_face_resets_incomplete_eye_closure(self) -> None:
        engine = BlinkRateEngine(ear_threshold=0.2, min_closed_frames=2)
        engine.update(0.1, 0.0)
        self.assertFalse(engine.update(None, 0.1))
        self.assertFalse(engine.update(0.3, 0.2))
        self.assertEqual(engine.blink_count, 0)

    def test_rate_is_cumulative_blinks_per_minute(self) -> None:
        engine = BlinkRateEngine(ear_threshold=0.2, min_closed_frames=1)
        engine.update(0.1, 0.0)
        engine.update(0.3, 2.0)
        self.assertFalse(engine.update(0.1, 30.0))
        self.assertTrue(engine.update(0.3, 30.1))
        metrics = engine.metrics(60.0)
        self.assertEqual(metrics.blink_count, 2)
        self.assertAlmostEqual(metrics.elapsed_sec, 60.0)
        self.assertAlmostEqual(metrics.blink_rate_bpm, 2.0)


if __name__ == "__main__":
    unittest.main()
