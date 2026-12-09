"""MediaPipe face-landmark detection and EAR measurement."""

from dataclasses import dataclass
from math import hypot

import cv2
import mediapipe as mp


LEFT_EYE_LANDMARKS = (33, 160, 158, 133, 153, 144)
RIGHT_EYE_LANDMARKS = (362, 385, 387, 263, 373, 380)


@dataclass(frozen=True)
class FaceObservation:
    ear: float
    face_box: tuple[int, int, int, int]
    eye_boxes: tuple[tuple[int, int, int, int], ...]


def _eye_aspect_ratio(points: tuple[tuple[int, int], ...]) -> float:
    horizontal = hypot(points[0][0] - points[3][0], points[0][1] - points[3][1])
    if horizontal == 0:
        return 0.0
    vertical = hypot(points[1][0] - points[5][0], points[1][1] - points[5][1])
    vertical += hypot(points[2][0] - points[4][0], points[2][1] - points[4][1])
    return vertical / (2.0 * horizontal)


class BlinkDetector:
    """Find one face, compute both eye EARs, and draw face/eye overlays."""

    def __init__(self) -> None:
        self._mesh = mp.solutions.face_mesh.FaceMesh(
            static_image_mode=False,
            max_num_faces=1,
            refine_landmarks=True,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5,
        )

    def process(self, frame) -> FaceObservation | None:
        height, width = frame.shape[:2]
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        result = self._mesh.process(rgb_frame)
        if not result.multi_face_landmarks:
            return None

        landmarks = result.multi_face_landmarks[0].landmark

        def point(index: int) -> tuple[int, int]:
            landmark = landmarks[index]
            x = max(0, min(width - 1, round(landmark.x * width)))
            y = max(0, min(height - 1, round(landmark.y * height)))
            return x, y

        left_eye = tuple(point(index) for index in LEFT_EYE_LANDMARKS)
        right_eye = tuple(point(index) for index in RIGHT_EYE_LANDMARKS)
        face_points = tuple(point(index) for index in range(len(landmarks)))

        face_x = [p[0] for p in face_points]
        face_y = [p[1] for p in face_points]
        face_box = (min(face_x), min(face_y), max(face_x), max(face_y))

        def eye_box(points: tuple[tuple[int, int], ...]) -> tuple[int, int, int, int]:
            xs = [p[0] for p in points]
            ys = [p[1] for p in points]
            return min(xs), min(ys), max(xs), max(ys)

        ear = (_eye_aspect_ratio(left_eye) + _eye_aspect_ratio(right_eye)) / 2.0
        return FaceObservation(
            ear=ear,
            face_box=face_box,
            eye_boxes=(eye_box(left_eye), eye_box(right_eye)),
        )

    def close(self) -> None:
        self._mesh.close()
