"""Legatura MAVLink cu ArduPilot. NETESTAT pe drona reala: probati intai in simulator (SITL).

Regula de siguranta: scriptul NU armeaza, NU decoleaza si NU schimba modul de zbor.
Trimite viteze doar cat timp pilotul a pus drona in modul GUIDED; pilotul iese din GUIDED
si scriptul nu mai are niciun efect."""
import time

COPTER_MODE_GUIDED = 4
# foloseste doar viteza si viteza de rotire (ignora pozitie, acceleratie, unghi)
_MASK_VEL_YAWRATE = 1 | 2 | 4 | 64 | 128 | 256 | 1024


class Mav:
    def __init__(self, conn, baud=921600):
        from pymavlink import mavutil
        self._mu = mavutil
        self.m = mavutil.mavlink_connection(conn, baud=baud)
        hb = self.m.wait_heartbeat(timeout=30)
        if hb is None:
            print("ATENTIE: niciun semnal de la autopilot in 30 s (verificati firele, portul si viteza)")
        else:
            # Cerem mesajele de care avem nevoie; pe un port fara statie de sol, ArduPilot poate sa nu le trimita.
            for msg_id, hz in ((33, 5), (24, 2), (1, 1)):      # GLOBAL_POSITION_INT, GPS_RAW_INT, SYS_STATUS
                self.m.mav.command_long_send(self.m.target_system, self.m.target_component,
                                             mavutil.mavlink.MAV_CMD_SET_MESSAGE_INTERVAL, 0,
                                             msg_id, int(1e6 / hz), 0, 0, 0, 0, 0)
        self.mode = None
        self.armed = False
        self.lat = self.lon = self.heading = self.rel_alt = None
        self.gps_fix = 0
        self.battery_pct = 255
        self.last_hb = 0.0

    def poll(self):
        """Citeste tot ce a venit. De apelat la fiecare cadru."""
        while True:
            msg = self.m.recv_match(blocking=False)
            if msg is None:
                return
            t = msg.get_type()
            if t == "HEARTBEAT" and msg.get_srcComponent() == 1:      # doar autopilotul, nu statia de sol
                self.mode = msg.custom_mode
                self.armed = bool(msg.base_mode & self._mu.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)
                self.last_hb = time.time()
            elif t == "GLOBAL_POSITION_INT":
                self.lat, self.lon = msg.lat / 1e7, msg.lon / 1e7
                self.rel_alt = msg.relative_alt / 1000.0
                self.heading = msg.hdg / 100.0 if msg.hdg != 65535 else None
            elif t == "GPS_RAW_INT":
                self.gps_fix = msg.fix_type
            elif t == "SYS_STATUS":
                self.battery_pct = msg.battery_remaining if msg.battery_remaining >= 0 else 255

    def can_command(self):
        return self.armed and self.mode == COPTER_MODE_GUIDED and time.time() - self.last_hb < 2.0

    def has_gps(self):
        return self.gps_fix >= 3 and self.lat is not None

    def send_body_velocity(self, vx, yaw_rate):
        """vx inainte (m/s), yaw_rate (rad/s, pozitiv = spre dreapta). Fara efect in afara GUIDED."""
        if not self.can_command():
            return False
        self.m.mav.set_position_target_local_ned_send(
            0, self.m.target_system, self.m.target_component,
            self._mu.mavlink.MAV_FRAME_BODY_NED, _MASK_VEL_YAWRATE,
            0, 0, 0, vx, 0, 0, 0, 0, 0, 0, yaw_rate)
        return True
