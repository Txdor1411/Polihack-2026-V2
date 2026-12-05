"""Teste pentru deciziile operatorului din statia de baza (fara retea, fara harta).   python -m unittest"""
import json
import math
import os
import tempfile
import unittest

import base_station
from fake_fleet import position
from link import FLAG_CAMERA_TEST, FLAG_GPS, MSG_ARM_UP, MSG_FALLEN, MSG_STATUS, Packet


class AlertActions(unittest.TestCase):
    def setUp(self):
        base_station.STATE.update(alerts=[], drones={}, raw=[])
        base_station.handle_packet(Packet(MSG_FALLEN, 1, 1, FLAG_GPS, 5, 46.77, 23.59, 4.0, 10.0, 80, 90).pack())
        base_station.handle_packet(Packet(MSG_STATUS, 2, 1, FLAG_GPS, lat=46.771, lon=23.591, battery_pct=70).pack())
        self.alert = base_station.STATE["alerts"][0]

    def act(self, action, drone=0):
        return base_station.alert_action(self.alert["id"], action, drone)

    def test_new_alert_waits_for_review(self):
        self.assertEqual(self.alert["status"], "review")
        self.assertFalse(self.alert["ack"])
        self.assertFalse(self.alert["help"])
        self.assertIsNone(self.alert["kit"])

    def test_camera_preserves_reporting_drone_telemetry(self):
        state = base_station.STATE
        state["drones"].clear()
        camera = Packet(MSG_STATUS, 1, flags=FLAG_CAMERA_TEST).pack()
        base_station.handle_packet(camera, now=10)
        telemetry = Packet(MSG_STATUS, 1, flags=FLAG_GPS, lat=46.56, lon=23.69, battery_pct=82)
        base_station.handle_packet(telemetry.pack(), now=11)
        base_station.handle_packet(camera, now=12)
        base_station.handle_packet(Packet(MSG_ARM_UP, 1, flags=FLAG_CAMERA_TEST).pack(), now=13)
        drone = state["drones"][1]
        self.assertEqual((drone["seen"], drone["battery"], drone["camera_test"]), (11, 82, False))
        alert = state["alerts"][0]
        self.assertEqual(alert["drone"], 1)
        self.assertAlmostEqual(alert["lat"], drone["lat"], delta=.002)
        self.assertAlmostEqual(alert["lon"], drone["lon"], delta=.003)

    def test_confirm_then_help_kit_close(self):
        self.assertFalse(self.act("kit", 2))                 # nu se trimite trusa inainte de confirmare
        self.assertTrue(self.act("confirm"))
        self.assertFalse(self.act("dismiss"))                # o alerta confirmata nu mai poate fi "alarma falsa"
        self.assertTrue(self.act("help"))
        self.assertTrue(self.alert["ack"])
        self.assertTrue(self.act("kit", 2))
        self.assertEqual(self.alert["kit"]["drone"], 2)
        self.assertTrue(self.act("close"))
        self.assertEqual(self.alert["status"], "closed")
        self.assertTrue(self.act("undo"))                    # redeschide si pastreaza ce s-a notat
        self.assertEqual(self.alert["status"], "confirmed")
        self.assertTrue(self.alert["help"])
        self.assertTrue(self.act("undo"))                    # retrage trimiterea, pastreaza confirmarea
        self.assertEqual(self.alert["status"], "confirmed")
        self.assertIsNone(self.alert["kit"])
        self.assertTrue(self.act("undo"))
        self.assertEqual(self.alert["status"], "review")
        self.assertFalse(self.alert["ack"])
        self.assertIsNone(self.alert["kit"])

    def test_one_dispatch_per_drone_and_retries_preserve_timestamp(self):
        self.assertTrue(self.act("confirm"))
        self.assertTrue(self.act("kit", 2))
        sent = self.alert["kit"].copy()
        self.assertTrue(self.act("kit", 2))
        self.assertEqual(sent, self.alert["kit"])
        base_station.handle_packet(Packet(MSG_FALLEN, 1, lat=46.77, lon=23.59).pack())
        second = base_station.STATE["alerts"][0]["id"]
        self.assertTrue(base_station.alert_action(second, "confirm"))
        self.assertFalse(base_station.alert_action(second, "kit", 2))
        self.assertTrue(self.act("close"))
        self.assertTrue(base_station.alert_action(second, "kit", 2))
        self.assertTrue(self.act("undo"))
        self.assertIsNone(self.alert["kit"])

    def test_false_alarm_and_undo(self):
        self.assertTrue(self.act("dismiss"))
        self.assertEqual(self.alert["status"], "dismissed")
        self.assertFalse(self.act("help"))
        self.assertTrue(self.act("undo"))
        self.assertEqual(self.alert["status"], "review")

    def test_old_ack_route_confirms_and_marks_help(self):
        self.assertTrue(self.act("help"))                    # ce face POST /api/ack
        self.assertEqual(self.alert["status"], "confirmed")
        self.assertTrue(self.alert["ack"])

    def test_rejects_unknown_alert_drone_and_action(self):
        self.assertFalse(base_station.alert_action(99, "confirm"))
        self.assertTrue(self.act("confirm"))
        self.assertFalse(self.act("kit", 77))                # drona necunoscuta statiei
        self.assertFalse(self.act("explode"))


