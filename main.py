"""Run the OpenCV live blink-rate monitor."""

import argparse
import time
from pathlib import Path

import cv2

from blink_detector import BlinkDetector
from blink_rate import BlinkRateEngine
from csv_logger import BlinkCsvLogger
from graph_generator import generate_graph


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Live webcam blink-rate monitor")
    parser.add_argument("--camera", type=int, default=0, help="Webcam device index")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("output"),
        help="Directory for CSV and graph output (default: output)",
    )
    parser.add_argument(
        "--ear-threshold",
        type=float,
        default=0.21,
        help="EAR below which eyes are considered closed",
    )
    parser.add_argument(
        "--min-closed-frames",
        type=int,
        default=2,
        help="Minimum consecutive closed frames required for a blink",
    )
    return parser.parse_args()


def draw_overlay(
    frame,
    observation,
    blink_count: int,
    flash_blink: bool,
) -> None:
    if observation is not None:
        x1, y1, x2, y2 = observation.face_box
        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 220, 0), 2)
        for eye_box in observation.eye_boxes:
            ex1, ey1, ex2, ey2 = eye_box
            cv2.rectangle(frame, (ex1, ey1), (ex2, ey2), (255, 180, 0), 2)
        cv2.putText(
            frame,
            f"EAR: {observation.ear:.3f}",
            (20, 75),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (255, 255, 255),
            2,
        )
    else:
        cv2.putText(
            frame,
            "Face not detected",
            (20, 75),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 165, 255),
            2,
        )

    cv2.putText(
        frame,
        f"Blinks: {blink_count}",
        (20, 40),
        cv2.FONT_HERSHEY_SIMPLEX,
        1.0,
        (0, 255, 255),
        3,
    )
    if flash_blink:
        cv2.putText(
            frame,
            "BLINK DETECTED!",
            (20, 125),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.0,
            (0, 0, 255),
            3,
        )
    cv2.putText(
        frame,
        "Press q or ESC to quit",
        (20, frame.shape[0] - 20),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        (255, 255, 255),
        2,
    )


def run() -> None:
    args = parse_args()
    engine = BlinkRateEngine(args.ear_threshold, args.min_closed_frames)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = args.output_dir / "blink_data.csv"
    graph_path = args.output_dir / "blink_rate_graph.png"
    camera = cv2.VideoCapture(args.camera)
    if not camera.isOpened():
        camera.release()
        raise RuntimeError(
            f"Could not open camera {args.camera}. Check the webcam or try --camera 1."
        )

    detector = None
    window_name = "Blink Rate Monitoring System"
    last_metrics_log = 0.0
    last_ear: float | None = None
    flash_until = 0.0

    print("Blink monitoring started. Press q or ESC to stop.")
    try:
        detector = BlinkDetector()
        with BlinkCsvLogger(csv_path) as logger:
            while True:
                success, frame = camera.read()
                if not success:
                    raise RuntimeError("Could not read a frame from the webcam.")

                observation = detector.process(frame)
                last_ear = observation.ear if observation is not None else None
                now = time.monotonic()
                blink_detected = engine.update(last_ear, now)
                metrics = engine.metrics(now)

                if blink_detected:
                    flash_until = now + 0.6
                    logger.log(metrics, last_ear, "blink")
                    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
                    print(
                        f"Blink Detected | count={metrics.blink_count} | "
                        f"time={timestamp} | rate={metrics.blink_rate_bpm:.2f} bpm"
                    )

                if metrics.elapsed_sec - last_metrics_log >= 1.0:
                    logger.log(metrics, last_ear, "metrics")
                    last_metrics_log = metrics.elapsed_sec

                draw_overlay(
                    frame,
                    observation,
                    metrics.blink_count,
                    now < flash_until,
                )
                cv2.imshow(window_name, frame)
                key = cv2.waitKey(1) & 0xFF
                if key == ord("q") or key == 27:
                    break

            final_metrics = engine.metrics(time.monotonic())
            logger.log(final_metrics, last_ear, "metrics")
    finally:
        camera.release()
        if detector is not None:
            detector.close()
        cv2.destroyAllWindows()

    generate_graph(csv_path, graph_path)
    print(f"Session saved: {csv_path}")
    print(f"Graph saved:   {graph_path}")


if __name__ == "__main__":
    run()
