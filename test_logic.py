"""python -m unittest -v     (nu are nevoie de nicio biblioteca instalata)"""
import json
import socket
import threading
import time
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

import base_station
import config as C
import control
from link import FLAG_GPS, MSG_FALLEN, PACKET_SIZE, Packet
from logic import EventDetector, KeypointSmoother, is_lying, is_x_sign


def pose(nose=(100, 50), ls=(120, 80), rs=(80, 80), lw=(130, 150), rw=(70, 150), lh=(115, 160), rh=(85, 160)):
    k = [(0.0, 0.0)] * 17
    k[0], k[5], k[6], k[9], k[10], k[11], k[12] = nose, ls, rs, lw, rw, lh, rh
    return k


STANDING_BOX = (60, 30, 140, 300)
LYING_BOX = (50, 200, 330, 280)
LYING_POSE = pose(nose=(60, 240), ls=(90, 230), rs=(90, 250), lw=(150, 225), rw=(150, 255),
                  lh=(200, 230), rh=(200, 250))


class TestXSign(unittest.TestCase):
    def test_arms_down(self):
        self.assertFalse(is_x_sign(pose()))

    def test_arms_up_not_crossed(self):
        self.assertFalse(is_x_sign(pose(lw=(130, 10), rw=(70, 10))))

    def test_crossed_above_head(self):
        self.assertTrue(is_x_sign(pose(lw=(85, 10), rw=(115, 10))))

    def test_crossed_person_facing_away(self):      # umerii apar invers in imagine
        self.assertTrue(is_x_sign(pose(ls=(80, 80), rs=(120, 80), lw=(115, 10), rw=(85, 10))))

    def test_crossed_but_low(self):                 # brate incrucisate pe piept
        self.assertFalse(is_x_sign(pose(lw=(85, 100), rw=(115, 100))))

    def test_low_confidence_ignored(self):
        conf = [0.9] * 17
        conf[9] = 0.1
        self.assertFalse(is_x_sign(pose(lw=(85, 10), rw=(115, 10)), conf))


    def test_forearms_cross_even_if_wrists_swapped(self):   # modelul a incurcat stanga cu dreapta la incheieturi
        k = pose(lw=(115, 10), rw=(85, 10))                 # ordine "neincrucisata"
        k[7], k[8] = (95, 45), (105, 45)                    # dar antebratele se intersecteaza
        self.assertTrue(is_x_sign(k, [0.9] * 17))

    def test_hands_together_high_above_head(self):
        self.assertTrue(is_x_sign(pose(lw=(104, 5), rw=(96, 5))))

    def test_real_capture_crossed_arms_labelled_uncrossed(self):   # pozitii masurate pe o captura reala
        k = pose(nose=(329, 351), ls=(423, 422), rs=(248, 432), lw=(396, 187), rw=(283, 197))
        k[7], k[8] = (408, 315), (241, 333)
        self.assertTrue(is_x_sign(k, [0.9] * 17))

    def test_arms_straight_up_parallel_is_not_a_sign(self):
        self.assertFalse(is_x_sign(pose(lw=(118, 0), rw=(82, 0))))

    def test_hands_resting_on_head_is_not_a_sign(self):
        self.assertFalse(is_x_sign(pose(lw=(108, 35), rw=(92, 35))))


class TestSmoother(unittest.TestCase):
    def test_removes_jitter_when_still(self):
        sm, out = KeypointSmoother(), []
        for i in range(40):
            out.append(sm.update(i * 0.07, 1, [(100 + (3 if i % 2 else -3), 200)])[0][0])
        self.assertLess(max(out[20:]) - min(out[20:]), 3.5)          # intrarea oscileaza cu 6 px

    def test_follows_fast_motion(self):
        sm = KeypointSmoother()
        for i in range(30):
            x = sm.update(i * 0.07, 1, [(i * 40.0, 200)])[0][0]      # ~570 px/s
        self.assertGreater(x, 29 * 40.0 - 25)

    def test_low_confidence_point_passes_through_and_resets(self):
        sm = KeypointSmoother()
        sm.update(0.0, 1, [(100, 100)], [0.9])
        self.assertEqual(sm.update(0.07, 1, [(300, 300)], [0.1])[0], (300, 300))
        self.assertEqual(sm.update(0.14, 1, [(500, 500)], [0.9])[0], (500, 500))


