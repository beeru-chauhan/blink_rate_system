"""CSV writer for blink events and periodic session metrics."""

import csv
from datetime import datetime
from pathlib import Path

from blink_rate import BlinkMetrics


CSV_COLUMNS = (
    "timestamp",
    "elapsed_sec",
    "blink_count",
    "blink_rate_bpm",
    "ear",
    "event",
)


class BlinkCsvLogger:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._file = path.open("w", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._file, fieldnames=CSV_COLUMNS)
        self._writer.writeheader()
        self._file.flush()

    def log(
        self,
        metrics: BlinkMetrics,
        ear: float | None,
        event: str,
    ) -> None:
        self._writer.writerow(
            {
                "timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
                "elapsed_sec": f"{metrics.elapsed_sec:.2f}",
                "blink_count": metrics.blink_count,
                "blink_rate_bpm": f"{metrics.blink_rate_bpm:.2f}",
                "ear": "" if ear is None else f"{ear:.4f}",
                "event": event,
            }
        )
        self._file.flush()

    def close(self) -> None:
        self._file.close()

    def __enter__(self) -> "BlinkCsvLogger":
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()
