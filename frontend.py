"""Streamlit interface for browser-based blink monitoring."""

import os
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import av
import cv2
import streamlit as st
from streamlit_webrtc import RTCConfiguration, WebRtcMode, webrtc_streamer

from blink_detector import BlinkDetector
from blink_rate import BlinkRateEngine
from csv_logger import BlinkCsvLogger
from graph_generator import generate_graph
from main import draw_overlay


OUTPUT_DIR = Path("output")


def _setting_with_env_fallback(
    secret_value: object,
    name: str,
) -> object | None:
    if isinstance(secret_value, str):
        if secret_value.strip():
            return secret_value
    elif isinstance(secret_value, (list, tuple)) and secret_value:
        return secret_value
    return os.getenv(name)


def _parse_turn_urls(value: object) -> list[str]:
    if isinstance(value, str):
        candidates: list[object] = value.split(",")
    elif isinstance(value, (list, tuple)):
        candidates = value
    else:
        return []

    urls: list[str] = []
    for candidate in candidates:
        if not isinstance(candidate, str):
            continue
        url = candidate.strip()
        if not url or any(character.isspace() for character in url):
            continue

        parsed_url = urlsplit(url)
        if parsed_url.scheme.lower() not in ("turn", "turns"):
            continue
        endpoint = parsed_url.netloc or parsed_url.path.split("?", 1)[0]
        try:
            parsed_endpoint = urlsplit(f"//{endpoint}")
            if parsed_endpoint.hostname is None:
                continue
            parsed_endpoint.port
        except ValueError:
            continue
        urls.append(url)
    return urls


def _create_rtc_configuration() -> RTCConfiguration:
    secret_values: dict[str, object] = {}
    try:
        if st.secrets.load_if_toml_exists():
            secret_values = {
                name: st.secrets.get(name)
                for name in ("TURN_URLS", "TURN_USERNAME", "TURN_CREDENTIAL")
            }
    except (FileNotFoundError, KeyError):
        pass

    ice_servers = [
        {"urls": ["stun:stun.l.google.com:19302"]},
        {"urls": ["stun:stun1.l.google.com:19302"]},
    ]
    turn_urls_setting = _setting_with_env_fallback(
        secret_values.get("TURN_URLS"),
        "TURN_URLS",
    )
    turn_urls = _parse_turn_urls(turn_urls_setting)
    if not turn_urls:
        turn_urls = _parse_turn_urls(os.getenv("TURN_URLS"))
    turn_username = _setting_with_env_fallback(
        secret_values.get("TURN_USERNAME"),
        "TURN_USERNAME",
    )
    turn_credential = _setting_with_env_fallback(
        secret_values.get("TURN_CREDENTIAL"),
        "TURN_CREDENTIAL",
    )
    if not isinstance(turn_username, str) or not turn_username.strip():
        turn_username = os.getenv("TURN_USERNAME")
    if not isinstance(turn_credential, str) or not turn_credential.strip():
        turn_credential = os.getenv("TURN_CREDENTIAL")
    if (
        turn_urls
        and isinstance(turn_username, str)
        and turn_username.strip()
        and isinstance(turn_credential, str)
        and turn_credential.strip()
    ):
        ice_servers.append(
            {
                "urls": turn_urls,
                "username": turn_username,
                "credential": turn_credential,
            }
        )

    return RTCConfiguration({"iceServers": ice_servers})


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

rtc_configuration = _create_rtc_configuration()

st.title("Blink Rate Monitor")
st.caption("Live eye-blink monitoring with session metrics and downloadable results.")

with st.sidebar:
    st.subheader("Session settings")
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
        rtc_configuration=rtc_configuration,
    )
else:
    webrtc_context = None


@st.fragment(run_every="400ms")
def live_monitor() -> None:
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


live_monitor()
