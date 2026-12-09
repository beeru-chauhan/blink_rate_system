"""Streamlit interface for the live blink-monitoring backend."""

import threading
import time
from pathlib import Path

import cv2
import streamlit as st

from blink_detector import BlinkDetector
from blink_rate import BlinkRateEngine
from csv_logger import BlinkCsvLogger
from graph_generator import generate_graph
from main import draw_overlay


OUTPUT_DIR = Path("output")
CSV_PATH = OUTPUT_DIR / "blink_data.csv"
GRAPH_PATH = OUTPUT_DIR / "blink_rate_graph.png"


class MonitoringSession:
    """Owns the webcam worker and exposes consistent snapshots to the UI."""

    def __init__(
        self,
        camera_index: int = 0,
        ear_threshold: float = 0.21,
        min_closed_frames: int = 2,
    ) -> None:
        self.camera_index = camera_index
        self.ear_threshold = ear_threshold
        self.min_closed_frames = min_closed_frames
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._frame = None
        self._status = "Starting"
        self._error: str | None = None
        self._blink_count = 0
        self._elapsed_sec = 0.0
        self._blink_rate_bpm = 0.0
        self._last_blink_at = 0.0
        self._started_at: float | None = None
        self._csv_ready = False
        self._graph_ready = False

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    @property
    def is_alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def stop(self) -> None:
        self._stop_event.set()
        with self._lock:
            if self._status not in ("Stopped", "Error"):
                self._status = "Stopping"

    def snapshot(self) -> dict:
        with self._lock:
            elapsed_sec = self._elapsed_sec
            blink_rate_bpm = self._blink_rate_bpm
            if self._started_at is not None and self._status in (
                "Monitoring",
                "Stopping",
            ):
                elapsed_sec = max(elapsed_sec, time.monotonic() - self._started_at)
                blink_rate_bpm = (
                    self._blink_count * 60.0 / elapsed_sec if elapsed_sec > 0 else 0.0
                )
            return {
                "frame": self._frame,
                "status": self._status,
                "error": self._error,
                "blink_count": self._blink_count,
                "elapsed_sec": elapsed_sec,
                "blink_rate_bpm": blink_rate_bpm,
                "blink_recent": time.monotonic() - self._last_blink_at < 1.0,
                "csv_ready": self._csv_ready,
                "graph_ready": self._graph_ready,
            }

    def _publish(self, status: str, metrics=None, frame=None, blink=False) -> None:
        with self._lock:
            self._status = status
            if metrics is not None:
                self._blink_count = metrics.blink_count
                self._elapsed_sec = metrics.elapsed_sec
                self._blink_rate_bpm = metrics.blink_rate_bpm
            if frame is not None:
                self._frame = frame
            if status == "Monitoring" and self._started_at is None:
                self._started_at = time.monotonic()
            if blink:
                self._last_blink_at = time.monotonic()

    def _run(self) -> None:
        camera = None
        detector = None
        engine = None
        last_ear: float | None = None
        last_metrics_log = 0.0

        try:
            OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
            camera = cv2.VideoCapture(self.camera_index)
            if not camera.isOpened():
                raise RuntimeError(
                    f"Could not open camera {self.camera_index}. "
                    "Check camera access or choose another camera index."
                )

            camera.set(cv2.CAP_PROP_READ_TIMEOUT_MSEC, 1000)
            detector = BlinkDetector()
            engine = BlinkRateEngine(self.ear_threshold, self.min_closed_frames)

            with BlinkCsvLogger(CSV_PATH) as logger:
                with self._lock:
                    self._csv_ready = True
                self._publish("Monitoring")
                while not self._stop_event.is_set():
                    success, frame = camera.read()
                    if not success:
                        if self._stop_event.is_set():
                            break
                        raise RuntimeError("The webcam stopped returning frames.")

                    observation = detector.process(frame)
                    last_ear = observation.ear if observation is not None else None
                    now = time.monotonic()
                    blink_detected = engine.update(last_ear, now)
                    metrics = engine.metrics(now)

                    if blink_detected:
                        logger.log(metrics, last_ear, "blink")
                    if metrics.elapsed_sec - last_metrics_log >= 1.0:
                        logger.log(metrics, last_ear, "metrics")
                        last_metrics_log = metrics.elapsed_sec

                    draw_overlay(
                        frame,
                        observation,
                        metrics.blink_count,
                        blink_detected,
                    )
                    rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    self._publish(
                        "Monitoring",
                        metrics=metrics,
                        frame=rgb_frame,
                        blink=blink_detected,
                    )

                logger.log(engine.metrics(time.monotonic()), last_ear, "metrics")

            if detector is not None:
                active_detector = detector
                detector = None
                active_detector.close()
            if camera is not None:
                active_camera = camera
                camera = None
                active_camera.release()
            generate_graph(CSV_PATH, GRAPH_PATH)
            with self._lock:
                self._graph_ready = True
            self._publish("Stopped")
        except Exception as exc:
            with self._lock:
                self._status = "Error"
                self._error = f"{type(exc).__name__}: {exc}"
        finally:
            cleanup_errors = []
            if detector is not None:
                try:
                    detector.close()
                except Exception as exc:
                    cleanup_errors.append(f"detector cleanup failed: {exc}")
            if camera is not None:
                try:
                    camera.release()
                except Exception as exc:
                    cleanup_errors.append(f"camera cleanup failed: {exc}")
            if cleanup_errors:
                with self._lock:
                    self._status = "Error"
                    previous_error = f"{self._error}; " if self._error else ""
                    self._error = previous_error + "; ".join(cleanup_errors)