class LaptopLocation(unittest.TestCase):
    """Camera de test nu trimite pozitie: statia ii poate da locul laptopului, spus de operator."""

    def setUp(self):
        base_station.STATE.update(alerts=[], drones={}, raw=[])
        base_station.clear_here()
        self.addCleanup(base_station.clear_here)

    def camera(self, kind=MSG_STATUS, **kw):
        base_station.handle_packet(Packet(kind, 240, 1, FLAG_CAMERA_TEST, **kw).pack())

    def assert_simulated_offset(self, alert, lat, lon):
        north = math.radians(alert["lat"] - lat) * 6371000
        east = math.radians(alert["lon"] - lon) * 6371000 * math.cos(math.radians(lat))
        self.assertAlmostEqual(math.hypot(north, east), alert["dist"], delta=0.1)
        angle_error = (math.degrees(math.atan2(east, north)) - alert["bearing"] + 180) % 360 - 180
        self.assertAlmostEqual(angle_error, 0, delta=0.1)
        self.assertTrue(alert["simulated_location"])
        self.assertFalse(alert["gps"])

    def test_camera_alert_without_location_uses_course_for_simulation(self):
        self.camera(MSG_ARM_UP, track_id=3, conf_pct=88)
        a = base_station.STATE["alerts"][0]
        lon, lat = base_station.ROUTE_CENTER
        self.assert_simulated_offset(a, lat, lon)
        saved = a.copy()
        base_station.fill_demo_location(a)
        self.assertEqual(a, saved)

    def test_camera_and_its_new_alerts_take_the_laptop_location(self):
        self.camera(MSG_ARM_UP, track_id=3, conf_pct=88)
        first = base_station.STATE["alerts"][0].copy()
        self.assertTrue(base_station.set_here(46.7712, 23.6236, 31.6))
        self.camera()
        self.camera(MSG_ARM_UP, track_id=4, conf_pct=91)
        d = base_station.STATE["drones"][240]
        new, old = base_station.STATE["alerts"]
        self.assertEqual((d["lat"], d["lon"], d["here"]), (46.7712, 23.6236, "browser"))
        self.assert_simulated_offset(new, 46.7712, 23.6236)
        self.assertEqual(old, first)
        base_station.clear_here()
        self.camera()
        self.assertEqual(base_station.STATE["drones"][240]["lat"], 0)

    def test_drones_and_sources_with_their_own_position_keep_it(self):
        base_station.set_here(46.7712, 23.6236, src="typed")
        base_station.handle_packet(Packet(MSG_STATUS, 2, 1, 0).pack())           # o drona fara pozitie ramane fara
        self.camera(lat=46.5, lon=23.5)
        self.assertEqual((base_station.STATE["drones"][2]["lat"], base_station.STATE["drones"][2]["here"]), (0, ""))
        self.assertEqual((base_station.STATE["drones"][240]["lat"], base_station.STATE["drones"][240]["here"]), (46.5, ""))

    def test_rejects_what_is_not_a_position(self):
        for lat, lon in ((None, None), ("x", 1), (0, 0), (91, 10), (10, 181), (float("nan"), 10), (float("inf"), 10)):
            self.assertFalse(base_station.set_here(lat, lon), (lat, lon))
        self.assertIsNone(base_station.HERE)
        self.assertTrue(base_station.set_here("46.7712", "23.6236", float("inf")))   # precizie necunoscuta
        self.assertIsNone(base_station.HERE["acc"])

    def test_a_test_camera_is_never_the_kit_drone(self):
        base_station.set_here(46.7712, 23.6236)
        self.camera(MSG_ARM_UP, track_id=3, conf_pct=88)
        base_station.handle_packet(Packet(MSG_STATUS, 2, 1, FLAG_GPS, lat=46.771, lon=23.623, battery_pct=70).pack())
        aid = base_station.STATE["alerts"][0]["id"]
        self.assertTrue(base_station.alert_action(aid, "confirm"))
        self.assertFalse(base_station.alert_action(aid, "kit", 240))
        self.assertTrue(base_station.alert_action(aid, "kit", 2))


