<<<<<<< HEAD
"""Streamlit interface for the live blink-monitoring backend."""

import threading
import time
from pathlib import Path

import cv2
import streamlit as st
=======
"""Streamlit interface for browser-based blink monitoring."""

import threading
import time
import uuid
from pathlib import Path

import av
import cv2
import streamlit as st
from streamlit_webrtc import WebRtcMode, webrtc_streamer
>>>>>>> clean-main

from blink_detector import BlinkDetector
from blink_rate import BlinkRateEngine
from csv_logger import BlinkCsvLogger
from graph_generator import generate_graph
from main import draw_overlay


OUTPUT_DIR = Path("output")
<<<<<<< HEAD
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
=======


class MonitoringSession:
    """Keep callback state consistent while WebRTC processes browser frames."""

    def __init__(
        self,
        ear_threshold: float = 0.21,
        min_closed_frames: int = 2,
    ) -> None:
        self.session_id = uuid.uuid4().hex
        self.csv_path = OUTPUT_DIR / f"blink_data_{self.session_id}.csv"
        self.graph_path = OUTPUT_DIR / f"blink_rate_graph_{self.session_id}.png"
        self.ear_threshold = ear_threshold
        self.min_closed_frames = min_closed_frames
        self._lock = threading.Lock()
        self._detector: BlinkDetector | None = None
        self._engine: BlinkRateEngine | None = None
        self._logger: BlinkCsvLogger | None = None
        self._status = "Waiting for camera"
        self._error: str | None = None
        self._last_ear: float | None = None
        self._last_metrics_log = 0.0
        self._last_blink_at = 0.0
        self._has_started = False
        self._finished = False
        self._csv_ready = False
        self._graph_ready = False

    def configure(self, ear_threshold: float, min_closed_frames: int) -> None:
        with self._lock:
            if not self._has_started and not self._finished:
                self.ear_threshold = ear_threshold
                self.min_closed_frames = min_closed_frames

    @property
    def has_started(self) -> bool:
        with self._lock:
            return self._has_started

    @property
    def is_finished(self) -> bool:
        with self._lock:
            return self._finished

    def video_frame_callback(self, frame: av.VideoFrame) -> av.VideoFrame:
        try:
            image = frame.to_ndarray(format="bgr24")
        except Exception as exc:
            self._set_error(exc)
            return frame

        try:
            with self._lock:
                if self._finished or self._error is not None:
                    return av.VideoFrame.from_ndarray(image, format="bgr24")

                self._has_started = True
                if self._detector is None:
                    self._detector = BlinkDetector()
                if self._engine is None:
                    self._engine = BlinkRateEngine(
                        self.ear_threshold,
                        self.min_closed_frames,
                    )

                observation = self._detector.process(image)
                self._last_ear = observation.ear if observation is not None else None
                now = time.monotonic()
                blink_detected = self._engine.update(self._last_ear, now)
                metrics = self._engine.metrics(now)

                if self._logger is None:
                    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
                    self._logger = BlinkCsvLogger(self.csv_path)
                    self._csv_ready = True
                if blink_detected:
                    self._logger.log(metrics, self._last_ear, "blink")
                    self._last_blink_at = now
                if metrics.elapsed_sec - self._last_metrics_log >= 1.0:
                    self._logger.log(metrics, self._last_ear, "metrics")
                    self._last_metrics_log = metrics.elapsed_sec

                draw_overlay(
                    image,
                    observation,
                    metrics.blink_count,
                    blink_detected,
                )
                self._status = "Monitoring"
        except Exception as exc:
            self._set_error(exc)

        return av.VideoFrame.from_ndarray(image, format="bgr24")

    def snapshot(self) -> dict:
        with self._lock:
            metrics = (
                self._engine.metrics(time.monotonic())
                if self._engine is not None
                else None
            )
            return {
                "status": self._status,
                "error": self._error,
                "blink_count": metrics.blink_count if metrics else 0,
                "elapsed_sec": metrics.elapsed_sec if metrics else 0.0,
                "blink_rate_bpm": metrics.blink_rate_bpm if metrics else 0.0,
                "blink_recent": time.monotonic() - self._last_blink_at < 1.0,
                "csv_ready": self._csv_ready,
                "graph_ready": self._graph_ready,
                "csv_path": self.csv_path,
                "graph_path": self.graph_path,
            }

    def finish(self) -> None:
        with self._lock:
            if not self._has_started or self._finished:
                return
            self._finished = True
            self._status = "Saving session data"
            logger = self._logger
            detector = self._detector
            self._logger = None
            self._detector = None

            if logger is not None and self._engine is not None:
                try:
                    logger.log(
                        self._engine.metrics(time.monotonic()),
                        self._last_ear,
                        "metrics",
                    )
                except Exception as exc:
                    self._append_error(exc)
                try:
                    logger.close()
                except Exception as exc:
                    self._append_error(exc)

        if detector is not None:
            try:
                detector.close()
            except Exception as exc:
                self._set_error(exc, "Detector cleanup failed")

        if logger is not None:
            try:
                generate_graph(self.csv_path, self.graph_path)
                with self._lock:
                    self._graph_ready = True
            except Exception as exc:
                self._set_error(exc, "Graph generation failed")

        with self._lock:
            if self._error is None:
                self._status = "Stopped"
            else:
                self._status = "Error"

    def _append_error(self, exc: Exception, context: str | None = None) -> None:
        message = f"{context}: {type(exc).__name__}: {exc}" if context else (
            f"{type(exc).__name__}: {exc}"
        )
        self._error = f"{self._error}; {message}" if self._error else message

    def _set_error(self, exc: Exception, context: str | None = None) -> None:
        with self._lock:
            self._append_error(exc, context)
            self._status = "Error"