class TestLying(unittest.TestCase):
    def test_standing(self):
        self.assertFalse(is_lying(STANDING_BOX, pose()))

    def test_lying_by_torso(self):
        self.assertTrue(is_lying(LYING_BOX, LYING_POSE))

    def test_lying_by_box_when_no_keypoints(self):
        self.assertTrue(is_lying(LYING_BOX))
        self.assertFalse(is_lying(STANDING_BOX))


    def test_seated_bust_cut_by_frame_is_not_lying(self):   # om la laptop: se vad doar capul si umerii
        conf = [0.9] * 17
        conf[11] = conf[12] = 0.05
        k = pose(nose=(320, 200), ls=(420, 330), rs=(220, 330), lh=(0, 0), rh=(0, 0))
        self.assertFalse(is_lying((150, 120, 500, 380), k, conf))

    def test_lying_with_hidden_hips_still_lying(self):       # cap in lateral fata de umeri
        conf = [0.9] * 17
        conf[11] = conf[12] = 0.05
        k = pose(nose=(60, 240), ls=(90, 230), rs=(90, 250), lh=(0, 0), rh=(0, 0))
        self.assertTrue(is_lying(LYING_BOX, k, conf))


    def test_head_cut_by_frame_edge_is_not_lying(self):     # doar un cap in coltul imaginii
        conf = [0.1] * 17
        self.assertFalse(is_lying((0, 345, 190, C.FRAME_H), pose(), conf))


class TestEvents(unittest.TestCase):
    def run_seq(self, frames):
        det, out = EventDetector(), []
        for t, tracks in frames:
            out += [(e.kind, e.track_id, t) for e in det.update(t, tracks)]
        return out

    def test_fall_fires_once_after_delay(self):
        tr = {"id": 1, "box": LYING_BOX, "kpts": LYING_POSE, "kconf": None}
        ev = self.run_seq([(t * 0.5, [tr]) for t in range(30)])
        self.assertEqual([(k, i) for k, i, _ in ev], [("FALLEN", 1)])
        self.assertAlmostEqual(ev[0][2], C.FALL_SECONDS, delta=0.5)

    def test_standing_person_never_fires(self):
        tr = {"id": 1, "box": STANDING_BOX, "kpts": pose(), "kconf": None}
        self.assertEqual(self.run_seq([(t * 0.5, [tr]) for t in range(40)]), [])

    def test_moving_while_lying_does_not_fire(self):  # ex. cineva care se taraste / se rostogoleste
        frames = []
        for t in range(30):
            dx = t * 150
            box = (LYING_BOX[0] + dx, LYING_BOX[1], LYING_BOX[2] + dx, LYING_BOX[3])
            frames.append((t * 0.5, [{"id": 1, "box": box, "kpts": None, "kconf": None}]))
        self.assertEqual(self.run_seq(frames), [])

    def test_gets_up_before_delay(self):
        lying = {"id": 1, "box": LYING_BOX, "kpts": LYING_POSE, "kconf": None}
        up = {"id": 1, "box": STANDING_BOX, "kpts": pose(), "kconf": None}
        frames = [(t * 0.5, [lying]) for t in range(6)] + [(3 + t * 0.5, [up]) for t in range(20)]
        self.assertEqual(self.run_seq(frames), [])

    def test_track_id_switch_keeps_timer(self):
        a = {"id": 1, "box": LYING_BOX, "kpts": LYING_POSE, "kconf": None}
        b = {"id": 7, "box": LYING_BOX, "kpts": LYING_POSE, "kconf": None}
        frames = [(t * 0.5, [a]) for t in range(6)] + [(3 + t * 0.5, [b]) for t in range(8)]
        ev = self.run_seq(frames)
        self.assertEqual([(k, i) for k, i, _ in ev], [("FALLEN", 7)])
        self.assertLess(ev[0][2], C.FALL_SECONDS + 1.0)

    def test_x_sign_needs_hold(self):
        x = {"id": 2, "box": STANDING_BOX, "kpts": pose(lw=(85, 10), rw=(115, 10)), "kconf": None}
        self.assertEqual(self.run_seq([(0.0, [x]), (0.3, [x])]), [])
        ev = self.run_seq([(t * 0.25, [x]) for t in range(12)])
        self.assertEqual([(k, i) for k, i, _ in ev], [("X_SIGN", 2)])