def format_duration(seconds: float) -> str:
    total_seconds = max(0, int(seconds))
    minutes, remaining_seconds = divmod(total_seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours:02}:{minutes:02}:{remaining_seconds:02}"
    return f"{minutes:02}:{remaining_seconds:02}"


st.set_page_config(
    page_title="Blink Rate Monitor",
    page_icon="👁️",
    layout="wide",
)

st.title("Blink Rate Monitor")
st.caption("Live eye-blink monitoring with session metrics and downloadable results.")

if "monitoring_session" not in st.session_state:
    st.session_state.monitoring_session = None

with st.sidebar:
    st.subheader("Session settings")
    camera_index = st.number_input("Camera index", min_value=0, value=0, step=1)
    ear_threshold = st.slider(
        "Eye-closure threshold (EAR)",
        min_value=0.10,
        max_value=0.35,
        value=0.21,
        step=0.01,
    )
    min_closed_frames = st.number_input(
        "Minimum closed frames",
        min_value=1,
        max_value=10,
        value=2,
        step=1,
    )
    st.caption("Use camera index 0 for the default webcam.")

current_session = st.session_state.monitoring_session
current_snapshot = current_session.snapshot() if current_session else None
currently_active = current_session is not None and current_session.is_alive
can_stop = currently_active or (
    current_snapshot is not None
    and current_snapshot["status"] in ("Starting", "Monitoring", "Stopping")
)

start_col, stop_col = st.columns(2)
with start_col:
    if st.button("Start monitoring", type="primary", disabled=currently_active):
        session = MonitoringSession(
            camera_index=int(camera_index),
            ear_threshold=float(ear_threshold),
            min_closed_frames=int(min_closed_frames),
        )
        st.session_state.monitoring_session = session
        session.start()
        st.rerun()
with stop_col:
    if st.button("Stop monitoring", disabled=not can_stop):
        current_session.stop()
        st.rerun()


@st.fragment(run_every="400ms")
def live_monitor() -> None:
    session = st.session_state.monitoring_session
    snapshot = session.snapshot() if session else None

    if snapshot is None:
        st.info("Start a session to connect to the webcam.")
        return

    if snapshot["status"] == "Monitoring":
        st.success("Camera connected · Monitoring")
    elif snapshot["status"] == "Starting":
        st.info("Connecting to camera…")
    elif snapshot["status"] == "Stopping":
        st.info("Saving session data…")
    elif snapshot["status"] == "Stopped":
        st.info("Session stopped · Data saved")
    else:
        st.error(f"Session error: {snapshot['error']}")

    metric_columns = st.columns(3)
    metric_columns[0].metric("Total blinks", snapshot["blink_count"])
    metric_columns[1].metric(
        "Blink rate",
        f"{snapshot['blink_rate_bpm']:.1f} bpm",
    )
    metric_columns[2].metric(
        "Session duration",
        format_duration(snapshot["elapsed_sec"]),
    )

    preview_column, results_column = st.columns([1.5, 1])
    with preview_column:
        if snapshot["frame"] is not None:
            st.image(snapshot["frame"], caption="Live camera", use_container_width=True)
        else:
            st.markdown(
                '<div style="height:320px;display:grid;place-items:center;'
                'background:#111827;color:#9ca3af;border-radius:12px">'
                "Waiting for camera frames…</div>",
                unsafe_allow_html=True,
            )
        if snapshot["blink_recent"]:
            st.warning("Blink detected")
        elif snapshot["status"] == "Monitoring":
            st.caption("Blink detection active")

    with results_column:
        if snapshot["graph_ready"] and GRAPH_PATH.is_file():
            st.image(
                str(GRAPH_PATH),
                caption="Blink rate and cumulative blink count",
                use_container_width=True,
            )
        if (
            snapshot["csv_ready"]
            and snapshot["status"] in ("Stopped", "Error")
            and CSV_PATH.is_file()
        ):
            st.download_button(
                "Download session CSV",
                data=CSV_PATH.read_bytes(),
                file_name="blink_data.csv",
                mime="text/csv",
                key="download_csv",
            )
        if snapshot["graph_ready"] and GRAPH_PATH.is_file():
            st.download_button(
                "Download graph",
                data=GRAPH_PATH.read_bytes(),
                file_name="blink_rate_graph.png",
                mime="image/png",
                key="download_graph",
            )

    if snapshot["status"] == "Stopped":
        st.caption(f"Session files: `{CSV_PATH}` · `{GRAPH_PATH}`")


live_monitor()