>>>>>>> clean-main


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

<<<<<<< HEAD
if "monitoring_session" not in st.session_state:
    st.session_state.monitoring_session = None

with st.sidebar:
    st.subheader("Session settings")
    camera_index = st.number_input("Camera index", min_value=0, value=0, step=1)
=======
with st.sidebar:
    st.subheader("Session settings")
>>>>>>> clean-main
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
<<<<<<< HEAD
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
=======
    st.caption("Allow camera access when your browser prompts.")

if "monitoring_session" not in st.session_state:
    st.session_state.monitoring_session = MonitoringSession(
        float(ear_threshold),
        int(min_closed_frames),
    )

session = st.session_state.monitoring_session
session.configure(float(ear_threshold), int(min_closed_frames))

if not session.is_finished:
    webrtc_context = webrtc_streamer(
        key=f"blink-monitor-{session.session_id}",
        mode=WebRtcMode.SENDRECV,
        video_frame_callback=session.video_frame_callback,
        media_stream_constraints={"video": True, "audio": False},
        async_processing=True,
        rtc_configuration={
            "iceServers": [{"urls": ["stun:stun.l.google.com:19302"]}]
        },
    )
else:
    webrtc_context = None
>>>>>>> clean-main


@st.fragment(run_every="400ms")
def live_monitor() -> None:
<<<<<<< HEAD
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
=======
    context_state = getattr(webrtc_context, "state", None)
    playing = bool(getattr(context_state, "playing", False))
    if not playing and session.has_started and not session.is_finished:
        session.finish()

    snapshot = session.snapshot()
    if snapshot["status"] == "Monitoring":
        st.success("Camera connected · Monitoring")
    elif snapshot["status"] == "Waiting for camera" and playing:
        st.info("Connecting to camera…")
    elif snapshot["status"] == "Waiting for camera":
        st.info("Start the camera above to begin monitoring.")
    elif snapshot["status"] == "Saving session data":
        st.info("Saving session data…")
    elif snapshot["status"] == "Stopped":
        st.info("Session stopped · Data saved")
    elif snapshot["status"] == "Error":
>>>>>>> clean-main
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

<<<<<<< HEAD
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
=======
    if snapshot["blink_recent"]:
        st.warning("Blink detected")

    results_column, graph_column = st.columns([1, 1.5])
    with graph_column:
        if snapshot["graph_ready"] and snapshot["graph_path"].is_file():
            st.image(
                str(snapshot["graph_path"]),
                caption="Blink rate and cumulative blink count",
                use_container_width=True,
            )
    with results_column:
        if (
            snapshot["csv_ready"]
            and snapshot["status"] in ("Stopped", "Error")
            and snapshot["csv_path"].is_file()
        ):
            st.download_button(
                "Download session CSV",
                data=snapshot["csv_path"].read_bytes(),
                file_name="blink_data.csv",
                mime="text/csv",
                key=f"download-csv-{session.session_id}",
            )
        if snapshot["graph_ready"] and snapshot["graph_path"].is_file():
            st.download_button(
                "Download graph",
                data=snapshot["graph_path"].read_bytes(),
                file_name="blink_rate_graph.png",
                mime="image/png",
                key=f"download-graph-{session.session_id}",
            )

    if session.is_finished:
        st.caption(
            f"Session files: `{snapshot['csv_path']}` · "
            f"`{snapshot['graph_path']}`"
        )
        if st.button("Start new session", type="primary"):
            st.session_state.monitoring_session = MonitoringSession(
                float(ear_threshold),
                int(min_closed_frames),
            )
            st.rerun()
>>>>>>> clean-main


live_monitor()
