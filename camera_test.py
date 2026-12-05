"""Send raised-arm camera alerts to the base station and serve an annotated preview."""
import argparse
from contextlib import closing
from dataclasses import dataclass, field
from enum import Enum, auto
import math
from pathlib import Path
import time

import cv2
import numpy as np

import config as C
from link import FLAG_CAMERA_TEST, MSG_ARM_UP, MSG_STATUS, Packet, UdpLink
from video_stream import VideoStream


HOLD_SECONDS = 1.0
MISS_GRACE_SECONDS = 0.25
OCCLUSION_GRACE_SECONDS = 0.55
MAX_EVIDENCE_PER_FRAME = 0.16
JOINT_CONFIDENCE = 0.35
ARM_JOINTS = ((5, 7, 9), (6, 8, 10))


class ArmPose(Enum):
    LOWERED = auto()
    RAISED = auto()
    UNCLEAR = auto()
    SHARED_ARM = auto()


@dataclass
class GestureHold:
    evidence: float = 0.0
    last_raised: float | None = None
    missed_since: float | None = None
    alerted: bool = False

    def update(self, observation, now):
        """Only repeated observations of this arm raised can complete the hold."""
        if self.last_raised is not None and now - self.last_raised > OCCLUSION_GRACE_SECONDS:
            self.evidence = 0.0
            self.last_raised = None
            self.alerted = False
        if observation is not ArmPose.RAISED:
            if self.missed_since is None:
                self.missed_since = now
            if observation is ArmPose.LOWERED:
                self.evidence = 0.0
                self.last_raised = None
            grace = MISS_GRACE_SECONDS if observation is ArmPose.LOWERED else OCCLUSION_GRACE_SECONDS
            if now - self.missed_since >= grace:
                self.evidence = 0.0
                self.last_raised = None
                self.alerted = False
            return False
        if (self.last_raised is None and self.missed_since is not None
                and now - self.missed_since >= MISS_GRACE_SECONDS):
            self.alerted = False
        self.missed_since = None
        if self.last_raised is not None:
            self.evidence += min(now - self.last_raised, MAX_EVIDENCE_PER_FRAME)
        self.last_raised = now
        if not self.alerted and self.evidence >= HOLD_SECONDS:
            self.alerted = True
            return True
        return False


@dataclass
class RunnerSignal:
    arms: tuple[GestureHold, GestureHold] = field(default_factory=lambda: (GestureHold(), GestureHold()))

    @property
    def alerted(self):
        return any(arm.alerted for arm in self.arms)

    @property
    def pending(self):
        return any(arm.last_raised is not None for arm in self.arms)

    def update(self, observations, now):
        was_alerted = self.alerted
        for arm, observation in zip(self.arms, observations):
            arm.update(observation, now)
        return self.alerted and not was_alerted


def arm_pose(joints):
    """Classify a single shoulder, elbow and wrist in image coordinates."""
    if not np.isfinite(joints).all() or joints[:, 2].min() < JOINT_CONFIDENCE:
        return ArmPose.UNCLEAR
    shoulder, elbow, wrist = joints[:, :2]
    upper = elbow - shoulder
    forearm = wrist - elbow
    upper_length, forearm_length = np.linalg.norm([upper, forearm], axis=1)
    if min(upper_length, forearm_length) < 3:
        return ArmPose.UNCLEAR

    # Both segments must point upward and the elbow must be reasonably straight.
    # Angles stay the same when the runner moves closer or the image is mirrored.
    upper = upper / upper_length
    forearm = forearm / forearm_length
    if upper[1] <= -0.60 and forearm[1] <= -0.65 and np.dot(upper, forearm) >= 0.55:
        return ArmPose.RAISED
    return ArmPose.LOWERED


