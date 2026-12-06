"""Programul de pe drona (Raspberry) sau de pe laptop, pentru dezvoltare.
Alerte: om cazut (FALLEN), semnul X (X_SIGN) si brat ridicat (ARM_UP).

  python drone_node.py --source 0 --show                      # camera laptopului, fara drona
  python drone_node.py --source picam --base-host 192.168.1.10 # pe Raspberry, cu camera Pi
  python drone_node.py --mav udp:127.0.0.1:14550 --approach    # cu simulatorul ArduPilot
"""
import argparse
import math
import os
import subprocess
import time

import cv2

import config as C
import control
from camera_test import ArmPose, observe_arms
from link import FLAG_GPS, MSG_ARM_UP, MSG_FALLEN, MSG_STATUS, MSG_X_SIGN, Packet, SerialLink, UdpLink
from logic import Event, EventDetector, is_lying, is_x_sign
from video_stream import VideoStream

TRACKER_CFG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tracker.yaml")
KINDS = {"FALLEN": MSG_FALLEN, "X_SIGN": MSG_X_SIGN, "ARM_UP": MSG_ARM_UP}


class ArmSignal:
    """Brat ridicat, tinut C.ARM_SECONDS. Aceeasi citire a bratului ca in camera_test.py (observe_arms), dar cu un
    cronometru care merge si la cele cateva cadre pe secunda de pe Raspberry: cel putin 3 cadre cu bratul sus, fara o
    pauza mai lunga de C.ARM_GAP_S. Dupa ce bratul coboara, acelasi om poate semnala din nou."""

    def __init__(self):
        self.people = {}                 # id -> {"since", "last", "n", "sent"}

    def update(self, now, raised):
        """raised: {id: True daca are acum un brat ridicat}. Intoarce id-urile care tocmai au implinit timpul."""
        fired = []
        for tid, up in raised.items():
            if not up:
                continue
            s = self.people.get(tid)
            if s is None or now - s["last"] > C.ARM_GAP_S:
                s = self.people[tid] = {"since": now, "last": now, "n": 0, "sent": False}
            s["last"] = now
            s["n"] += 1
            if not s["sent"] and s["n"] >= 3 and now - s["since"] >= C.ARM_SECONDS:
                s["sent"] = True
                fired.append(tid)
        for tid in [k for k, s in self.people.items() if now - s["last"] > C.ARM_GAP_S]:
            del self.people[tid]
        return fired

    def state(self, tid):
        """"" = nimic, "hold" = brat sus, inca numaram, "sent" = alerta trimisa."""
        s = self.people.get(tid)
        return "" if s is None else "sent" if s["sent"] else "hold"


def open_camera(source):
    if source == "picam":
        from picamera2 import Picamera2
        cam = Picamera2()
        cam.configure(cam.create_video_configuration(main={"size": (C.FRAME_W, C.FRAME_H), "format": "RGB888"}))
        cam.start()
        return lambda: cam.capture_array()        # "RGB888" in picamera2 are ordinea BGR, ca OpenCV
    def connect():
        cap = cv2.VideoCapture(int(source) if source.isdigit() else source)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, C.FRAME_W)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, C.FRAME_H)
        return cap
    state = {"cap": connect(), "ok_at": time.time(), "retry_at": 0.0}

    def read():
        ok, frame = state["cap"].read()
        now = time.time()
        if ok:
            state["ok_at"] = now
            return frame
        # camera USB scoasa si pusa la loc (cablu miscat in zbor): o deschidem din nou, la 2 secunde
        if now - state["ok_at"] > 2 and now > state["retry_at"]:
            state["retry_at"] = now + 2
            print("Camera nu mai da cadre: o deschid din nou.", flush=True)
            state["cap"].release()
            state["cap"] = connect()
        return None
    return read