if __name__ == "__main__":
    unittest.main()


class DrawnRoute(unittest.TestCase):
    """Traseul desenat in pagina se salveaza separat si nu atinge fisierul de traseu al proiectului."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.original = os.path.join(self.dir.name, "route.geojson")
        with open(self.original, "w") as f:
            json.dump({"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"role": "route"},
                       "geometry": {"type": "LineString", "coordinates": [[23.0, 46.0], [23.2, 46.2]]}}]}, f)
        self.keep = (base_station.DRAWN_PATH, base_station.ROUTE_ORIGINAL, base_station.ROUTE_BYTES,
                     base_station.ROUTE_CENTER, base_station.ROUTE_DRAWN)
        base_station.DRAWN_PATH = os.path.join(self.dir.name, "route.drawn.geojson")
        base_station.ROUTE_ORIGINAL = self.original
        base_station.load_route(self.original)
        self.addCleanup(self.restore)

    def restore(self):
        (base_station.DRAWN_PATH, base_station.ROUTE_ORIGINAL, base_station.ROUTE_BYTES,
         base_station.ROUTE_CENTER, base_station.ROUTE_DRAWN) = self.keep

    def test_save_then_reset(self):
        before = open(self.original, "rb").read()
        original_loop = base_station.ROUTE_BYTES
        rev = base_station.ROUTE_REV
        self.assertTrue(base_station.save_route([[23.6, 46.77], [23.61, 46.771], [23.62, 46.77]]))
        g = json.loads(base_station.ROUTE_BYTES)
        self.assertEqual([f["properties"]["name"] for f in g["features"]], ["Drawn route", "Start / Finish"])
        coords = g["features"][0]["geometry"]["coordinates"]
        self.assertEqual(coords[0], coords[-1])
        self.assertAlmostEqual(base_station.ROUTE_CENTER[0], 23.61)
        self.assertTrue(base_station.ROUTE_DRAWN)
        self.assertEqual(base_station.ROUTE_REV, rev + 1)
        self.assertEqual(open(self.original, "rb").read(), before)               # fisierul proiectului ramane neatins
        self.assertTrue(base_station.reset_route())
        self.assertFalse(os.path.exists(base_station.DRAWN_PATH))
        self.assertEqual(base_station.ROUTE_BYTES, original_loop)

    def test_fleet_continues_forward_across_start(self):
        points = [(0, 0), (3, 0), (3, 4), (0, 0)]
        lengths = [0, 3, 7, 12]
        self.assertEqual(position(points, lengths, 12), (0, 0))
        self.assertEqual(position(points, lengths, 13), (1, 0))
        self.assertFalse(base_station.ROUTE_DRAWN)

    def test_a_loop_gets_one_start_finish_point(self):
        self.assertTrue(base_station.save_route([[23.6, 46.77], [23.61, 46.771], [23.6001, 46.7701]]))
        names = [f["properties"]["name"] for f in json.loads(base_station.ROUTE_BYTES)["features"]]
        self.assertEqual(names, ["Drawn route", "Start / Finish"])

    def test_rejects_what_is_not_a_route(self):
        for coords in ([], [[23.6, 46.77]], [[23.6, 46.77], [200, 46]], [[23.6, 46.77], ["x", 1]], "abc", [[1], [2]],
                       [[23.6, 46.77], [float("nan"), 46]]):
            self.assertFalse(base_station.save_route(coords), coords)
        self.assertFalse(os.path.exists(base_station.DRAWN_PATH))
