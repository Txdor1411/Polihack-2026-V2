import io
import json
import socket
import subprocess
import sys
import time
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.request import Request, urlopen

import numpy as np
import torch

import camera_test as camera
from link import FLAG_CAMERA_TEST, MSG_ARM_UP, MSG_STATUS, Packet, UdpLink
from ultralytics.engine.results import Results


def runner_pose(*raised_sides):
    pose = np.zeros((17, 3), dtype=np.float32)
    for side, (shoulder, elbow, wrist) in enumerate(camera.ARM_JOINTS):
        x = 340 if side == 0 else 240
        pose[[shoulder, elbow, wrist], :2] = [(x, 250), (x, 310), (x, 365)]
        pose[[shoulder, elbow, wrist], 2] = 0.9
        if side in raised_sides:
            pose[[elbow, wrist], :2] = [(x + 15, 195), (x + 25, 135)]
    return pose


class CameraTest(unittest.TestCase):
    def test_live_camera_recovers_without_sending_alerts_or_status_while_offline(self):
        frame = np.ones((48, 64, 3), dtype=np.uint8)
        capture, model, sender, stream = Mock(), Mock(), Mock(), Mock()
        model.track.return_value = [Mock()]
        tracker = Mock()
        model.predictor.trackers = [tracker]
        good, bad = (True, frame), (False, None)
        capture.read.side_effect = [good, bad, good, bad, bad, good]
        capture.open.side_effect = [False, True]
        prior_runners = []
        def annotate(result, holds, now):
            prior_runners.append(tuple(holds))
            holds[7] = object()
            return frame, []
        with (patch.object(camera.cv2, "VideoCapture", return_value=capture),
              patch.object(camera, "annotate_runners", side_effect=annotate),
              patch.object(camera, "show_preview", side_effect=[True, True, True, True, False]),
              patch.object(camera.cv2, "destroyAllWindows"), redirect_stdout(io.StringIO())):
            camera.run_camera("0", model, sender, stream, show=True)
        self.assertEqual(prior_runners, [(), (7,), ()])
        self.assertEqual([call.args for call in capture.open.call_args_list], [(0,), (0,)])
        self.assertEqual(model.track.call_count, 3)
        self.assertEqual(sender.publish.call_count, 3)
        published = [call.args[0] for call in stream.publish.call_args_list]
        self.assertEqual([image is frame for image in published], [True, True, False, False, True])
        tracker.reset.assert_called_once()

    def test_idle_heartbeat_and_alert_wire_format(self):
        link = Mock()
        sender = camera.CameraSender(link, 240)
        with redirect_stdout(io.StringIO()):
            sender.publish([], 0)
            sender.publish([(42, 87)], 1)
            sender.publish([], 2)
        frames = [call.args[0].pack() for call in link.send.call_args_list]
        self.assertEqual([len(frame) for frame in frames], [20, 20, 20])
        packets = [Packet.unpack(frame) for frame in frames]
        self.assertEqual([p.kind for p in packets], [MSG_STATUS, MSG_ARM_UP, MSG_STATUS])
        for p in packets:
            self.assertEqual((p.drone_id, p.flags, p.lat, p.lon), (240, FLAG_CAMERA_TEST, 0, 0))
        self.assertEqual((packets[1].track_id, packets[1].conf_pct), (42, 87))

    def test_stream_serves_annotated_jpeg(self):
        with camera.VideoStream(('127.0.0.1', 0)) as stream:
            stream.start()
            try:
                stream.publish(np.zeros((48, 64, 3), dtype=np.uint8))
                with urlopen(f'http://127.0.0.1:{stream.server_port}/stream', timeout=2) as feed:
                    self.assertIn('multipart/x-mixed-replace', feed.headers['Content-Type'])
                    self.assertEqual(feed.readline().strip(), b'--frame')
                    self.assertIn(b'image/jpeg', feed.readline())
                    size = int(feed.readline().split(b':')[1])
                    self.assertEqual(feed.readline(), b'\r\n')
                    image = camera.cv2.imdecode(np.frombuffer(feed.read(size), np.uint8), camera.cv2.IMREAD_COLOR)
                    self.assertEqual(image.shape, (48, 64, 3))
            finally:
                stream.stop()

    def test_either_arm_alone_can_signal(self):
        for side in range(2):
            for scale, mirror in [(0.3, 1), (1.0, -1), (1.5, 1)]:
                with self.subTest(side=side, scale=scale, mirror=mirror):
                    pose = runner_pose(side)
                    pose[list(camera.ARM_JOINTS[1 - side]), :] = 0
                    pose[:, :2] *= (scale * mirror, scale)
                    observations = camera.observe_arms(pose[None], [[0, 0, 800, 800]])[0]
                    self.assertIs(observations[side], camera.ArmPose.RAISED)
                    self.assertIs(observations[1 - side], camera.ArmPose.UNCLEAR)

    def test_normal_arm_positions_do_not_signal(self):
        for name, elbow, wrist in [
            ('running swing', (380, 290), (400, 230)),
            ('arm pointing sideways', (396, 249), (451, 245)),
            ('touching head', (397, 195), (332, 175)),
            ('chest X', (400, 330), (270, 245)),
            ('arm down', (340, 310), (340, 365)),
        ]:
            with self.subTest(name=name):
                arm = np.array([(340, 250, .9), (*elbow, .9), (*wrist, .9)])
                self.assertIs(camera.arm_pose(arm), camera.ArmPose.LOWERED)

    def test_running_swings_and_switching_arms_do_not_finish_a_hold(self):
        up, down = camera.ArmPose.RAISED, camera.ArmPose.LOWERED
        for other in (up, down):
            signal = camera.RunnerSignal()
            for tick in range(32):
                arms = (up, down) if tick % 2 else (down, other)
                self.assertFalse(signal.update(arms, tick / 12))
                self.assertFalse(signal.alerted)

    def test_same_runner_raising_second_arm_emits_once(self):
        up, down = camera.ArmPose.RAISED, camera.ArmPose.LOWERED
        hidden = camera.ArmPose.UNCLEAR
        signal = camera.RunnerSignal()
        events = []
        for tick in range(32):
            # One brief loss of the left wrist, then both arms up, then right alone.
            left = hidden if tick in (5, 6) else up if tick < 25 else down
            right = down if tick < 11 else up
            events.append(signal.update((left, right), tick / 10))
        self.assertEqual(sum(events), 1)
        self.assertTrue(signal.alerted)

    def test_overlapping_runners_only_lose_the_ambiguous_arm(self):
        a = runner_pose(0, 1)
        b = runner_pose(0)
        b[:, 0] += 18
        boxes = [[160, 35, 510, 760], [178, 35, 528, 760]]
        def observe():
            return camera.observe_arms(np.stack([a, b]), boxes)
        up, down, shared = camera.ArmPose.RAISED, camera.ArmPose.LOWERED, camera.ArmPose.SHARED_ARM
        self.assertEqual(observe(), [[up, up], [up, down]])
        b[[7, 9]] = a[[7, 9]]
        self.assertEqual(observe(), [[shared, up], [shared, down]])
        b[[7, 9], 2] = 0.4
        self.assertEqual(observe(), [[up, up], [shared, down]])

    def test_each_runner_has_an_independent_help_signal(self):
        frame = np.zeros((804, 804, 3), dtype=np.uint8)
        raised = runner_pose(0)
        relaxed = runner_pose()
        distant = runner_pose(1)
        distant[:, :2] = distant[:, :2] * 0.35 + (575, 360)
        unclear = np.zeros_like(raised)
        scenes = []
        for tick in range(36):
            foreground = raised if 3 <= tick <= 16 or tick >= 21 else relaxed
            people = [(1, foreground), (2, distant), (3, unclear)]
            scenes.append((tick / 10, people[::-1] if tick % 2 else people))
        predictions = []
        locations = {1: [220, 58, 628, 802], 2: [650, 380, 795, 640], 3: [10, 290, 100, 440]}
        for _, people in scenes:
            boxes = torch.tensor([locations[runner] + [runner, 0.9, 0] for runner, _ in people])
            keypoints = torch.from_numpy(np.stack([pose for _, pose in people]))
            result = Results(frame, path='frame', names={0: 'person'}, boxes=boxes, keypoints=keypoints)
            predictions.append([result])

        # Run the real UDP receiver and review API in an isolated station process.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp, socket.socket() as http:
            udp.bind(("127.0.0.1", 0))
            http.bind(("127.0.0.1", 0))
            udp_port, http_port = udp.getsockname()[1], http.getsockname()[1]
        root = Path(__file__).resolve().parent
        proc = subprocess.Popen([sys.executable, "-B", str(root / "base_station.py"), "--http-port",
                                 str(http_port), "--udp-port", str(udp_port)], stdout=subprocess.DEVNULL)
        url = f"http://127.0.0.1:{http_port}"
        def state():
            with urlopen(url + "/api/state", timeout=1) as response:
                return json.load(response)
        try:
            deadline = time.monotonic() + 8
            while time.monotonic() < deadline:
                try:
                    state()
                    break
                except OSError:
                    time.sleep(.05)
            else:
                self.fail("Station HTTP listener did not start")

            with closing(UdpLink("127.0.0.1", udp_port)) as link:
                sender = camera.CameraSender(link, 240)
                model, stream = Mock(), Mock()
                model.track.side_effect = predictions
                reads = [(True, frame)] * len(scenes) + [(False, None)]
                with patch.object(camera.cv2, "VideoCapture") as capture, redirect_stdout(io.StringIO()):
                    capture.return_value.read.side_effect = reads
                    # A file source uses media timestamps for the hold timer.
                    capture.return_value.get.side_effect = [10.0] + [ts * 1000 for ts, _ in scenes]
                    camera.run_camera(str(Path(__file__)), model, sender, stream)
                    capture.return_value.release.assert_called_once()
                self.assertEqual(stream.publish.call_count, len(scenes))

            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                snapshot = state()
                if len(snapshot['alerts']) >= 3:
                    break
                time.sleep(.02)
            alerts = list(reversed(snapshot['alerts']))
            self.assertEqual([a['track'] for a in alerts], [2, 1, 1])
            self.assertTrue(snapshot['drones']['240']['camera_test'])
            for a in alerts:
                self.assertEqual((a['kind'], a['status'], a['camera_test'], a['sim'], a['conf']),
                                 ('ARM_UP', 'review', True, False, 90))
                self.assertEqual((a['gps'], a['lat'], a['lon']), (False, 0, 0))
            for alert, action in zip(alerts, ('confirm', 'dismiss')):
                with urlopen(Request(f"{url}/api/alert?id={alert['id']}&action={action}", method="POST")) as response:
                    self.assertTrue(json.load(response)['ok'])
            self.assertEqual([a['status'] for a in reversed(state()['alerts'])], ['confirmed', 'dismissed', 'review'])
        finally:
            proc.terminate()
            proc.wait(timeout=5)

    def test_disappearing_runner_cannot_finish_another_runners_hold(self):
        frame = np.zeros((804, 804, 3), dtype=np.uint8)
        holds = {}
        for now, runner_ids in [(0, [1]), (0.1, []), (0.57, [2]), (0.6, [1, 2])]:
            boxes = torch.tensor([[220, 58, 628, 802, runner, 0.9, 0] for runner in runner_ids]).reshape(-1, 7)
            poses = np.repeat(runner_pose(0)[None, :, :], len(runner_ids), axis=0)
            for i, runner in enumerate(runner_ids):
                poses[i, :, 0] += runner * 120
            result = Results(frame, path='frame', names={0: 'person'}, boxes=boxes, keypoints=torch.from_numpy(poses))
            camera.annotate_runners(result, holds, now)
            self.assertFalse(any(hold.alerted for hold in holds.values()))
        self.assertEqual(holds[1].arms[0].evidence, 0.0)
        self.assertAlmostEqual(holds[2].arms[0].evidence, 0.03)


if __name__ == '__main__':
    unittest.main()