def play_audio(path):
    """Mesaj inregistrat dinainte (fisier .wav), redat pe difuzorul dronei."""
    if os.path.exists(path):
        try:
            subprocess.Popen(["aplay", "-q", path])
        except OSError:
            pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="0", help="numar de camera, fisier video sau 'picam'")
    ap.add_argument("--model", default=C.MODEL)
    ap.add_argument("--base-host", default=C.BASE_HOST)
    ap.add_argument("--radio", default="", help="port serial al modulului radio (in loc de UDP)")
    ap.add_argument("--mav", default="", help="conexiune MAVLink, ex. /dev/serial0 sau udp:127.0.0.1:14550")
    ap.add_argument("--approach", action="store_true", help="trimite comenzi de apropiere (doar in GUIDED)")
    ap.add_argument("--alt", type=float, default=2.5, help="inaltimea camerei, daca nu vine de la autopilot")
    ap.add_argument("--lat", type=float, default=0.0, help="pozitie pusa manual, cand nu exista GPS")
    ap.add_argument("--lon", type=float, default=0.0)
    ap.add_argument("--show", action="store_true", help="fereastra locala cu imaginea")
    args = ap.parse_args()

    from ultralytics import YOLO
    model = YOLO(args.model)
    read = open_camera(args.source)
    link = SerialLink(args.radio) if args.radio else UdpLink(args.base_host, C.BASE_UDP_PORT)
    mav = None
    if args.mav:
        from mav import Mav
        mav = Mav(args.mav)
    detector = EventDetector()
    arms = ArmSignal()
    stream = VideoStream(("0.0.0.0", C.STREAM_PORT))
    stream.start()
    print(f"Flux video: http://<adresa-acestui-calculator>:{C.STREAM_PORT}/stream")

    seq = 0
    target = None            # {"id", "kind", "arrived"}
    target_seen = 0.0
    last_status = 0.0

    def position():
        if mav and mav.has_gps():
            return mav.lat, mav.lon, FLAG_GPS
        return args.lat, args.lon, 0

    while True:
        frame = read()
        if frame is None:
            time.sleep(0.05)
            continue
        if frame.shape[1] != C.FRAME_W or frame.shape[0] != C.FRAME_H:
            frame = cv2.resize(frame, (C.FRAME_W, C.FRAME_H))
        now = time.time()
        if mav:
            mav.poll()
        alt = mav.rel_alt if mav and mav.rel_alt and mav.rel_alt > 0.3 else args.alt

        res = model.track(frame, persist=True, imgsz=C.IMGSZ, conf=C.DET_CONF,
                          tracker=TRACKER_CFG, verbose=False)[0]
        tracks = []
        arm_up = {}
        if res.boxes is not None and res.boxes.id is not None:
            ids = res.boxes.id.int().tolist()
            boxes = res.boxes.xyxy.tolist()
            confs = res.boxes.conf.tolist()
            kxy = res.keypoints.xy.tolist() if res.keypoints is not None else [None] * len(ids)
            kcf = (res.keypoints.conf.tolist() if res.keypoints is not None and res.keypoints.conf is not None
                   else [None] * len(ids))
            for i, tid in enumerate(ids):
                tracks.append({"id": tid, "box": boxes[i], "conf": confs[i], "kpts": kxy[i], "kconf": kcf[i]})
            if res.keypoints is not None and res.keypoints.conf is not None:
                seen = observe_arms(res.keypoints.data.cpu().numpy(), boxes)
                # semnul X (ambele brate sus, incrucisate) are alerta lui; aici ramane bratul ridicat simplu
                arm_up = {tid: ArmPose.RAISED in seen[i] and not is_x_sign(kxy[i], kcf[i]) for i, tid in enumerate(ids)}

        def measure(tr):
            """(distanta m, directie rad, centru x) pentru o persoana."""
            x1, y1, x2, y2 = tr["box"]
            cx = (x1 + x2) / 2
            if is_lying(tr["box"], tr["kpts"], tr["kconf"]):
                dist = control.distance_ground((y1 + y2) / 2, alt)
            else:
                dist = control.distance_standing(y2 - y1)
            return dist, control.bearing_rad(cx), cx

        events = detector.update(now, tracks)
        events += [Event("ARM_UP", tid, None, now) for tid in arms.update(now, arm_up)]
        for ev in events:
            tr = next(t for t in tracks if t["id"] == ev.track_id)
            dist, brg, _ = measure(tr)
            lat, lon, flags = position()
            if dist and (lat or lon) and mav and mav.heading is not None:
                lat, lon = control.offset_latlon(lat, lon, mav.heading, brg, dist)
            seq += 1
            link.send(Packet(KINDS[ev.kind], C.DRONE_ID, seq, flags,
                             ev.track_id, lat, lon, dist or 0.0, math.degrees(brg),
                             mav.battery_pct if mav else 255, int(tr["conf"] * 100)))
            print(f"ALERTA {ev.kind} persoana #{ev.track_id} la {dist or 0:.1f} m", flush=True)
            if target is None or target["arrived"]:
                target = {"id": ev.track_id, "kind": ev.kind, "arrived": False}

        # --- apropiere de tinta ---
        cmd_text = ""
        if target:
            tr = next((t for t in tracks if t["id"] == target["id"]), None)
            vx = yaw = 0.0
            if tr:
                target_seen = now
                dist, _, cx = measure(tr)
                vx, yaw, arrived = control.approach_command(cx, dist)
                if arrived and not target["arrived"]:
                    target["arrived"] = True
                    play_audio("mesaj_ajutor.wav")
                cmd_text = f"tinta #{target['id']}  {dist or 0:.1f} m  vx={vx:.2f}  rot={yaw:.2f}"
            elif now - target_seen > 10.0:
                target = None                              # renuntam; urmatoarea alerta alege o tinta noua
            elif now - target_seen > C.TARGET_LOST_S:
                cmd_text = f"tinta #{target['id']} pierduta - stau pe loc"
            if mav and args.approach:
                sent = mav.send_body_velocity(vx, yaw)      # la tinta pierduta trimite zero
                cmd_text += "  [GUIDED]" if sent else "  [nu sunt in GUIDED - nu comand]"

        if now - last_status > C.STATUS_PERIOD_S:
            last_status = now
            lat, lon, flags = position()
            seq += 1
            link.send(Packet(MSG_STATUS, C.DRONE_ID, seq, flags, 0, lat, lon,
                             battery_pct=mav.battery_pct if mav else 255))

        # --- desen ---
        for tr in tracks:
            x1, y1, x2, y2 = map(int, tr["box"])
            prog = detector.lying_progress(tr["id"], now)
            p = detector.people.get(tr["id"])
            arm = arms.state(tr["id"])
            alert = (p and (p.fall_sent or p.x_sent)) or arm == "sent"
            color = (0, 0, 255) if alert else (0, 200, 255) if prog > 0 or arm else (0, 200, 0)
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            label = f"#{tr['id']}"
            if p and p.x_sent:
                label += " AJUTOR"
            elif p and p.fall_sent:
                label += " CAZUT"
            elif arm:
                label += " BRAT SUS" if arm == "sent" else " tine bratul sus"
            elif prog > 0:
                label += f" intins {prog * C.FALL_SECONDS:.0f}/{C.FALL_SECONDS:.0f}s"
            cv2.putText(frame, label, (x1, max(15, y1 - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)
        if cmd_text:
            cv2.putText(frame, cmd_text, (8, C.FRAME_H - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

        stream.publish(frame)
        if args.show:
            cv2.imshow("drona", frame)
            if cv2.waitKey(1) & 0xFF == 27:
                break
    stream.stop()


if __name__ == "__main__":
    main()
