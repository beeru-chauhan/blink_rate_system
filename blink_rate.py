"""Blink counting and session-rate calculations."""

from dataclasses import dataclass


@dataclass(frozen=True)
class BlinkMetrics:
    blink_count: int
    elapsed_sec: float
    blink_rate_bpm: float


class BlinkRateEngine:
    """Count complete eye closures using EAR and calculate session-average BPM."""

    def __init__(
        self,
        ear_threshold: float = 0.21,
        min_closed_frames: int = 2,
    ) -> None:
        if ear_threshold <= 0:
            raise ValueError("ear_threshold must be greater than zero")
        if min_closed_frames < 1:
            raise ValueError("min_closed_frames must be at least one")

        self.ear_threshold = ear_threshold
        self.min_closed_frames = min_closed_frames
        self.blink_count = 0
        self._closed_frames = 0
        self._started_at: float | None = None

    def update(self, ear: float | None, now: float) -> bool:
        """Update with the current EAR and monotonic time; return on a blink."""
        if self._started_at is None:
            self._started_at = now

        if ear is None:
            self._closed_frames = 0
            return False

        if ear < self.ear_threshold:
            self._closed_frames += 1
            return False

        blink_detected = self._closed_frames >= self.min_closed_frames
        self._closed_frames = 0
        if blink_detected:
            self.blink_count += 1
        return blink_detected

    def metrics(self, now: float) -> BlinkMetrics:
        """Return elapsed session time and cumulative blinks per minute."""
        if self._started_at is None:
            self._started_at = now

        elapsed_sec = max(0.0, now - self._started_at)
        blink_rate_bpm = (
            self.blink_count * 60.0 / elapsed_sec if elapsed_sec > 0 else 0.0
        )
        return BlinkMetrics(
            blink_count=self.blink_count,
            elapsed_sec=elapsed_sec,
            blink_rate_bpm=blink_rate_bpm,
        )
