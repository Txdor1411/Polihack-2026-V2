"""Programul de pe drona (Raspberry) sau de pe laptop, pentru dezvoltare.

  python drone_node.py --source 0 --show                      # camera laptopului, fara drona
  python drone_node.py --source picam --base-host 192.168.1.10 # pe Raspberry, cu camera Pi
  python drone_node.py --mav udp:127.0.0.1:14550 --approach    # cu simulatorul ArduPilot
"""
import argparse
import math
import os
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2

import config as C
import control
from link import FLAG_GPS, MSG_FALLEN, MSG_STATUS, MSG_X_SIGN, Packet, SerialLink, UdpLink
from logic import EventDetector, KeypointSmoother, is_lying, is_x_sign, segments_cross

TRACKER_CFG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tracker.yaml")
latest_jpeg = None
jpeg_lock = threading.Condition()


class StreamHandler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path != "/stream":
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
        self.end_headers()
        try:
            while True:
                with jpeg_lock:
                    jpeg_lock.wait(timeout=2)
                    data = latest_jpeg
                if data:
                    self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + data + b"\r\n")
        except (BrokenPipeError, ConnectionError):
            pass


def open_camera(source):
    if source == "picam":
        from picamera2 import Picamera2
        cam = Picamera2()
        cam.configure(cam.create_video_configuration(main={"size": (C.FRAME_W, C.FRAME_H), "format": "RGB888"}))
        cam.start()
        return lambda: cam.capture_array()        # "RGB888" in picamera2 are ordinea BGR, ca OpenCV
    cap = cv2.VideoCapture(int(source) if source.isdigit() else source)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, C.FRAME_W)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, C.FRAME_H)

    def read():
        ok, frame = cap.read()
        return frame if ok else None
    return read


SKELETON = ((5, 6), (5, 7), (7, 9), (6, 8), (8, 10), (5, 11), (6, 12), (11, 12),
            (11, 13), (13, 15), (12, 14), (14, 16), (0, 5), (0, 6))


def draw_skeleton(frame, kpts, kconf, x_now=False):
    """Articulatiile pe care modelul e sigur. Antebratele si incheieturile sunt groase si galbene
    (rosii cat timp semnul X e recunoscut): ele decid semnul."""
    if not kpts:
        return
    seen = [kconf is None or kconf[i] >= C.KPT_CONF for i in range(len(kpts))]
    pts = [(int(x), int(y)) for x, y in kpts]
    arm = (0, 0, 255) if x_now else (0, 255, 255)
    bones = list(SKELETON)
    if x_now and len(pts) > 10 and all(seen[i] for i in (7, 8, 9, 10)) and             not segments_cross(pts[7], pts[9], pts[8], pts[10]):
        # Semn recunoscut, dar modelul a legat incheieturile de coatele de pe aceeasi parte:
        # desenam antebratele incrucisate, cum sunt de fapt.
        bones = [b for b in bones if b not in ((7, 9), (8, 10))] + [(7, 10), (8, 9)]
    for a, b in bones:
        if a < len(pts) and b < len(pts) and seen[a] and seen[b]:
            forearm = a in (7, 8) and b in (9, 10)
            cv2.line(frame, pts[a], pts[b], arm if forearm else (255, 180, 0), 5 if forearm else 2, cv2.LINE_AA)
    for i, pt in enumerate(pts):
        if seen[i]:
            if i in (9, 10):
                cv2.circle(frame, pt, 8, arm, -1, cv2.LINE_AA)
                cv2.circle(frame, pt, 8, (0, 0, 0), 1, cv2.LINE_AA)
            else:
                cv2.circle(frame, pt, 5 if i in (7, 8) else 3, (255, 255, 255), -1, cv2.LINE_AA)


def play_audio(path):
    """Mesaj inregistrat dinainte (fisier .wav), redat pe difuzorul dronei."""
    if os.path.exists(path):
        try:
            subprocess.Popen(["aplay", "-q", path])
        except OSError:
            pass


