"""Teste pentru deciziile operatorului din statia de baza (fara retea, fara harta).   python -m unittest"""
import unittest

import base_station
from link import FLAG_GPS, MSG_FALLEN, MSG_STATUS, Packet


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
        self.assertTrue(self.act("undo"))                    # de la capat
        self.assertEqual(self.alert["status"], "review")
        self.assertFalse(self.alert["ack"])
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


if __name__ == "__main__":
    unittest.main()
