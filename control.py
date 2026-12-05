"""Estimarea distantei si comanda de apropiere. Doar biblioteca standard."""
import math

import config as C


def distance_standing(box_h_px):
    """Om in picioare: distanta e invers proportionala cu inaltimea chenarului."""
    if box_h_px <= 1:
        return None
    return C.REF_DIST_M * C.REF_HEIGHT_PX / box_h_px


def distance_ground(y_px, alt_m, frame_h=C.FRAME_H, tilt_deg=C.CAM_TILT_DEG, vfov_deg=C.VFOV_DEG):
    """Distanta pe sol pana la un punct din imagine (merge si pentru om intins).
    y_px = randul din imagine al punctului de pe sol; alt_m = inaltimea dronei."""
    f = (frame_h / 2) / math.tan(math.radians(vfov_deg) / 2)
    depression = math.radians(tilt_deg) + math.atan((y_px - frame_h / 2) / f)
    if depression < math.radians(2):          # punctul e la orizont sau deasupra lui
        return None
    return alt_m / math.tan(depression)


def bearing_rad(cx_px, frame_w=C.FRAME_W, hfov_deg=C.HFOV_DEG):
    """Unghiul tintei fata de directia inainte (pozitiv = dreapta)."""
    f = (frame_w / 2) / math.tan(math.radians(hfov_deg) / 2)
    return math.atan((cx_px - frame_w / 2) / f)


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def approach_command(cx_px, dist_m, frame_w=C.FRAME_W):
    """Intoarce (viteza_inainte m/s, viteza_rotire rad/s, ajuns)."""
    ex = (cx_px - frame_w / 2) / (frame_w / 2)                 # -1..1
    yaw_rate = _clamp(C.KP_YAW * ex, -C.YAW_MAX, C.YAW_MAX)
    if dist_m is None:
        return 0.0, yaw_rate, False
    err = dist_m - C.TARGET_DIST_M
    arrived = err <= C.DIST_TOL_M
    vx = 0.0
    if not arrived and abs(ex) < C.ALIGN_LIMIT:                # intai se aliniaza, apoi inainteaza
        vx = _clamp(C.KP_FWD * err, 0.0, C.V_MAX)              # niciodata inapoi, niciodata peste V_MAX
    if arrived and abs(ex) < 0.1:
        yaw_rate = 0.0
    return vx, yaw_rate, arrived


def offset_latlon(lat, lon, heading_deg, rel_bearing_rad, dist_m):
    """Pozitia estimata a tintei, pornind de la pozitia si orientarea dronei."""
    brg = math.radians(heading_deg) + rel_bearing_rad
    dn, de = dist_m * math.cos(brg), dist_m * math.sin(brg)
    return (lat + math.degrees(dn / 6371000.0),
            lon + math.degrees(de / (6371000.0 * math.cos(math.radians(lat)))))