class TestControl(unittest.TestCase):
    def test_distance_standing_calibration_point(self):
        self.assertAlmostEqual(control.distance_standing(C.REF_HEIGHT_PX), C.REF_DIST_M)
        self.assertAlmostEqual(control.distance_standing(C.REF_HEIGHT_PX / 2), 2 * C.REF_DIST_M)

    def test_distance_ground_centre_of_image(self):   # camera la 45 de grade: centrul imaginii e la distanta = inaltimea
        self.assertAlmostEqual(control.distance_ground(C.FRAME_H / 2, 3.0, tilt_deg=45), 3.0, places=3)

    def test_distance_ground_above_horizon(self):
        self.assertIsNone(control.distance_ground(0, 3.0, tilt_deg=10))

    def test_far_and_centred_moves_forward_capped(self):
        vx, yaw, arrived = control.approach_command(C.FRAME_W / 2, 10.0)
        self.assertEqual((vx, yaw, arrived), (C.V_MAX, 0.0, False))

    def test_off_centre_turns_first(self):
        vx, yaw, _ = control.approach_command(C.FRAME_W * 0.9, 10.0)
        self.assertEqual(vx, 0.0)
        self.assertGreater(yaw, 0)
        self.assertLessEqual(yaw, C.YAW_MAX)

    def test_stops_at_target_and_never_reverses(self):
        for d in (C.TARGET_DIST_M, C.TARGET_DIST_M + C.DIST_TOL_M, 1.0, 0.2):
            vx, _, arrived = control.approach_command(C.FRAME_W / 2, d)
            self.assertEqual(vx, 0.0)
            self.assertTrue(arrived)

    def test_unknown_distance_no_forward(self):
        self.assertEqual(control.approach_command(C.FRAME_W / 2, None)[0], 0.0)

    def test_offset_latlon_north(self):
        lat, lon = control.offset_latlon(46.77, 23.59, 0.0, 0.0, 111.19)
        self.assertAlmostEqual(lat, 46.771, places=4)
        self.assertAlmostEqual(lon, 23.59, places=6)


class TestLinkAndBase(unittest.TestCase):
    def test_packet_roundtrip_is_20_bytes(self):
        p = Packet(MSG_FALLEN, 3, 300, FLAG_GPS, 42, 46.7712345, 23.6236789, 4.3, -12.5, 77, 88)
        data = p.pack()
        self.assertEqual(len(data), 20)
        self.assertEqual(PACKET_SIZE, 20)
        q = Packet.unpack(data)
        self.assertEqual((q.kind, q.drone_id, q.seq, q.flags, q.track_id, q.battery_pct, q.conf_pct),
                         (MSG_FALLEN, 3, 300 & 0xFF, FLAG_GPS, 42, 77, 88))
        self.assertAlmostEqual(q.lat, 46.7712345, places=6)
        self.assertAlmostEqual(q.lon, 23.6236789, places=6)
        self.assertAlmostEqual(q.dist_m, 4.3)
        self.assertAlmostEqual(q.bearing_deg, -12.5)

    def test_bad_packet_rejected(self):
        with self.assertRaises(ValueError):
            Packet.unpack(b"abc")

    def test_base_station_end_to_end(self):
        base_station.STATE.update(alerts=[], drones={}, raw=[])
        udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        udp.bind(("127.0.0.1", 0))
        udp_port = udp.getsockname()[1]
        udp.close()
        threading.Thread(target=base_station.udp_listener, args=(udp_port,), daemon=True).start()
        srv = ThreadingHTTPServer(("127.0.0.1", 0), base_station.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{srv.server_address[1]}"
        time.sleep(0.2)

        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.sendto(Packet(MSG_FALLEN, 1, 1, FLAG_GPS, 5, 46.77, 23.59, 4.0, 10.0, 80, 90).pack(), ("127.0.0.1", udp_port))
        s.sendto(b"gunoi", ("127.0.0.1", udp_port))       # nu trebuie sa darame serverul
        time.sleep(0.3)

        state = json.load(urllib.request.urlopen(url + "/api/state"))
        self.assertEqual(len(state["alerts"]), 1)
        self.assertEqual(state["alerts"][0]["kind"], "FALLEN")
        self.assertFalse(state["alerts"][0]["ack"])
        self.assertIn("1", state["drones"])
        urllib.request.urlopen(urllib.request.Request(url + "/api/ack?id=1", method="POST"))
        state = json.load(urllib.request.urlopen(url + "/api/state"))
        self.assertTrue(state["alerts"][0]["ack"])
        self.assertIn(b"Statie de baza", urllib.request.urlopen(url + "/").read())
        srv.shutdown()


if __name__ == "__main__":
    unittest.main()