def observe_arms(poses, boxes):
    if poses is None:
        return [(ArmPose.UNCLEAR, ArmPose.UNCLEAR) for _ in boxes]
    arms = poses[:, ARM_JOINTS, :]
    observations = [[arm_pose(arm) for arm in pair] for pair in arms]
    if len(arms) < 2:
        return observations

    # Disambiguate only the forearm that two nearby skeletons appear to share.
    # A runner can still signal with their other arm.
    forearms = arms[:, :, 1:, :2]
    lengths = np.linalg.norm(forearms[:, :, 1] - forearms[:, :, 0], axis=-1)
    confidence = arms[:, :, 1:, 2].min(axis=-1)
    raised = [[state is ArmPose.RAISED for state in pair] for pair in observations]
    for i, (x1, y1, x2, y2) in enumerate(boxes):
        for j in range(i):
            xx1, yy1, xx2, yy2 = boxes[j]
            if x1 >= xx2 or xx1 >= x2 or y1 >= yy2 or yy1 >= y2:
                continue
            if not (any(raised[i]) or any(raised[j])):
                continue
            gaps = forearms[i, :, None] - forearms[j, None, :]
            tolerance = np.maximum(2.0, 0.18 * np.minimum(lengths[i, :, None], lengths[j, None, :]))
            same_limb = np.linalg.norm(gaps, axis=-1).max(axis=-1) <= tolerance
            for a, b in zip(*np.nonzero(same_limb)):
                ci, cj = confidence[i, a], confidence[j, b]
                if min(ci, cj) < JOINT_CONFIDENCE:
                    continue
                if raised[i][a] and ci <= cj + 0.15:
                    observations[i][a] = ArmPose.SHARED_ARM
                if raised[j][b] and cj <= ci + 0.15:
                    observations[j][b] = ArmPose.SHARED_ARM
    return observations


def draw_runner(display, box, label, color):
    x1, y1, x2, y2 = box
    cv2.rectangle(display, (x1, y1), (x2, y2), color, 2)
    (width, height), baseline = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
    left = max(0, min(x1, display.shape[1] - width - 8))
    top = max(0, y1 - height - baseline - 6)
    cv2.rectangle(display, (left, top), (left + width + 8, top + height + baseline + 6), color, -1)
    cv2.putText(display, label, (left + 4, top + height + 2), cv2.FONT_HERSHEY_SIMPLEX,
                0.5, (255, 255, 255), 1, cv2.LINE_AA)


def annotate_runners(result, holds, now):
    boxes = result.boxes.xyxy.int().cpu().tolist()
    ids = result.boxes.id
    runner_ids = ids.int().cpu().tolist() if ids is not None else [None] * len(boxes)
    poses = result.keypoints.data.cpu().numpy() if result.keypoints is not None else None
    for runner_id in holds.keys() - set(runner_ids):
        hold = holds[runner_id]
        hold.update((ArmPose.UNCLEAR, ArmPose.UNCLEAR), now)
        if not hold.pending and not hold.alerted:
            del holds[runner_id]

    observations = observe_arms(poses, boxes)
    display = result.plot(boxes=False, labels=False, line_width=2, kpt_radius=3)
    overlays = []
    help_count = 0
    alerts = []
    for index, (runner_id, box) in enumerate(zip(runner_ids, boxes)):
        label = "Tracking..."
        color = (110, 82, 45)
        priority = 0
        if runner_id is not None:
            if runner_id not in holds:
                holds[runner_id] = RunnerSignal()
            hold = holds[runner_id]
            arms = observations[index]
            if hold.update(arms, now):
                confidence = round(float(result.boxes.conf[index]) * 100)
                alerts.append((runner_id, confidence))
            label = f"#{runner_id}"
            if hold.alerted:
                label += " HELP"
                color = (45, 45, 200)
                priority = 2
                help_count += 1
            elif ArmPose.RAISED in arms:
                label += " Hold arm up"
                color = (0, 105, 154)
                priority = 1
            elif ArmPose.SHARED_ARM in arms:
                label += " Runners overlap"
            elif all(arm is ArmPose.UNCLEAR for arm in arms):
                label += " Arms unclear"
        overlays.append((priority, box, label, color))

    # Draw help labels last so another runner's box cannot cover them.
    for _, box, label, color in sorted(overlays, key=lambda overlay: overlay[0]):
        draw_runner(display, box, label, color)
    footer_y = display.shape[0] + 22
    display = cv2.copyMakeBorder(display, 0, 32, 0, 0, cv2.BORDER_CONSTANT, value=(30, 30, 30))
    status = f"Arm up 1s   |   In view: {len(boxes)}   |   HELP: {help_count}"
    cv2.putText(display, status, (8, footer_y), cv2.FONT_HERSHEY_SIMPLEX, 0.55,
                (255, 255, 255), 1, cv2.LINE_AA)
    return display, alerts


class CameraSender:
    def __init__(self, link, camera_id):
        self.link = link
        self.camera_id = camera_id
        self.seq = 0
        self.next_status = 0.0

    def send(self, kind, track=0, confidence=0):
        self.seq = (self.seq + 1) & 0xFF
        self.link.send(Packet(kind, self.camera_id, self.seq, FLAG_CAMERA_TEST,
                              track_id=track, conf_pct=confidence))

    def publish(self, alerts, now):
        if now >= self.next_status:
            self.send(MSG_STATUS)
            self.next_status = now + C.STATUS_PERIOD_S
        for track, confidence in alerts:
            self.send(MSG_ARM_UP, track, confidence)
            print(f"gesture_arm_up runner={track}", flush=True)


