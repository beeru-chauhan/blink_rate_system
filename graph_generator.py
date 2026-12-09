"""Generate a PNG graph from recorded blink session metrics."""

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def generate_graph(csv_path: Path, image_path: Path) -> None:
    elapsed: list[float] = []
    counts: list[int] = []
    rates: list[float] = []

    with csv_path.open(newline="", encoding="utf-8") as data_file:
        for row in csv.DictReader(data_file):
            if row["event"] != "metrics":
                continue
            elapsed.append(float(row["elapsed_sec"]))
            counts.append(int(row["blink_count"]))
            rates.append(float(row["blink_rate_bpm"]))

    if not elapsed:
        raise ValueError(f"No periodic metrics found in {csv_path}")

    image_path.parent.mkdir(parents=True, exist_ok=True)
    figure, count_axis = plt.subplots(figsize=(10, 5))
    count_axis.plot(elapsed, counts, color="tab:blue", marker="o", label="Total blinks")
    count_axis.set_xlabel("Elapsed time (seconds)")
    count_axis.set_ylabel("Total blinks", color="tab:blue")
    count_axis.tick_params(axis="y", labelcolor="tab:blue")
    count_axis.grid(True, alpha=0.3)

    rate_axis = count_axis.twinx()
    rate_axis.plot(
        elapsed,
        rates,
        color="tab:orange",
        marker=".",
        label="Blink rate",
    )
    rate_axis.set_ylabel("Blink rate (blinks/min)", color="tab:orange")
    rate_axis.tick_params(axis="y", labelcolor="tab:orange")

    figure.suptitle("Blink Rate Monitoring Session")
    figure.tight_layout()
    figure.savefig(image_path, dpi=150)
    plt.close(figure)