def main():
    global latest_jpeg
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="0", help="numar de camera, fisier video sau 'picam'")
    ap.add_argument("--model", default=C.MODEL)
    ap.add_argument("--imgsz", type=int, default=C.IMGSZ, help="marimea la care modelul vede imaginea")
    ap.add_argument("--base-host", default=C.BASE_HOST)
    ap.add_argument("--radio", default="", help="port serial al modulului radio (in loc de UDP)")
    ap.add_argument("--mav", default="", help="conexiune MAVLink, ex. /dev/serial0 sau udp:127.0.0.1:14550")
    ap.add_argument("--baud", type=int, default=115200, help="viteza portului serial catre autopilot")
    ap.add_argument("--approach", action="store_true", help="trimite comenzi de apropiere (doar in GUIDED)")
    ap.add_argument("--alt", type=float, default=2.5, help="inaltimea camerei, daca nu vine de la autopilot")
    ap.add_argument("--lat", type=float, default=0.0, help="pozitie pusa manual, cand nu exista GPS")
    ap.add_argument("--lon", type=float, default=0.0)
    ap.add_argument("--show", action="store_true", help="fereastra locala cu imaginea")
    args = ap.parse_args()

    from ultralytics import YOLO
    model = YOLO(args.model, task="pose")
    read = open_camera(args.source)
    link = SerialLink(args.radio) if args.radio else UdpLink(args.base_host, C.BASE_UDP_PORT)
    mav = None
    if args.mav:
        from mav import Mav
        mav = Mav(args.mav, args.baud)
    detector = EventDetector()
    smoother = KeypointSmoother()
    threading.Thread(target=ThreadingHTTPServer(("0.0.0.0", C.STREAM_PORT), StreamHandler).serve_forever,
                     daemon=True).start()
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

        res = model.track(frame, persist=True, imgsz=args.imgsz, conf=C.DET_CONF,
                          tracker=TRACKER_CFG, verbose=False)[0]
        tracks = []
        if res.boxes is not None and res.boxes.id is not None:
            ids = res.boxes.id.int().tolist()
            boxes = res.boxes.xyxy.tolist()
            confs = res.boxes.conf.tolist()
            kxy = res.keypoints.xy.tolist() if res.keypoints is not None else [None] * len(ids)
            kcf = (res.keypoints.conf.tolist() if res.keypoints is not None and res.keypoints.conf is not None
                   else [None] * len(ids))
            for i, tid in enumerate(ids):
                tracks.append({"id": tid, "box": boxes[i], "conf": confs[i], "kconf": kcf[i],
                               "kpts": smoother.update(now, tid, kxy[i], kcf[i])})

        def measure(tr):
            """(distanta m, directie rad, centru x) pentru o persoana."""
            x1, y1, x2, y2 = tr["box"]
            cx = (x1 + x2) / 2
            if is_lying(tr["box"], tr["kpts"], tr["kconf"]):
                dist = control.distance_ground((y1 + y2) / 2, alt)
            else:
                dist = control.distance_standing(y2 - y1)
            return dist, control.bearing_rad(cx), cx

        for ev in detector.update(now, tracks):
            tr = next(t for t in tracks if t["id"] == ev.track_id)
            dist, brg, _ = measure(tr)
            lat, lon, flags = position()
            if dist and (lat or lon) and mav and mav.heading is not None:
                lat, lon = control.offset_latlon(lat, lon, mav.heading, brg, dist)
            seq += 1
            link.send(Packet(MSG_FALLEN if ev.kind == "FALLEN" else MSG_X_SIGN, C.DRONE_ID, seq, flags,
                             ev.track_id, lat, lon, dist or 0.0, math.degrees(brg),
                             mav.battery_pct if mav else 255, int(tr["conf"] * 100)))
            print(f"ALERTA {ev.kind} persoana #{ev.track_id} la {dist or 0:.1f} m")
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
            alert = p and (p.fall_sent or p.x_sent)
            color = (0, 0, 255) if alert else (0, 200, 255) if prog > 0 else (0, 200, 0)
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            draw_skeleton(frame, tr["kpts"], tr["kconf"], is_x_sign(tr["kpts"], tr["kconf"]))
            label = f"#{tr['id']}"
            if p and p.x_sent:
                label += " AJUTOR"
            elif p and p.fall_sent:
                label += " CAZUT"
            elif prog > 0:
                label += f" intins {prog * C.FALL_SECONDS:.0f}/{C.FALL_SECONDS:.0f}s"
            cv2.putText(frame, label, (x1, max(15, y1 - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)
        if cmd_text:
            cv2.putText(frame, cmd_text, (8, C.FRAME_H - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

        ok, jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
        if ok:
            with jpeg_lock:
                latest_jpeg = jpg.tobytes()
                jpeg_lock.notify_all()
        if args.show:
            cv2.imshow("drona", frame)
            if cv2.waitKey(1) & 0xFF == 27:
                break


if __name__ == "__main__":
    main()