def read_frame(capture):
    try:
        ok, frame = capture.read()
    except cv2.error:
        return None
    return frame if ok else None


def show_preview(frame, delay_ms=1):
    cv2.imshow("Camera test", frame)
    key = cv2.waitKey(delay_ms) & 0xFF
    return key not in (27, ord("q")) and cv2.getWindowProperty("Camera test", cv2.WND_PROP_VISIBLE) >= 1


def reconnect_camera(capture, device, stream, show):
    """Keep the existing MJPEG clients connected while the live source is offline."""
    offline = np.full((C.FRAME_H, C.FRAME_W, 3), 30, dtype=np.uint8)
    cv2.putText(offline, "Camera disconnected - reconnecting...", (16, C.FRAME_H // 2),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (235, 235, 235), 1, cv2.LINE_AA)
    print("Camera stopped sending frames. Reopening the source...", flush=True)
    delay = 1
    while True:
        capture.release()
        stream.publish(offline)
        if show:
            if not show_preview(offline, delay * 1000):
                return None
        else:
            time.sleep(delay)
        try:
            opened = capture.open(device)
        except cv2.error:
            opened = False
        if opened:
            frame = read_frame(capture)
            if frame is not None:
                print("Camera reconnected.", flush=True)
                return frame
        delay = min(5, delay * 2)


def run_camera(source, model, sender, stream, show=False):
    is_file = Path(source).is_file() if "://" not in source else False
    device = int(source) if source.isdecimal() and not is_file else source
    capture = cv2.VideoCapture(device)
    holds = {}
    previous_media_time = None
    try:
        if not capture.isOpened():
            raise SystemExit("Cannot open the camera or video source.")
        fps = capture.get(cv2.CAP_PROP_FPS) if is_file else 0
        while True:
            frame = read_frame(capture)
            if frame is None:
                if is_file:
                    if previous_media_time is None:
                        raise SystemExit("No readable frames in the video file.")
                    break
                # A dropped sample alone need not interrupt a runner's hold.
                frame = read_frame(capture)
                if frame is None:
                    holds.clear()
                    for tracker in getattr(model.predictor, "trackers", ()):
                        tracker.reset()
                    frame = reconnect_camera(capture, device, stream, show)
                    if frame is None:
                        break
            observed_at = time.monotonic()
            if is_file:
                # A recorded one-second hold has the same duration on a fast or slow CPU.
                media_time = capture.get(cv2.CAP_PROP_POS_MSEC) / 1000
                if not math.isfinite(media_time) or media_time < 0 or (
                        previous_media_time is not None and media_time <= previous_media_time):
                    if not math.isfinite(fps) or fps <= 0:
                        raise SystemExit("Video has no usable timestamps or frame rate.")
                    media_time = 0.0 if previous_media_time is None else previous_media_time + 1 / fps
                previous_media_time = media_time
                observed_at = media_time
            result = model.track(frame, persist=True, tracker="bytetrack.yaml", verbose=False, device="cpu")[0]
            display, alerts = annotate_runners(result, holds, observed_at)
            sender.publish(alerts, time.monotonic())
            stream.publish(display)
            if show and not show_preview(display):
                break
    finally:
        capture.release()
        if show:
            cv2.destroyAllWindows()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default="0", help="Camera index, video file, or OpenCV stream URL")
    parser.add_argument("--model", default="yolo26n-pose.pt", help="Pose weights or local path")
    parser.add_argument("--base-host", default=C.BASE_HOST)
    parser.add_argument("--camera-id", type=int, default=240, help="Unique station source ID (0–255)")
    parser.add_argument("--stream-host", default="127.0.0.1", help="Address on which to serve the preview")
    parser.add_argument("--show", action="store_true", help="Also open a local preview window")
    args = parser.parse_args()
    if not 0 <= args.camera_id <= 255:
        parser.error("--camera-id must be between 0 and 255")
    from ultralytics import YOLO
    model = YOLO(args.model)
    with closing(UdpLink(args.base_host, C.BASE_UDP_PORT)) as link:
        stream = VideoStream((args.stream_host, C.STREAM_PORT))
        stream.start()
        try:
            print(f"Preview on {args.stream_host}:{C.STREAM_PORT}/stream; sending alerts to {link.addr}", flush=True)
            run_camera(args.source, model, CameraSender(link, args.camera_id), stream, args.show)
        finally:
            stream.stop()


if __name__ == "__main__":
    main()
