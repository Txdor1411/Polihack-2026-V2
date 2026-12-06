"""Statia de baza: primeste pachete (UDP sau port serial), arata harta si alertele in browser.
Doar biblioteca standard.   python base_station.py [--video http://IP_PI:8080/stream] [--serial COM5]"""
import argparse
import gzip
import html
import json
import math
import os
import random
import socket
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import config as C
from link import FLAG_CAMERA_TEST, FLAG_GPS, FLAG_SIM, KIND_NAMES, MSG_STATUS, PACKET_SIZE, Packet

STATE = {"alerts": [], "drones": {}, "raw": []}
LOCK = threading.Lock()
BOOT = time.time()                   # cand a pornit statia: pagina se reincarca singura daca vede alta pornire
VIDEO_URL = ""
VIDEO_RELAY = False                  # --relay-video: pagina ia imaginea de la statie (/video), nu direct de la sursa
DEM_TILES = ""                       # --dem-url: alta sursa de relief (sau una gresita, pentru testul de fallback)
ROUTE_BYTES = None
ROUTE_LEGEND = ""
ROUTE_CENTER = [23.59, 46.77]        # [lon, lat]; inlocuit cu centrul traseului la incarcare
# Traseul desenat in pagina se salveaza separat (fisierul nu intra in git) si nu atinge route.geojson. La pornire statia
# il foloseste pe el, daca exista si nu s-a dat --route; "Use the Original Route" din pagina il sterge.
DRAWN_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "route.drawn.geojson")
ROUTE_ORIGINAL = ""                  # fisierul de traseu cu care a pornit statia
ROUTE_DRAWN = False                  # pe harta e traseul desenat
ROUTE_REV = 0                        # creste la fiecare schimbare de traseu: paginile deschise se incarca din nou
# Locul laptopului pe care merge camera de test (camera_test.py nu trimite pozitie): dat cu --here sau trimis de pagina
# deschisa chiar pe laptop. {"lat", "lon", "acc" (metri sau None), "src" ("browser" | "typed")}. Nu e pozitia alergatorului.
HERE = None


def fill_demo_location(alert):
    """Keep a single synthetic location per demo alert, including restored alerts."""
    if alert.get("simulated_location") or not (alert.get("camera_test") or alert.get("sim")):
        return
    has_position = bool(alert["lat"] or alert["lon"])
    if has_position and alert["dist"] > 0:
        return
    lon, lat = (alert["lon"], alert["lat"]) if has_position else ROUTE_CENTER
    if not alert["dist"]:
        rng = random.Random(f"{alert['drone']}:{alert['id']}:{alert['track']}")
        alert["dist"] = rng.randint(25, 150)
        alert["bearing"] = rng.randrange(360)
    # Project the demo range and compass bearing from the camera or the course centre.
    arc = alert["dist"] / 6371000
    heading, origin = math.radians(alert["bearing"]), math.radians(lat)
    north = math.sin(origin) * math.cos(arc) + math.cos(origin) * math.sin(arc) * math.cos(heading)
    target = math.asin(max(-1, min(1, north)))
    east = math.atan2(math.sin(heading) * math.sin(arc) * math.cos(origin),
                      math.cos(arc) - math.sin(origin) * math.sin(target))
    alert.update(lat=round(math.degrees(target), 7), lon=round((lon + math.degrees(east) + 180) % 360 - 180, 7),
                 gps=False, here="", acc=None, simulated_location=True)


def handle_packet(data, now=None):
    now = now or time.time()
    p = Packet.unpack(data)
    camera_test = bool(p.flags & FLAG_CAMERA_TEST)
    with LOCK:
        # camera de test fara pozitie sta la locul laptopului, daca statia il stie; "here" spune de unde e pozitia
        here = HERE if camera_test and not (p.lat or p.lon) else None
        lat, lon = (here["lat"], here["lon"]) if here else (p.lat, p.lon)
        placed = {"here": here["src"] if here else "", "acc": here["acc"] if here else None}
        STATE["raw"] = ([f"{time.strftime('%H:%M:%S', time.localtime(now))}  {data.hex()}"] + STATE["raw"])[:8]
        drone = STATE["drones"].get(p.drone_id)
        if camera_test and drone and not drone["camera_test"]:
            # The camera reports detections. Only fleet telemetry updates the marker and its last-seen time.
            if not (p.lat or p.lon) and now - drone["seen"] < 6 and (drone["lat"] or drone["lon"]):
                lat, lon = drone["lat"], drone["lon"]
                placed = {"here": "", "acc": None}
        else:
            STATE["drones"][p.drone_id] = {
                "id": p.drone_id, "lat": lat, "lon": lon, "battery": p.battery_pct,
                "gps": bool(p.flags & FLAG_GPS), "sim": bool(p.flags & FLAG_SIM), "camera_test": camera_test, "seen": now,
                **placed}
        if p.kind != MSG_STATUS:
            alert = {
                "id": len(STATE["alerts"]) + 1, "kind": KIND_NAMES.get(p.kind, "?"), "drone": p.drone_id,
                "track": p.track_id, "lat": lat, "lon": lon, "gps": bool(p.flags & FLAG_GPS), **placed,
                "sim": bool(p.flags & FLAG_SIM), "camera_test": camera_test, "dist": p.dist_m, "bearing": p.bearing_deg,
                "conf": p.conf_pct, "time": now, "ack": False,
                # decizia operatorului: "review" (de verificat), "confirmed", "closed" (incheiata) sau "dismissed" (alarma falsa);
                # help = ora la care a notat ca a chemat ajutor (0 = inca nu); kit = drona notata ca trimisa cu trusa
                "status": "review", "help": 0, "kit": None}
            fill_demo_location(alert)
            STATE["alerts"].insert(0, alert)
    return p


def set_here(lat, lon, acc=None, src="browser"):
    """Noteaza locul laptopului statiei, pentru camera de test. Se aplica la pachetele urmatoare: alertele deja primite
    raman cum au venit. Intoarce True daca valorile sunt o pozitie."""
    global HERE
    try:
        lat, lon = float(lat), float(lon)
        acc = None if acc is None else float(acc)
    except (TypeError, ValueError):
        return False
    if not (math.isfinite(lat) and math.isfinite(lon) and abs(lat) <= 90 and abs(lon) <= 180 and (lat or lon)):
        return False
    acc = round(acc) if acc is not None and math.isfinite(acc) and acc >= 0 else None
    with LOCK:
        HERE = {"lat": round(lat, 6), "lon": round(lon, 6), "acc": acc, "src": src}
    return True


def clear_here():
    global HERE
    with LOCK:
        HERE = None
    return True


def drone_assigned(drone):
    return any(a["status"] == "confirmed" and a["kit"] and a["kit"]["drone"] == drone for a in STATE["alerts"])


def alert_action(aid, action, drone=0, now=None):
    """Decizia operatorului pentru alerta `aid`. Statia doar noteaza: nu trimite nimic pe radio si nu comanda nicio drona.
    Intoarce True daca actiunea s-a aplicat."""
    now = now or time.time()
    with LOCK:
        a = next((x for x in STATE["alerts"] if x["id"] == aid), None)
        if a is None:
            return False
        if action == "confirm" and a["status"] == "review":
            a["status"] = "confirmed"
        elif action == "dismiss" and a["status"] == "review":
            a["status"] = "dismissed"
        elif action == "help" and a["status"] in ("review", "confirmed"):    # ruta veche /api/ack: confirma si cheama ajutor
            a.update(status="confirmed", ack=True, help=a["help"] or now)
        elif action == "kit" and a["status"] == "confirmed":
            if a["kit"]:
                return a["kit"]["drone"] == drone
            candidate = STATE["drones"].get(drone)
            if (not candidate or candidate["camera_test"] or now - candidate["seen"] >= 6
                    or not (candidate["lat"] or candidate["lon"]) or not (a["lat"] or a["lon"])):
                return False
            if drone_assigned(drone):
                return False
            a["kit"] = {"drone": drone, "time": now}
        elif action == "close" and a["status"] == "confirmed":
            a["status"] = "closed"
        elif action == "undo" and a["status"] == "closed":
            if a["kit"] and drone_assigned(a["kit"]["drone"]):
                a["kit"] = None
            a["status"] = "confirmed"
        elif action == "undo" and a["status"] == "confirmed" and a["kit"]:
            a["kit"] = None
        elif action == "undo" and a["status"] != "review":
            a.update(status="review", ack=False, help=0, kit=None)
        else:
            return False
    return True


def save_route(coords):
    """Traseul desenat in pagina: lista de [lon, lat]. Il scrie in DRAWN_PATH si il pune pe harta. True daca s-a salvat."""
    global ROUTE_DRAWN, ROUTE_REV
    try:
        pts = [[round(float(c[0]), 6), round(float(c[1]), 6)] for c in coords]
    except (TypeError, ValueError, IndexError):
        return False
    if not 2 <= len(pts) <= 2000 or not all(
            math.isfinite(x) and math.isfinite(y) and abs(x) <= 180 and abs(y) <= 90 for x, y in pts):
        return False
    feats = [{"type": "Feature", "properties": {"role": "route", "name": "Drawn route"},
              "geometry": {"type": "LineString", "coordinates": pts}},
             {"type": "Feature", "properties": {"role": "start", "name": "Start / Finish"},
              "geometry": {"type": "Point", "coordinates": pts[0]}}]
    try:
        with open(DRAWN_PATH + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"type": "FeatureCollection", "features": feats}, f)
        os.replace(DRAWN_PATH + ".tmp", DRAWN_PATH)
    except OSError as e:
        print("traseul desenat nu s-a putut salva:", e)
        return False
    load_route(DRAWN_PATH)
    ROUTE_DRAWN = True
    ROUTE_REV += 1
    return True


def reset_route():
    """Sterge traseul desenat si revine la fisierul cu care a pornit statia."""
    global ROUTE_DRAWN, ROUTE_REV
    try:
        os.remove(DRAWN_PATH)
    except OSError:
        pass
    load_route(ROUTE_ORIGINAL)
    ROUTE_DRAWN = False
    ROUTE_REV += 1
    return True


def udp_listener(port):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("0.0.0.0", port))
    while True:
        data, _ = sock.recvfrom(256)
        try:
            handle_packet(data)
        except ValueError as e:
            print("pachet ignorat:", e)


def serial_listener(port, baud):
    import serial  # pyserial
    ser = serial.Serial(port, baud, timeout=1)
    buf = b""
    while True:
        buf += ser.read(PACKET_SIZE)
        while len(buf) >= PACKET_SIZE:
            handle_packet(buf[:PACKET_SIZE])
            buf = buf[PACKET_SIZE:]


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Runner Safety Base Station</title>
<!-- Statie de baza: pagina servita de base_station.py -->
<meta name="viewport" content="width=device-width, initial-scale=1"><meta name="color-scheme" content="dark">
<!-- pe iPad: Share > Add to Home Screen deschide statia pe tot ecranul, fara barele Safari -->
<meta name="apple-mobile-web-app-capable" content="yes"><meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black"><meta name="apple-mobile-web-app-title" content="Base Station"><meta name="theme-color" content="#1b1c1f">
__HEAD_EXTRA__
<style>
:root{--card:rgba(11,12,15,.34);--tile:rgba(255,255,255,.075);--fill:rgba(255,255,255,.14);--hair:rgba(255,255,255,.1);
/* Liquid Glass: sticla inchisa, translucida, peste harta. Panourile (cu text) sunt mai dense decat butoanele. Valorile sunt
   alese ca textul secundar sa pastreze contrast 4.5:1 si peste harta cea mai deschisa (stilul "Map"). */
--lg-panel:linear-gradient(180deg,rgba(46,47,53,.7),rgba(30,31,36,.76));--lg-panel-fx:blur(28px) saturate(1.8) brightness(.6);
--lg-ctl:linear-gradient(180deg,rgba(70,72,80,.58),rgba(44,45,52,.64));--lg-ctl-fx:blur(14px) saturate(1.9) brightness(.5);
--lg-rim:rgba(255,255,255,.14);--lg-shine:inset 0 1px 0 rgba(255,255,255,.3),inset 0 -1px 0 rgba(255,255,255,.08),inset 0 0 16px rgba(255,255,255,.04);
--text:#fff;--text2:#c4c4cc;--text3:#dcdce2;--accent:#60a0f8;--accent-ink:#0a1a2f;--wash:rgba(96,160,248,.18);--wash-text:#8cbbfa;--wash-sub:#b9c6da;
--review:#f7e674;--review-ink:#1c1b10;--alarm:#d23c45;--warn:#ffa0a6;--done:#6fdb8c;--done-wash:rgba(111,219,140,.14);--done-sub:#c3e6cd;
--pill:#47474c;--pill-text:#e4e4e9;--glass-edge:rgba(255,255,255,.16);
--pip:clamp(200px,24vw,300px);--ease:cubic-bezier(.16,1,.3,1);
--font:-apple-system,BlinkMacSystemFont,"SF Pro Text",Inter,"Segoe UI",Roboto,sans-serif;--mono:ui-monospace,"SF Mono",Menlo,Consolas,monospace}
*{box-sizing:border-box;scrollbar-width:thin;scrollbar-color:rgba(255,255,255,.3) transparent}
[hidden]{display:none!important}
#startup{position:fixed;inset:0;z-index:100;display:grid;place-content:center;justify-items:center;
 background:radial-gradient(ellipse at center,#1c3441 0%,#101d27 46%,#0b141c 100%);
 color:#bcd3de;pointer-events:none;transition:opacity .16s ease-out}
#startup:not(.done){pointer-events:auto}
#startup.done{opacity:0}
#startup img{width:clamp(210px,30vw,310px);height:auto;filter:grayscale(1) invert(1) blur(.4px) brightness(65) contrast(2.6);mix-blend-mode:screen}
#startup small{font:500 13px/1.5 var(--font);letter-spacing:.04em}
#startup .track{width:72px;height:2px;margin-top:14px;overflow:hidden;background:#314958;border-radius:2px}
#startup .track::after{content:"";display:block;width:45%;height:100%;background:#a3dcf8;animation:load-sweep 1.15s ease-in-out infinite alternate}
@keyframes load-sweep{to{transform:translateX(122%)}}
html,body{height:100%}
html{-webkit-tap-highlight-color:transparent;-webkit-text-size-adjust:100%;touch-action:manipulation}
button,summary,#tabs{-webkit-user-select:none;user-select:none;-webkit-touch-callout:none}
body{margin:0;overflow:hidden;background:#1b1c1f;color:var(--text);font:14px/1.35 var(--font);font-variant-numeric:tabular-nums;-webkit-font-smoothing:antialiased}
h1,h2,h3,p,figure,ul{margin:0;padding:0}
button{font:inherit;color:inherit;border:0;padding:0;background:none;cursor:pointer;text-align:inherit;
 transition:filter .18s var(--ease),transform .18s var(--ease),background-color .18s var(--ease)}
button:hover:not(:disabled){filter:brightness(1.14)}button:active:not(:disabled){transform:scale(.97)}button:disabled{cursor:not-allowed}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
::selection{background:rgba(96,160,248,.45)}
.vh{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
.i{width:18px;height:18px;flex:none;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.u{font-size:11px;font-weight:700;letter-spacing:.04em;margin-left:2px}
.tag{flex:none;padding:2px 7px;border-radius:999px;background:var(--fill);color:var(--pill-text);font-size:11px;font-weight:700;letter-spacing:.04em}
.pill{flex:none;padding:4px 10px;border-radius:999px;background:var(--fill);color:var(--pill-text);font-size:12px;font-weight:700;white-space:nowrap}
.pill.review{background:var(--review);color:var(--review-ink)}.pill.confirmed{background:var(--alarm);color:#fff}
.pill.closed{background:rgba(111,219,140,.16);color:var(--done)}
.round{width:44px;height:44px;flex:none;border-radius:50%;background:var(--fill);box-shadow:inset 0 1px 0 rgba(255,255,255,.2);display:flex;align-items:center;justify-content:center}
/* --- Liquid Glass --- */
.glass,#tabs,#mapctl .maplibregl-ctrl-group{background:var(--lg-ctl);border:1px solid var(--lg-rim);-webkit-backdrop-filter:var(--lg-ctl-fx);backdrop-filter:var(--lg-ctl-fx);
 box-shadow:0 10px 28px rgba(0,0,0,.34),0 1px 3px rgba(0,0,0,.28),var(--lg-shine)}
.sheet,.menu,.notice,.pip.none{background:var(--lg-panel);border:1px solid var(--lg-rim);-webkit-backdrop-filter:var(--lg-panel-fx);backdrop-filter:var(--lg-panel-fx)}
/* muchia de sticla: un inel subtire, luminat in coltul de sus-stanga si in cel de jos-dreapta */
.sheet::after,.glass::after,#tabs::after,.menu::after,.notice::after,.pip.none::after{content:"";position:absolute;inset:-1px;border-radius:inherit;padding:1px;pointer-events:none;
 background:linear-gradient(145deg,rgba(255,255,255,.55),rgba(255,255,255,.1) 26%,rgba(255,255,255,0) 50%,rgba(255,255,255,.06) 76%,rgba(255,255,255,.3));
 -webkit-mask:linear-gradient(#000 0 0) content-box,linear-gradient(#000 0 0);-webkit-mask-composite:xor;mask:linear-gradient(#000 0 0) content-box exclude,linear-gradient(#000 0 0)}
.badge{position:absolute;top:-4px;right:-4px;min-width:20px;height:20px;padding:0 6px;border-radius:10px;background:var(--review);color:var(--review-ink);
 font-size:12px;font-weight:700;display:flex;align-items:center;justify-content:center}
code{font:12px var(--mono);color:var(--text3)}
/* --- asezare: harta pe tot ecranul, panourile stau peste ea --- */
#map{position:fixed;inset:0;background:#c9bb9d}                /* si pe tableta harta ramane intreaga, sub panoul de sticla */
#ui{position:fixed;inset:0;display:flex;gap:16px;padding:16px;pointer-events:none}
.sheet{position:relative;pointer-events:auto;min-height:0;display:flex;flex-direction:column;gap:14px;padding:16px;
 border-radius:28px;box-shadow:0 20px 56px rgba(0,0,0,.42),0 2px 6px rgba(0,0,0,.25),var(--lg-shine);container-type:inline-size}
#fleet{flex:0 0 clamp(248px,22vw,300px);align-self:flex-start;max-height:calc(100% - 78px)}
#alerts{flex:0 0 392px;align-self:flex-start;max-height:100%}
.shead{flex:none;display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:center;gap:14px 12px}
.shead h2{margin-left:4px;font-size:22px;font-weight:700;letter-spacing:-.01em}
.stats{grid-column:1/-1;display:flex;align-items:stretch;gap:13px;padding:0 4px 12px;border-bottom:1px solid var(--hair)}
.stats b{display:block;font-size:19px;font-weight:600;white-space:nowrap}.stats small{display:block;color:var(--text2);font-size:13px}
.stats i{flex:none;width:1px;background:rgba(255,255,255,.12)}.stats .stale b{color:var(--warn)}
.scroll{flex:1 1 auto;min-height:0;overflow-y:auto;overscroll-behavior:contain;display:flex;flex-direction:column;gap:14px;
 margin:0 -16px -16px;padding:2px 16px 16px;border-radius:0 0 27px 27px}
/* --- carduri si randuri --- */
.card{flex:none;background:var(--card);border-radius:20px;padding:14px;display:flex;flex-direction:column;gap:12px}
.card.sel{box-shadow:0 0 0 2px var(--accent)}
.head{display:flex;align-items:center;gap:12px;width:100%;border-radius:12px}
.head .top{display:flex;align-items:center;justify-content:space-between;gap:8px}.head .top .nm{flex:1;min-width:0}
.ico{width:38px;height:38px;flex:none;border-radius:11px;display:flex;align-items:center;justify-content:center;background:var(--fill);color:var(--pill-text)}
.ico .i{width:20px;height:20px}
.ico.review{background:var(--review);color:var(--review-ink)}.ico.confirmed{background:var(--alarm);color:#fff}
.ico.ok,.ico.closed{background:rgba(111,219,140,.16);color:var(--done)}
.tt{flex:1;min-width:0;display:flex;flex-direction:column;gap:2px}
.nm{font-size:17px;font-weight:600;display:flex;align-items:center;flex-wrap:wrap;gap:2px 8px}.nm .n{color:var(--text2);font-weight:400}
.meta{color:var(--text2);font-size:13px}.meta .i{width:15px;height:15px;vertical-align:-3px;margin-right:5px}
.meta .bar{display:inline-block;width:1px;height:12px;margin:0 8px;vertical-align:-1px;background:rgba(255,255,255,.18)}
.meta .warn{color:var(--review)}.meta .bad{color:var(--warn)}
.meta.fl{display:flex;flex-wrap:wrap;column-gap:17px;row-gap:3px;overflow:hidden}
.meta.fl .seg{position:relative;margin-left:-17px;padding-left:17px;white-space:nowrap}
.meta.fl .seg::before{content:"";position:absolute;left:8px;top:50%;width:1px;height:12px;margin-top:-6px;background:rgba(255,255,255,.18)}
.history-toggle{width:100%;text-align:left;min-height:44px;background:transparent;color:var(--text2);font-weight:600}.tiles{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.tile{min-width:0;background:var(--tile);border-radius:12px;padding:9px 12px}
.tile b{display:block;font-size:17px;font-weight:600}.tile small{display:block;color:var(--text2);font-size:12.5px;overflow-wrap:anywhere}
.coords b{overflow-wrap:anywhere;font-variant-numeric:tabular-nums}.tile small.nw{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.note{color:var(--text3);font-size:13px}
p,.step small,.pip-msg,.notice{text-wrap:pretty}
.acts{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.btn{min-height:46px;padding:0 16px;border-radius:999px;background:var(--fill);box-shadow:inset 0 1px 0 rgba(255,255,255,.18);color:#fff;font-size:15px;font-weight:600;text-align:center}
.btn.pri{background:linear-gradient(180deg,#7ab2fa,#5797f6);box-shadow:inset 0 1px 0 rgba(255,255,255,.5),inset 0 -1px 0 rgba(0,0,0,.14),0 5px 14px rgba(0,0,0,.3);
 color:var(--accent-ink);font-weight:700}
.btn.sm{min-height:44px;padding:0 18px;font-size:14px}
.foot{display:flex;align-items:center;justify-content:space-between;gap:8px}
#draw{grid-area:1/1/2/2;justify-self:center;align-self:start;z-index:2;max-width:100%;flex-wrap:wrap;padding:10px 10px 10px 18px;border-radius:26px;
 display:flex;align-items:center;gap:14px;box-shadow:0 10px 28px rgba(0,0,0,.34),var(--lg-shine);pointer-events:auto}
#draw[hidden]{display:none}#draw b{display:block;font-size:15px;font-weight:600}#draw small{display:block;color:var(--text3);font-size:13px;font-variant-numeric:tabular-nums}
#draw .acts{display:flex;gap:6px}#draw .btn:disabled{opacity:.45}
body.drawing .maplibregl-canvas{cursor:crosshair}body.embed #draw{display:none}
#routeacts{flex:none;display:flex;flex-wrap:wrap;gap:0 8px;margin-top:-8px}#routeacts:empty{display:none}
.dispatch{display:grid;gap:4px}.dispatch .btn:disabled{opacity:.5}
.step{width:100%;min-height:56px;padding:8px 14px;border-radius:16px;background:var(--wash);color:var(--wash-text);display:flex;align-items:center;gap:12px}
.step .i{width:20px;height:20px}.step>span{min-width:0;display:flex;flex-direction:column}
.step b{font-size:15px;font-weight:600;display:flex;align-items:center;gap:8px}.step small{font-size:12.5px;color:var(--wash-sub)}
.step.done{background:var(--done-wash);color:var(--done)}.step.done small{color:var(--done-sub)}
.step.off{background:var(--tile);color:var(--text2)}.step.off small{color:var(--text2)}
.link{align-self:flex-start;flex:none;min-height:44px;padding:0 6px;border-radius:8px;color:var(--wash-text);font-size:14px;font-weight:600}
.sec{flex:none;margin:6px 0 -4px 4px;font-size:19px;font-weight:700}
.group{flex:none;background:var(--card);border-radius:20px;overflow:hidden}
.row{position:relative;width:100%;min-height:64px;padding:10px 14px;display:flex;align-items:center;gap:12px}
.row+.row::before{content:"";position:absolute;left:60px;right:0;top:0;height:1px;background:var(--hair)}
.row:focus-visible{outline-offset:-2px;border-radius:20px}
.row .nm{font-size:16px}.row .ico{width:34px;height:34px;border-radius:10px}.row .ico .i{width:18px;height:18px}
.row.sel{background:rgba(96,160,248,.16)}.row.sel .meta{color:var(--wash-sub)}
.row .go{color:#9a9aa2}.row .chk{color:var(--wash-text)}
.num{width:34px;height:34px;flex:none;border-radius:50%;background:var(--accent);color:var(--accent-ink);font-weight:700;display:flex;align-items:center;justify-content:center}
.num.off{background:var(--fill);color:var(--pill-text)}
.empty{flex:none;background:var(--card);border-radius:20px;padding:28px 20px;display:flex;flex-direction:column;align-items:center;gap:8px;text-align:center}
.empty h3{font-size:17px;font-weight:600}.empty p{max-width:34ch;color:var(--text2);font-size:14px}
.empty.soft{align-items:flex-start;padding:18px 20px;gap:4px;text-align:left}.empty.soft h3{font-size:16px}
.okc{width:44px;height:44px;flex:none;border-radius:50%;background:rgba(111,219,140,.16);color:var(--done);display:flex;align-items:center;justify-content:center}
.okc .i{width:22px;height:22px}.okc.idle{background:var(--tile);color:var(--text2)}
.clear{flex:none;display:flex;align-items:center;gap:12px;padding:10px 14px;border-radius:20px;background:var(--card);color:var(--text3);font-size:14px}
.clear .okc{width:34px;height:34px}.clear .okc .i{width:18px;height:18px}
.legend{flex:none;list-style:none;display:grid;gap:8px;padding:2px 6px 0;color:var(--text2);font-size:13px}
.legend li{display:flex;align-items:center;gap:10px}
.lg{flex:none;width:14px;height:14px;margin:0 4px;border-radius:50%;border:2px solid #fff;background:var(--accent)}
.lg.r{background:var(--review)}.lg.c{background:var(--alarm)}
.lg.route{width:22px;height:5px;margin:0;border:0;border-radius:3px;background:#e8692b}
svg.lg{width:22px;height:7px;margin:0;border:0;border-radius:0;background:none}
.radio{flex:none;padding:0 6px;color:var(--text2);font-size:13px}
.radio summary{min-height:44px;display:flex;align-items:center;gap:6px;cursor:pointer;border-radius:8px}
.radio summary::before{content:"";width:6px;height:6px;border:solid currentColor;border-width:0 2px 2px 0;transform:rotate(-45deg);transition:transform .18s var(--ease)}
.radio[open] summary::before{transform:rotate(45deg)}.radio summary::-webkit-details-marker{display:none}
pre{margin:4px 0 2px;padding:8px 10px;border-radius:12px;background:var(--card);color:var(--text3);font:11px/1.5 var(--mono);white-space:pre-wrap;word-break:break-all}
/* --- zona libera a hartii: mesaje, butoanele hartii, scara, atribuirea, video --- */
#stage{flex:1 1 0;min-width:0;container:stage/inline-size;display:grid;grid-template-columns:minmax(0,1fr) auto;grid-template-rows:auto minmax(0,1fr) auto;gap:12px}
#s-notes,#s-right,#s-foot,#mapctl{display:flex;flex-direction:column;gap:10px;pointer-events:none}
#s-notes>*,#s-right>*,#s-foot>*,#mapctl>*,#video{pointer-events:auto}#s-right>#mapctl{pointer-events:none}
#s-notes{grid-area:1/1/2/2;align-items:flex-start;min-width:0}
#s-right{grid-area:1/2/3/3;align-items:center}#mapctl{align-items:center}
#s-foot{position:fixed;z-index:6;left:max(12px,env(safe-area-inset-left));bottom:max(12px,env(safe-area-inset-bottom));align-items:flex-start;gap:6px;max-width:min(360px,calc(100vw - 24px))}
#video{grid-area:3/1/4/3;align-self:end;justify-self:end}
.ctl{position:relative;width:48px;height:48px;flex:none;border-radius:50%;display:flex;align-items:center;justify-content:center}
.ctl .i{width:20px;height:20px}.ctl:disabled{color:#8a8a92}
.ctl-wrap{position:relative}
.ctl-group{position:relative;display:flex;flex-direction:column;border-radius:24px}
.ctl-group button{width:46px;height:48px;border-radius:24px 24px 0 0;display:flex;align-items:center;justify-content:center;font-size:15px;font-weight:700}
.ctl-group button .i{width:20px;height:20px}.ctl-group button:focus-visible{outline-offset:-3px}
.ctl-group button+button{border-top:1px solid var(--hair);border-radius:0 0 24px 24px}
#b3d{color:var(--text3)}#b3d[aria-pressed=true]{color:#b4d3fc}#b3d:disabled{color:#77777f}
.menu{position:absolute;right:58px;top:0;min-width:172px;padding:6px;display:grid;gap:2px;border-radius:18px;box-shadow:0 16px 40px rgba(0,0,0,.45),var(--lg-shine)}
.menu button{min-height:44px;padding:0 12px;border-radius:12px;display:flex;align-items:center;justify-content:space-between;gap:12px;font-size:15px;font-weight:500}
.menu button .i{visibility:hidden}.menu button[aria-checked=true]{background:rgba(96,160,248,.32);color:#fff}
.menu button[aria-checked=true] .i{visibility:visible}.menu button:disabled{color:#8a8a92}
.notice{position:relative;max-width:440px;padding:12px 16px;border-radius:18px;box-shadow:0 10px 28px rgba(0,0,0,.34),var(--lg-shine);
 display:flex;align-items:center;gap:12px}
.notice .i{width:20px;height:20px;color:var(--review)}.notice.bad .i{color:var(--warn)}
.notice b{display:block;font-size:15px;font-weight:600}.notice small{display:block;color:var(--text3);font-size:13px}
.pip{position:relative;width:var(--pip);aspect-ratio:4/3;border-radius:20px;overflow:hidden;background:#131416;border:1px solid var(--glass-edge);
 box-shadow:0 16px 40px rgba(0,0,0,.45);transition:width .32s var(--ease)}
.pip.big{width:min(100%,640px)}
.pip img{display:block;width:100%;height:100%;object-fit:contain}
.pip .chip{position:absolute;left:10px;top:10px;padding:3px 9px;border-radius:999px;background:rgba(24,25,29,.6);border:1px solid rgba(255,255,255,.18);
 -webkit-backdrop-filter:blur(10px) saturate(1.6) brightness(.6);backdrop-filter:blur(10px) saturate(1.6) brightness(.6);font-size:11px;font-weight:700;letter-spacing:.04em}
.pip .ctl{position:absolute;right:8px;bottom:8px;width:44px;height:44px}
.pip-msg{position:absolute;inset:0;padding:16px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:4px;text-align:center;
 color:var(--text2);font-size:13px;background:#131416}
.pip-msg b{color:#fff;font-size:15px;font-weight:600}
.pip.none{aspect-ratio:auto;overflow:visible;box-shadow:0 10px 28px rgba(0,0,0,.34),var(--lg-shine)}
.pip.none .pip-msg{position:static;padding:14px 16px;align-items:flex-start;text-align:left;background:none}
.pip.down img,.pip.down .chip,.pip.down .ctl{display:none}
/* --- controalele MapLibre mutate in zona libera --- */
#s-foot .maplibregl-ctrl{margin:0;float:none}
#s-foot .maplibregl-ctrl-scale{margin-left:2px;padding:0 6px;background:rgba(34,35,39,.8);border:2px solid #fff;border-top:0;color:#fff;font:600 11px/1.7 var(--font)}
#s-foot .maplibregl-ctrl-attrib{background:rgba(34,35,39,.88);border-radius:12px;color:var(--text3);font:12px/1.45 var(--font)}
#s-foot .maplibregl-ctrl-attrib a{color:var(--text3);text-decoration:underline;text-underline-offset:2px}
#s-foot .maplibregl-ctrl-attrib.maplibregl-compact{min-height:24px;padding:0 24px 0 0}
#s-foot .maplibregl-ctrl-attrib.maplibregl-compact-show{padding:4px 30px 4px 10px}
#s-foot .maplibregl-ctrl-attrib-button{top:0;right:0;background-color:transparent;filter:invert(1)}
#s-foot .maplibregl-ctrl-attrib-button::before{content:"";position:absolute;inset:-10px}
#mapctl .maplibregl-ctrl{margin:0;float:none}
#mapctl .maplibregl-ctrl-group{border-radius:50%;overflow:hidden}#mapctl .maplibregl-ctrl-group button{background:transparent}
#mapctl .maplibregl-ctrl-group button{width:46px;height:46px}#mapctl .maplibregl-ctrl-icon{filter:invert(1)}
/* --- markere pe harta --- */
.mk{position:relative;cursor:pointer}
.mk i{position:relative;box-sizing:border-box;width:34px;height:34px;border-radius:50%;border:3px solid #fff;background:var(--accent);color:var(--accent-ink);
 font:700 14px/1 var(--font);display:flex;align-items:center;justify-content:center;box-shadow:0 4px 12px rgba(0,0,0,.45);transition:transform .2s var(--ease)}
.mk.pt span{position:absolute;white-space:nowrap;padding:2px 8px;border-radius:999px;
 background:rgba(34,35,39,.92);border:1px solid rgba(255,255,255,.14);color:#fff;font:600 11px/1.45 var(--font);letter-spacing:.02em}
.mk.lost i{background:var(--pill);color:var(--pill-text);border-style:dashed}
.mk.review i{background:var(--review);color:var(--review-ink);box-shadow:0 4px 12px rgba(0,0,0,.45),0 0 0 8px rgba(247,230,116,.35)}
.mk.confirmed i{background:var(--alarm);color:#fff;box-shadow:0 4px 12px rgba(0,0,0,.45),0 0 0 8px rgba(210,60,69,.4)}
.mk.dismissed i,.mk.closed i{width:28px;height:28px;border-width:2px;background:var(--pill);color:var(--pill-text)}
.mk.review i::after{content:"";position:absolute;inset:-3px;border-radius:50%;border:2px solid var(--review);animation:ping 1.9s var(--ease) infinite}
@keyframes ping{from{transform:scale(1);opacity:.9}to{transform:scale(2.3);opacity:0}}
.mk.sel i{transform:scale(1.1);box-shadow:0 4px 12px rgba(0,0,0,.45),0 0 0 3px #0a1a2f,0 0 0 7px var(--accent)}
.drone-marker{border-radius:50%}
.mk.drone{width:44px;height:44px;display:grid;place-items:center}
.mk.drone i{width:34px;height:34px;background:#10273a;color:#c5edff;border:2px solid #8ccfff}
.mk.drone .i{width:22px;height:22px}
.drone-number{position:absolute;right:-7px;bottom:-6px;min-width:17px;height:17px;padding:0 3px;display:grid;place-items:center;
 border:1px solid #20384b;border-radius:8px;background:#d3edff;color:#10273a;font:750 11px/1 var(--font)}
.drone-wave{position:absolute;inset:5px;border:2px solid #9edfff;border-radius:50%;opacity:0;pointer-events:none}
.mk.drone.sel i{background:#195078;color:white;border-color:white;box-shadow:0 0 0 3px #227fb7,0 3px 9px #10273a}
@media (prefers-reduced-motion:reduce){.drone-wave{display:none}}
.mk.pt{cursor:default}.mk.pt i{width:13px;height:13px;background:#fff;border:3px solid #1f2421;box-shadow:0 2px 5px rgba(0,0,0,.4)}
.mk.pt span{left:20px;top:50%;transform:translateY(-50%);padding:3px 9px;font-size:12px}
.mk.pt.flip span{left:auto;right:20px}
/* --- bara de file (doar pe ecrane inguste) --- */
#tabs{display:none;position:fixed;z-index:5;left:50%;bottom:16px;transform:translateX(-50%);gap:4px;padding:6px;border-radius:36px}
/* fila aleasa: o lentila de sticla care aluneca de la o fila la alta (--tab = 0, 1, 2) */
#tabs::before{content:"";position:absolute;left:6px;top:6px;bottom:6px;width:104px;border-radius:30px;transform:translateX(calc(var(--tab,0)*108px));
 background:linear-gradient(180deg,rgba(255,255,255,.22),rgba(255,255,255,.1));box-shadow:inset 0 1px 0 rgba(255,255,255,.5),inset 0 -1px 0 rgba(255,255,255,.12),0 4px 12px rgba(0,0,0,.22);
 transition:transform .42s var(--ease)}
#tabs button{position:relative;width:104px;height:56px;border-radius:30px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:2px;
 color:rgba(255,255,255,.8);font-size:12px;font-weight:600;transition:color .25s var(--ease),transform .18s var(--ease)}
#tabs button .i{width:22px;height:22px}#tabs button.on{color:#fff}
#tabs .badge{top:4px;right:20px}
@container (min-width:560px){
 .stats{grid-column:2;grid-row:1;padding:0;border:0}
 .tiles{grid-template-columns:repeat(4,minmax(0,1fr))}
}
@media (min-width:960px){
 #video{transform:translateX(var(--camera-shift,0px))}
 body.fleet-off #fleet,body.alerts-off #alerts,body:not(.fleet-off) #open-fleet,body:not(.alerts-off) #open-alerts{display:none}
}
@media (max-width:959px){
 :root{--sheet-h:56vh;--pip:clamp(170px,30vw,260px)}
 @supports (height:1dvh){:root{--sheet-h:56dvh}}
 #ui{display:block;padding:0}
 #stage{position:absolute;left:12px;right:12px;top:12px;bottom:calc(var(--sheet-h) + 12px)}
 body[data-tab=map] #stage{bottom:104px}
 .sheet{position:absolute;left:8px;right:8px;bottom:0;height:var(--sheet-h);max-height:none;padding:18px 18px 0;border-bottom:0;border-radius:30px 30px 0 0;
  box-shadow:0 -12px 40px rgba(0,0,0,.35),var(--lg-shine)}
 body:not([data-tab=fleet]) #fleet,body:not([data-tab=alerts]) #alerts{display:none}
 .scroll{margin:0 -18px;padding:2px 18px 108px;border-radius:0}
 .collapse,#open-fleet,#open-alerts{display:none}
 #video{grid-area:1/1/2/2;align-self:start;justify-self:start}
 #s-notes{grid-area:2/1/3/2}#s-foot{max-width:100%}
 #tabs{display:flex}
}
/* fara sticla: browser fara backdrop-filter sau "Reduce Transparency" pornit in sistem -> aceleasi panouri, opace */
@supports not ((backdrop-filter:blur(1px)) or (-webkit-backdrop-filter:blur(1px))){:root{--lg-panel:#222327;--lg-ctl:#3c3d43;--card:#2c2c2e;--tile:#343338}}
@media (prefers-reduced-transparency:reduce){:root{--lg-panel:#222327;--lg-ctl:#3c3d43;--lg-panel-fx:none;--lg-ctl-fx:none;--card:#2c2c2e;--tile:#343338}
 .pip .chip{background:#18191d;-webkit-backdrop-filter:none;backdrop-filter:none}}
/* --- nota de alerta noua: cat timp panoul de alerte nu se vede, o alerta noua creste din clopotel ca un card mic de sticla,
   cu aceleasi doua decizii ca in panou; dupa 12 secunde se strange la loc (alerta ramane in panou) --- */
#s-right{position:relative}#open-alerts{z-index:1}
#toast{position:absolute;z-index:0;top:0;right:calc(100% + 12px);width:min(344px,calc(100vw - 108px));padding:12px;border-radius:26px;
 background:var(--lg-panel);border:1px solid var(--lg-rim);-webkit-backdrop-filter:var(--lg-panel-fx);backdrop-filter:var(--lg-panel-fx);
 box-shadow:0 20px 56px rgba(0,0,0,.42),0 2px 6px rgba(0,0,0,.25),var(--lg-shine);
 transform-origin:calc(100% + 36px) 24px;transform:scale(.02);visibility:hidden;
 transition:transform .24s cubic-bezier(.5,0,.9,.3),visibility 0s .24s}
#s-right>#toast{pointer-events:none}
/* deschiderea: acelasi arc amortizat critic ca in aplicatia de tableta (porneste lin, nu trece de marimea ei);
   browserele fara linear() raman pe curba obisnuita */
#toast.on{transform:none;visibility:visible;transition:transform .42s var(--ease),visibility 0s;
 transition:transform .5s linear(0,.062,.193,.341,.479,.598,.696,.773,.832,.877,.911,.936,.954,.967,.976,.983,.988,.992,.994,.996,1),visibility 0s}
#s-right>#toast.on{pointer-events:auto}
#toast-in{display:flex;flex-direction:column;gap:10px;opacity:0;transition:opacity .1s}
#toast.on #toast-in{opacity:1;transition:opacity .26s .12s}
#toast.sw #toast-in{animation:toast-swap .28s var(--ease)}
@keyframes toast-swap{from{opacity:0}}
#toast .th{display:flex;align-items:center;gap:12px;width:100%;min-height:44px;text-align:left;border-radius:12px}
#toast .nm{flex-wrap:nowrap;white-space:nowrap;overflow:hidden}
#toast .go{color:#9a9aa2}#toast .go .i{width:18px;height:18px}
#toast .tm{color:var(--text3);font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-variant-numeric:tabular-nums}
#toast .tm{color:var(--text2);text-align:center}
#open-alerts.ring{animation:bell-ring .57s var(--ease)}
@keyframes bell-ring{26%{transform:scale(1.16)}}
@media (max-width:959px){#toast{transform-origin:100% 0}} /* fara clopotel sus (filele sunt jos): creste din coltul ei */
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
/* embed (?embed=1 sau WebView-ul aplicatiei de tableta): ramane harta cu ce sta pe ea (note, scara, atribuire, video);
   panourile, filele si butoanele hartii sunt desenate de aplicatie, care spune paginii cat loc liber are (--emb-*) */
body.embed{-webkit-user-select:none;user-select:none;-webkit-touch-callout:none;touch-action:none}
body.embed #fleet,body.embed #alerts,body.embed #tabs,body.embed #open-fleet,body.embed #open-alerts,body.embed #mapctl,body.embed #toast{display:none!important}
body.embed #stage{position:fixed!important;left:var(--emb-l,12px)!important;right:var(--emb-r,12px)!important;top:var(--emb-t,12px)!important;bottom:var(--emb-b,12px)!important}
/* coloana butoanelor hartii ramane rezervata (butoanele aplicatiei stau peste ea); notele coboara sub butonul "Fleet" al aplicatiei */
body.embed #s-right{min-width:48px}
@media (max-width:600px){#tabs{bottom:76px}.scroll{padding-bottom:176px}body[data-tab=map] #stage{bottom:156px}}
body.embed #s-notes{margin-top:var(--emb-n,0px)}
</style></head><body class="__BODY_CLASS__">
<div id="startup" role="status"><img src="/halo.png" width="580" height="194" alt="HALO"><small>Loading map</small><div class="track" aria-hidden="true"></div></div>
<h1 class="vh">Runner Safety Base Station</h1>
<div class="vh" role="status" id="say"></div>
<div id="map"></div>
<main id="ui">
<section class="sheet" id="fleet" aria-labelledby="h-fleet">
<header class="shead"><h2 id="h-fleet">Fleet</h2>
<button class="round collapse" aria-label="Collapse fleet panel" title="Collapse" onclick="panel('fleet',false)"><svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M15 6l-6 6 6 6"/></svg></button></header>
<div class="scroll"><div id="dlist"></div>
<ul class="legend" id="legend" aria-label="Map legend">__ROUTE_LEGEND__</ul>
<div id="routeacts"></div>
<details class="radio"><summary>Last Radio Packets</summary><pre id="raw"></pre></details></div>
</section>
<div id="stage">
<div class="glass" id="draw" role="group" aria-label="Draw a new route" hidden><span><b>Draw the Route</b><small id="draw-n" role="status"></small></span>
<span class="acts"><button class="btn sm" id="draw-undo" onclick="drawUndo()">Undo</button><button class="btn sm" onclick="drawEnd()">Cancel</button>
<button class="btn sm pri" id="draw-save" onclick="drawSave()">Save Route</button></span></div>
<div id="s-notes">
<button class="ctl glass" id="open-fleet" aria-label="Open fleet panel" title="Fleet" onclick="panel('fleet',true)"><svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M10 12a2 2 0 1 0 4 0a2 2 0 1 0-4 0 M10.6 10.6L7.3 7.3 M13.4 10.6l3.3-3.3 M10.6 13.4l-3.3 3.3 M13.4 13.4l3.3 3.3 M3 5.5a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0 M16 5.5a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0 M3 18.5a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0 M16 18.5a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0"/></svg></button>
<div class="notice bad" id="n-link" role="status" hidden><svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 18v-2 M10 18v-6 M15 18V8 M20 18V4 M3 4l18 17"/></svg>
<span><b>Station Not Responding</b><small>Trying again every second. The map shows the last known positions.</small></span></div>
<div class="notice" id="n-map" role="status" hidden><svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4l9 5-9 5-9-5z M3 14l9 5 9-5"/></svg>
<span><b id="n-map-t"></b><small id="n-map-d"></small></span></div>
</div>
<div id="s-right">
<div id="toast"><div id="toast-in"></div></div>
<button class="ctl glass" id="open-alerts" aria-label="Open alerts panel" title="Alerts" onclick="panel('alerts',true)"><svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4a6 6 0 0 0-6 6v4l-2 3h16l-2-3v-4a6 6 0 0 0-6-6z M10 20h4"/></svg><b class="badge" id="ab" hidden></b></button>
<div id="mapctl">
<div class="ctl-wrap"><div class="ctl-group glass" role="group" aria-label="Map view">
<button id="bbase" aria-label="Map style" title="Map style" aria-haspopup="menu" aria-expanded="false" onclick="baseMenu()"><svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4l9 5-9 5-9-5z M3 14l9 5 9-5"/></svg></button>
<button id="b3d" aria-label="3D relief" title="3D relief" aria-pressed="false" onclick="set3d(!is3d)" disabled>3D</button></div>
<div class="menu" id="basemenu" role="menu" aria-label="Map style" hidden>
<button role="menuitemradio" aria-checked="false" data-base="teren" onclick="setBase('teren');baseMenu(false)" disabled>Terrain<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg></button>
<button role="menuitemradio" aria-checked="false" data-base="sat" onclick="setBase('sat');baseMenu(false)">Satellite<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg></button>
<button role="menuitemradio" aria-checked="false" data-base="osm" onclick="setBase('osm');baseMenu(false)">Map<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg></button></div></div>
<button class="ctl glass" id="bfit" aria-label="Show the whole route" title="Show the whole route" onclick="showRoute()" disabled><svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9V5h4 M16 5h4v4 M20 15v4h-4 M8 19H4v-4"/></svg></button>
</div></div>
__VIDEO__
</div>
<section class="sheet" id="alerts" aria-labelledby="h-alerts">
<header class="shead"><h2 id="h-alerts">Alerts</h2>
<button class="round collapse" aria-label="Collapse alerts panel" title="Collapse" onclick="panel('alerts',false)"><svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg></button>
<div class="stats"><div><b id="st-al">0<span class="u">ALERTS</span></b><small>to review</small></div><i></i>
<div><b id="st-dr">0/0<span class="u">DRONES</span></b><small>live</small></div><i></i>
<div><b id="st-up">--:--:--</b><small>last update</small></div></div></header>
<div class="scroll" id="alist"></div>
</section>
</main>
<div id="s-foot"></div>
<nav id="tabs" aria-label="Panels">
<button data-tab="alerts" onclick="setTab('alerts')"><svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4a6 6 0 0 0-6 6v4l-2 3h16l-2-3v-4a6 6 0 0 0-6-6z M10 20h4"/></svg>Alerts<b class="badge" id="tb" hidden></b></button>
<button data-tab="fleet" onclick="setTab('fleet')"><svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M10 12a2 2 0 1 0 4 0a2 2 0 1 0-4 0 M10.6 10.6L7.3 7.3 M13.4 10.6l3.3-3.3 M10.6 13.4l-3.3 3.3 M13.4 13.4l3.3 3.3 M3 5.5a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0 M16 5.5a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0 M3 18.5a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0 M16 18.5a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0"/></svg>Fleet</button>
<button data-tab="map" onclick="setTab('map')"><svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 4L3 6v14l6-2 6 2 6-2V4l-6 2-6-2z M9 4v14 M15 6v14"/></svg>Map</button>
</nav>
<script>
const CFG=__MAP_CONFIG__;
const NAMES={FALLEN:"Fallen Runner",X_SIGN:"X Sign",ARM_UP:"Raised arm"};
const $=id=>document.getElementById(id);
const PATHS={check:'M5 12.5l4.5 4.5L19 7.5',bell:'M12 4a6 6 0 0 0-6 6v4l-2 3h16l-2-3v-4a6 6 0 0 0-6-6z M10 20h4',
 drone:'M10 12a2 2 0 1 0 4 0a2 2 0 1 0-4 0 M10.6 10.6L7.3 7.3 M13.4 10.6l3.3-3.3 M10.6 13.4l-3.3 3.3 M13.4 13.4l3.3 3.3 M3 5.5a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0 M16 5.5a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0 M3 18.5a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0 M16 18.5a2.5 2.5 0 1 0 5 0a2.5 2.5 0 1 0-5 0',
 chev:'M9 6l6 6-6 6',bang:'M12 6v7 M12 17v.5',x:'M7 7l10 10 M17 7L7 17',batt:'M3 8h15v8H3z M21 11v2',
 phone:'M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2z',kit:'M4 8h16v11H4z M9 8V5h6v3 M12 11v5 M9.5 13.5h5',
 pin:'M12 21s-6-5.4-6-10.2a6 6 0 0 1 12 0C18 15.6 12 21 12 21z M9.8 10.8a2.2 2.2 0 1 0 4.4 0a2.2 2.2 0 1 0-4.4 0'};
const ic=n=>'<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="'+PATHS[n]+'"/></svg>';
const reduceMq=matchMedia('(prefers-reduced-motion: reduce)');let reduce=reduceMq.matches;reduceMq.addEventListener('change',e=>{reduce=e.matches;});
let map=null,fx=null,has3d=false,is3d=false,demState='pending',base='osm',routeBounds=null,routeCoords=[],userMoved=false;
let markers={},selected=null,focusPending=false,lastAlert=0,lastState=null;
// Aplicatia de tableta (folderul tablet/, Expo) incarca pagina intr-un WebView doar pentru harta: modul "embed".
// Pagina ii spune ce s-a atins pe harta si in ce stare e harta (tell); aplicatia comanda prin window.station.
const RNW=window.ReactNativeWebView,embed=!!RNW||/[?&]embed=1/.test(location.search);let embPad=0,lastMapMsg='',mapMsgTimer=0;
if(embed)document.body.classList.add('embed');
function tell(o){if(RNW)try{RNW.postMessage(JSON.stringify(o));}catch(e){}}
function tellMap(){if(!RNW)return;
 const o={type:'map',ok:!!map,loading:!$('startup').classList.contains('done'),base,is3d,has3d,fit:!!routeCoords.length,bearing:map?Math.round(map.getBearing()):0,kitSpeed:CFG.kitSpeed,
  bases:[...document.querySelectorAll('#basemenu [data-base]')].filter(b=>!b.hidden&&!b.disabled).map(b=>b.dataset.base),
  legend:[...$('legend').children].map(li=>{const i=li.firstElementChild,c=(i.getAttribute('class')||'').replace('lg','').trim();
   return {k:i.tagName.toLowerCase()==='svg'?'sector':c||'drone',t:li.textContent};})};
 const j=JSON.stringify(o);if(j===lastMapMsg)return;lastMapMsg=j;try{RNW.postMessage(j);}catch(e){}}
function tellMapSoon(){if(!mapMsgTimer)mapMsgTimer=setTimeout(()=>{mapMsgTimer=0;tellMap();},100);}
window.station={
 select(key,fly){setSelection(key,fly);},
 base(m){setBase(m);tellMap();},
 d3(on){set3d(!!on);tellMap();},
 fit(){showRoute();},
 north(){if(map)camTo({bearing:0},600);},
 // loc liber in jurul hartii (px), marginea de jos a camerei (cand aplicatia are un panou jos) si cat coboara notele
 insets(t,r,b,l,pad,notes,alertBottom,edge){const st=document.documentElement.style,stage=$('stage'),before=stage.getBoundingClientRect();
  [['t',t],['r',r],['b',b],['l',l],['n',notes]].forEach(x=>st.setProperty('--emb-'+x[0],Math.max(0,x[1]||0)+'px'));
  nativeAlertBounds=alertBottom>0?{bottom:alertBottom,edge}:null;placeCamera();
  const was=embPad;embPad=Math.max(0,Math.round(pad||0));if(!map)return;
  const after=stage.getBoundingClientRect();
  if(was!==embPad)syncPad();else if(!userMoved&&routeCoords.length&&(before.width!==after.width||before.height!==after.height))fitRoute(450);}
};

// ---------- panouri ----------
// Pe ecran lat panourile se strang intr-un buton rotund; pe ecran ingust (tableta) se aleg din bara de file.
function setTab(t){document.body.dataset.tab=t;$('tabs').style.setProperty('--tab',Math.max(0,['alerts','fleet','map'].indexOf(t)));
 document.querySelectorAll('#tabs button').forEach(b=>{const on=b.dataset.tab===t;b.classList.toggle('on',on);
  if(on)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current');});syncPad();
 if(lastState)toastSync(lastState);}
// Pe ecran ingust harta ramane pe tot ecranul, sub panoul de sticla. Marginea de jos a camerei (padding) tine "centrul" hartii
// in zona care se vede deasupra panoului, exact unde era cand harta se oprea la marginea lui.
const narrow=matchMedia('(max-width:959px)');
let nativeAlertBounds=null;
function placeCamera(){
 const video=$('video'),stage=$('stage').getBoundingClientRect();
 const alerts=embed?nativeAlertBounds:$('alerts').getBoundingClientRect();
 const belowPanel=!narrow.matches&&alerts&&video.getBoundingClientRect().top>=alerts.bottom+16;
 const right=belowPanel?(embed?innerWidth-alerts.edge:alerts.right):stage.right;
 video.style.setProperty('--camera-shift',Math.max(0,right-stage.right)+'px');
}
const cameraLayout=new ResizeObserver(placeCamera);
['stage','alerts','video'].forEach(id=>cameraLayout.observe($(id)));
function syncPad(){if(!map)return;const mr=map.getContainer().getBoundingClientRect(),fr=$('stage').getBoundingClientRect();
 const b=embed?embPad:(narrow.matches&&document.body.dataset.tab!=='map'?Math.max(0,Math.round(mr.bottom-fr.bottom-42)):0);
 if((map.getPadding().bottom||0)===b)return;
 const resumeFocus=focusingDrone;
 map.setPadding({top:0,left:0,right:0,bottom:b});
 if(resumeFocus&&lastState){focusPending=true;drawMarkers(lastState);}
 // zona vizibila s-a schimbat (alta fila, tableta rotita, bara Safari): cat timp omul n-a miscat harta, traseul se reincadreaza
 if(!userMoved&&routeCoords.length)fitRoute(0);}
let fleetTouched=false;
function panel(name,show){document.body.classList.toggle(name+'-off',!show);if(name==='fleet')fleetTouched=true;
 if(lastState)toastSync(lastState);
 const t=show?document.querySelector('#'+name+' .collapse'):$('open-'+name);if(t)t.focus();
 // un panou deschis sau strans schimba locul liber al hartii: traseul se reincadreaza, daca omul n-a miscat harta
 if(map&&!userMoved&&routeCoords.length)fitRoute(450);}
// Pe laptop mic sau tableta culcata (960-1199px) flota sta stransa, ca harta sa aiba loc langa alerte. Regula urmeaza
// latimea (tableta rotita, fereastra redimensionata) pana cand omul deschide sau strange el panoul.
const midW=matchMedia('(min-width:960px) and (max-width:1199px)');
if(midW.matches)document.body.classList.add('fleet-off');
midW.addEventListener('change',e=>{if(fleetTouched)return;document.body.classList.toggle('fleet-off',e.matches);
 requestAnimationFrame(()=>{if(map&&!userMoved&&routeCoords.length)fitRoute(0);});});
function baseMenu(open){const m=$('basemenu');if(open===undefined)open=m.hidden;m.hidden=!open;$('bbase').setAttribute('aria-expanded',open);}
document.addEventListener('click',e=>{if(!e.target.closest('.ctl-wrap'))baseMenu(false);});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!$('basemenu').hidden){baseMenu(false);$('bbase').focus();}});

// ---------- harta ----------
function note(title,text){$('n-map').hidden=!title;$('n-map-t').textContent=title||'';$('n-map-d').textContent=text||'';}
function finishStartup(){
 const splash=$('startup');if(splash.classList.contains('done'))return;
 if(map){map.off('render',checkStartup);map.off('sourcedata',startupTile);}
 clearTimeout(startupTimeout);splash.classList.add('done');splash.setAttribute('aria-hidden','true');
 setTimeout(()=>{splash.hidden=true;},reduce?0:170);tellMap();}
let routeSettled=false,demRendered=false,startupFramed=false;
function startupTile(e){if(e.sourceId==='dem'&&e.tile?.dem)demRendered=true;}
function terrainVisible(){
 if(!is3d||!demRendered||map.getPitch()<1)return false;
 const ground=(base==='teren'||base==='sat')&&fx?.ground;
 const source=ground?'fx-ground-'+base:base;
 return map.getSource(source)&&map.isSourceLoaded(source)&&map.isSourceLoaded('dem')&&
  (!ground||fx.stats.fromWorker+fx.stats.fromPage>0);}
function checkStartup(){
 if(!routeSettled||!terrainVisible()||map.isMoving())return;
 if(!startupFramed&&routeCoords.length&&!userMoved){startupFramed=true;fitRoute(0);map.triggerRepaint();return;}
 finishStartup();}
const startupTimeout=setTimeout(()=>{
 if(!map){demState='failed';note('Map is taking longer to load','Fleet and alerts are available.');}
 else if(!terrainVisible())demFail();
 finishStartup();},20000);
function mapFail(text){map=null;$('mapctl').hidden=true;$('s-foot').hidden=true;$('map').style.background='#1b1c1f';note('Map Unavailable',text);finishStartup();}
function initMap(){
 if(!window.maplibregl){mapFail("The map library didn't load. Alerts still work in the panel.");return;}
 // Ordinea straturilor (de jos in sus): sol, detalii pe sol, traseu, obiecte 3D, nume. Reperele "a-*" tin locurile.
 const off={visibility:'none'},anchor=id=>({id,type:'background',layout:off});
 const sources={osm:{type:'raster',tiles:[CFG.base.tiles],tileSize:256,maxzoom:19,attribution:CFG.base.attribution}};
 const layers=[{id:'bg',type:'background',paint:{'background-color':'#c9bb9d'}},anchor('a-ground')];
 if(CFG.sat.tiles){sources.sat={type:'raster',tiles:[CFG.sat.tiles],tileSize:256,maxzoom:CFG.sat.maxzoom,attribution:CFG.sat.attribution};
  layers.push({id:'sat',type:'raster',source:'sat',layout:off,paint:{'raster-saturation':-0.12,'raster-contrast':0.08,'raster-brightness-min':0.05}});}
 else document.querySelector('[data-base=sat]').hidden=true;
 layers.push({id:'osm',type:'raster',source:'osm',paint:{'raster-saturation':-0.35,'raster-contrast':-0.08}},anchor('a-overlay'),anchor('a-top'));
 const style={version:8,sources,layers,sky:{'sky-color':'#8fb0c8','horizon-color':'#d6dcda','fog-color':'#cbd3d2',
  'fog-ground-blend':0.5,'horizon-fog-blend':0.75,'sky-horizon-blend':0.85,'atmosphere-blend':0.5}};
 if(CFG.vector.glyphs)style.glyphs=CFG.vector.glyphs;
 try{map=new maplibregl.Map({container:'map',center:CFG.center,zoom:12,maxPitch:80,attributionControl:false,style,
   pixelRatio:Math.min(devicePixelRatio,1),canvasContextAttributes:{antialias:false}});
 }catch(e){mapFail("This browser can't draw the map (WebGL). Alerts still work in the panel.");return;}
 // Controalele MapLibre stau in zona libera dintre panouri, nu in colturile hartii (acolo ar ajunge sub panouri).
 note('Loading the Map','Drones and alerts already update in the panels.');
 syncPad();
 const slot=(c,id)=>$(id).appendChild(c.onAdd(map));
 slot(new maplibregl.NavigationControl({showZoom:false,visualizePitch:true}),'mapctl');
 slot(new maplibregl.ScaleControl({maxWidth:110,unit:'metric'}),'s-foot');
 const attribution=slot(new maplibregl.AttributionControl({compact:true}),'s-foot');
 attribution.classList.add('maplibregl-compact');
 attribution.classList.remove('maplibregl-compact-show');
 attribution.open=false;
 const manualMove=()=>{userMoved=true;stopFollowing();camAnim++;clampGround(true);};
 map.on('dragstart',manualMove);map.on('wheel',manualMove);
 map.on('movestart',e=>{if(e.originalEvent)manualMove();});
 map.on('move',e=>{if(e.followDrone!=null&&e.followDrone===followId)
  markers['d'+followId]?.setLngLat(map.getCenter());});
 map.on('error',e=>{if(e&&e.sourceId&&String(e.sourceId).startsWith('dem'))probeDem();});
 // MapLibre ascunde numele si markerele aflate in spatele reliefului dupa o "harta de adancime" pe care o reface doar
 // cand se misca camera. Daca relieful se incarca dupa ce camera s-a oprit, ele raman ascunse: o cerem din nou la fiecare
 // tigla de relief sosita. (Camp intern al MapLibre 5.24; daca dispare intr-o versiune noua, linia nu mai face nimic.)
 map.on('data',e=>{if(e.sourceId==='dem'&&e.tile){const f=map.painter&&map.painter.terrainFacilitator;if(f&&'depthDirty' in f)f.depthDirty=true;}});
 map.on('moveend',e=>{if(!e.intermediateTween)scheduleLabels();});map.on('resize',syncPad);if(RNW)map.on('rotate',tellMapSoon);
 map.on('sourcedata',startupTile);map.on('render',checkStartup);
 map.once('style.load',()=>{note();syncPad();setBase('osm');probeDem();
  loadRoute().finally(()=>{routeSettled=true;map.triggerRepaint();});});
}
// Fundal: "teren" (sol desenat de shader din relief, cu copaci si cladiri 3D), "sat" (acelasi relief, culori din satelit),
// "osm" (harta clasica; tot ea ramane cand relieful nu se incarca).
function setBase(m){if(!map)return;const g=!!(fx&&fx.ground);
 if(m==='teren'&&!g)m=map.getLayer('sat')?'sat':'osm';if(m==='sat'&&!g&&!map.getLayer('sat'))m='osm';base=m;
 const vis=(id,on)=>{if(map.getLayer(id))map.setLayoutProperty(id,'visibility',on?'visible':'none');};
 vis('osm',m==='osm');vis('sat',m==='sat'&&!g);vis('hills',m==='osm'||!g);
 if(fx)fx.setMode(m);
 document.querySelectorAll('#basemenu [data-base]').forEach(b=>b.setAttribute('aria-checked',b.dataset.base===m));}
// Relieful se activeaza doar dupa ce o tigla DEM de proba chiar se incarca; altfel ramanem pe 2D.
let probing=false;
function probeDem(){if(probing||demState!=='pending'||!map)return;probing=true;
 const z=10,c=CFG.center,n=2**z,x=Math.floor((c[0]+180)/360*n),r=c[1]*Math.PI/180,
  y=Math.floor((1-Math.asinh(Math.tan(r))/Math.PI)/2*n);
 const img=new Image();let done=false;
 const end=ok=>{if(done)return;done=true;probing=false;ok?enableDem():demFail();};
 img.onload=()=>end(true);img.onerror=()=>end(false);setTimeout(()=>end(false),8000);
 img.src=CFG.dem.tiles.replace('{z}',z).replace('{x}',x).replace('{y}',y)+'?probe='+Date.now();}
function enableDem(){if(has3d||demState==='failed'||!map)return;
 // Geometria reliefului merge cel mult pana la zoom 14, cat au si tiglele vectoriale: cu relief mai fin decat ele,
 // cladirile si numele nu mai sunt asezate corect pe relief la zoom mare. Datele reale au oricum ~28 m.
 const src=z=>({type:'raster-dem',tiles:[CFG.dem.tiles],tileSize:256,maxzoom:Math.min(CFG.dem.maxzoom,z),
  encoding:CFG.dem.encoding,attribution:CFG.dem.attribution});
 try{map.addSource('dem',src(14));map.addSource('dem-hs',src(15));
  map.addLayer({id:'hills',type:'hillshade',source:'dem-hs',paint:{'hillshade-exaggeration':0.4,'hillshade-illumination-direction':CFG.fx.sunAz,
   'hillshade-shadow-color':'#4a3a22','hillshade-highlight-color':'#fff8e6','hillshade-accent-color':'#6b5433'}},'a-overlay');
 }catch(e){demFail();return;}
 has3d=true;demState='ok';$('b3d').disabled=false;
 // Aspectul "teren" e optional: fara map_fx.js (sau fara WebGL2) raman harta clasica si satelitul, tot in 3D.
 if(CFG.fx.enabled&&window.MapFX){try{fx=MapFX.attach(map,CFG,{route:()=>routeCoords});}catch(e){console.warn('terrain look did not start:',e);fx=null;}}
 document.querySelector('[data-base=teren]').disabled=!(fx&&fx.ground);
 setBase(CFG.defaultBase);if(!userMoved)set3d(true);}
function demFail(){if(demState==='failed')return;demState='failed';camAnim++;clampGround(true);
 if(fx){try{fx.setMode('osm');}catch(e){}fx=null;}
 if(map){try{map.setTerrain(null);if(map.getLayer('hills'))map.removeLayer('hills');
  ['dem','dem-hs'].forEach(s=>{if(map.getSource(s))map.removeSource(s);});}catch(e){}
  map.easeTo({pitch:0,bearing:0,duration:300});}
 has3d=false;is3d=false;$('b3d').disabled=true;$('b3d').setAttribute('aria-pressed','false');
 $('b3d').title='Relief unavailable';document.querySelector('[data-base=teren]').disabled=true;
 if(map)setBase(base==='sat'?'sat':'osm');
 note('Showing the Flat Map',"Relief didn't load. Drones and alerts still update.");finishStartup();}
// ---------- camera ----------
// Cu relief, camera priveste un punct de pe teren (centrul) de la o distanta data de zoom. Mutarile facute de pagina
// spun explicit si altitudinea acelui punct: lasata sa o ghiceasca, harta o ia drept 0 pana se incarca relieful si
// camera ajunge prea jos. Cat dureaza mutarea tinem altitudinea noi; la final o preia din nou harta.
let camAnim=0;
const clampGround=on=>{if(map&&map.setCenterClampedToGround)map.setCenterClampedToGround(on);};
function camTo(t,ms){if(!map)return;const id=++camAnim,dur=document.hidden||reduce?0:(ms===undefined?600:ms);
 if(!is3d||!map.getTerrain()){const o=Object.assign({duration:dur},t);delete o.elevation;map.easeTo(o);return;}
 const c=map.getCenter(),s={x:c.lng,y:c.lat,z:map.getZoom(),p:map.getPitch(),b:map.getBearing(),e:map.getCenterElevation?map.getCenterElevation():0};
 const g=t.center||[s.x,s.y],e=t.elevation===undefined?(map.queryTerrainElevation(g)||s.e):t.elevation,z=t.zoom===undefined?s.z:t.zoom,p=t.pitch===undefined?s.p:t.pitch;
 let db=(t.bearing===undefined?s.b:t.bearing)-s.b;db=((db%360)+540)%360-180;      // rotire pe drumul scurt
 map.stop();clampGround(false);
 const t0=performance.now();
 const frame=()=>{if(id!==camAnim||!map)return;
  const x=dur>0?Math.min(1,(performance.now()-t0)/dur):1,k=x*x*(3-2*x),m=(a,b)=>a+(b-a)*k;
  map.jumpTo({center:[m(s.x,g[0]),m(s.y,g[1])],zoom:m(s.z,z),pitch:m(s.p,p),bearing:s.b+db*k,elevation:m(s.e,e)},{intermediateTween:x<1});
  if(x<1)requestAnimationFrame(frame);else map.once('idle',()=>{if(id===camAnim&&is3d)clampGround(true);});};
 frame();}
// Asteapta (cel mult 4 s) pana stim altitudinea terenului intr-un punct, apoi ruleaza fn.
function whenElev(g,fn){let n=0;const t=()=>{if(!map||!is3d)return;
 if(map.queryTerrainElevation(g)||(n>2&&map.isSourceLoaded('dem'))||n>40)fn();else{n++;setTimeout(t,100);}};t();}
function set3d(on){if(!map||(on&&!has3d))return;
 camAnim++;clampGround(true);
 const c=map.getCenter();is3d=on;map.setTerrain(on?{source:'dem',exaggeration:CFG.dem.exaggeration}:null);
 $('b3d').setAttribute('aria-pressed',on);
 if(!userMoved&&routeCoords.length){fitRoute($('startup').hidden?600:0);return;}
 if(!on){map.easeTo({center:c,pitch:0,bearing:0,duration:600});return;}
 const view=camAnim;
 whenElev([c.lng,c.lat],()=>{if(view===camAnim)camTo({center:[c.lng,c.lat],pitch:CFG.pitch,bearing:CFG.bearing},600);});}

// Sample the terrain between the marker and the viewer at the destination zoom.
// Bearing points away from the viewer, so samples extend behind the target.
function terrainFocusAngles(p,zoom){
 const bearing=map.getBearing(),pitch=map.getPitch(),current={bearing,pitch};
 if(!is3d||!map.getTerrain()||pitch<15)return current;
 const ground=map.queryTerrainElevation(p);
 if(!Number.isFinite(ground))return current;
 const rad=Math.PI/180,cosLat=Math.max(.01,Math.cos(p.lat*rad));
 const metersPerPixel=40075016.7*cosLat/(512*2**zoom);
 const cameraDistance=metersPerPixel*map.getContainer().clientHeight/(2*Math.tan(map.getVerticalFieldOfView()*rad/2));
 const reach=cameraDistance*Math.sin(pitch*rad);
 const clearAngle=90-pitch-5;
 function skyline(heading){
  const east=-Math.sin(heading*rad)/(111320*cosLat),north=-Math.cos(heading*rad)/111320;
  let angle=0;
  for(const fraction of [.125,.25,.5,.75,1]){
   const distance=reach*fraction;
   const height=map.queryTerrainElevation([p.lng+east*distance,p.lat+north*distance]);
   if(!Number.isFinite(height))return null;
   angle=Math.max(angle,Math.atan2(height-ground,distance)/rad);
  }
  return angle;}
 let bestAngle=skyline(bearing),bestBearing=bearing;
 if(bestAngle===null||bestAngle<=clearAngle)return current;
 for(const turn of [35,-35,70,-70,110,-110,150,-150,180]){
  const angle=skyline(bearing+turn);
  if(angle===null||angle>=bestAngle)continue;
  bestAngle=angle;bestBearing=bearing+turn;
  if(angle<=clearAngle)break;
 }
 return {bearing:bestBearing,pitch:Math.min(pitch,Math.max(0,85-bestAngle))};}

let focusingDrone=false,followId=null,followFix=null;
function stopFollowing(){
 const d=lastState?.drones[followId],marker=markers['d'+followId];
 if(marker&&d)marker.setLngLat([d.lon,d.lat]);
 followId=null;followFix=null;focusPending=false;}
function showRoute(){stopFollowing();map?.stop();fitRoute();}
function followLatest(){
 if(followId===null||focusingDrone||!lastState)return;
 const d=lastState.drones[followId],marker=markers['d'+followId];
 if(!d||!marker||lost(lastState,d))return;
 if(d.lon===followFix.lon&&d.lat===followFix.lat){followFix=d;return;}
 // Interpolate only between received positions. The next fix retargets from the current view.
 const duration=reduce||document.hidden?0:Math.min(2500,Math.max(150,(d.seen-followFix.seen)*1000));
 followFix=d;
 map.easeTo({center:[d.lon,d.lat],duration,easing:t=>t},{followDrone:followId});}
function focusDrone(p){
 userMoved=true;camAnim++;map.stop();clampGround(true);
 const zoom=Math.max(16,map.getZoom()),distance=map.getCenter().distanceTo(p);
 const duration=reduce||document.hidden?0:Math.min(1450,800+distance*.22);
 focusingDrone=true;
 map.once('moveend',()=>{focusingDrone=false;requestAnimationFrame(followLatest);});
 map.easeTo({center:p,zoom,...terrainFocusAngles(p,zoom),duration,easing:t=>t*t*(3-2*t)});}
let elevTries=0,refit=false;
function fitRoute(ms){fitCoords(routeCoords,ms,true);}
// Incadreaza un sir de puncte [lon, lat] in zona libera a hartii: cea dintre panouri, fara butoane si fara video.
function fitCoords(C,ms,isRoute){if(!map||!C||!C.length)return;const dur=reduce?0:(ms===undefined?800:ms);
 // mr = partea hartii in care lucreaza camera: toata harta, mai putin marginea pusa de syncPad (panoul de jos, pe tableta)
 const el=map.getContainer(),m0=el.getBoundingClientRect(),tp=map.getPadding(),fr=$('stage').getBoundingClientRect();
 const mr={top:m0.top+(tp.top||0),bottom:m0.bottom-(tp.bottom||0),left:m0.left+(tp.left||0),right:m0.right-(tp.right||0)},W0=mr.right-mr.left,H0=mr.bottom-mr.top;
 const pad={t:fr.top-mr.top+Math.min(70,H0*.12),b:mr.bottom-fr.bottom+Math.min(100,H0*.16),l:fr.left-mr.left+50,r:mr.right-fr.right+80};
 // caseta video sta peste harta: traseul se incadreaza pe langa ea, pe latura unde pierde mai putin loc
 const v=$('video'),vr=v.getBoundingClientRect();if(v.offsetWidth&&vr.left<fr.right){const g=16;
  if(vr.height/fr.height<=vr.width/fr.width){if(vr.top+vr.height/2<fr.top+fr.height/2)pad.t=Math.max(pad.t,vr.bottom-mr.top+g);else pad.b=Math.max(pad.b,mr.bottom-vr.top+g);}
  else if(vr.left+vr.width/2<fr.left+fr.width/2)pad.l=Math.max(pad.l,vr.right-mr.left+g);else pad.r=Math.max(pad.r,mr.right-vr.left+g);}
 if(!is3d){const b=new maplibregl.LngLatBounds();C.forEach(c=>b.extend(c));
  map.fitBounds(b,{padding:{top:pad.t,bottom:pad.b,left:pad.l,right:pad.r},pitch:0,bearing:0,maxZoom:16.5,duration:dur});return;}
 // In 3D calculam singuri, cu proiectia camerei (fitBounds nu tine cont de relief si de perspectiva). Coordonate locale
 // in metri, rotite dupa directia camerei: x = dreapta ecranului, y = "inainte", z = altitudinea (cea exagerata, cum o
 // deseneaza harta). Cautam punctul de pe teren (tx,ty) spre care priveste camera si distanta d, astfel incat punctele
 // sa umple zona libera. Fara relief incarcat inca, z=0 si refacem incadrarea la 'idle'.
 const k=Math.PI/180,R=6371008.8,q=p=>map.queryTerrainElevation(p)||0;
 let lo=0,la=0;C.forEach(c=>{lo+=c[0];la+=c[1];});lo/=C.length;la/=C.length;
 const cosl=Math.cos(la*k),br=CFG.bearing*k,pt=CFG.pitch*k,sp=Math.sin(pt),cp=Math.cos(pt),cb=Math.cos(br),sb=Math.sin(br);
 let hs=0,hn=0;
 const P=C.map(p=>{const e=(p[0]-lo)*k*R*cosl,n=(p[1]-la)*k*R,z=q(p);if(z){hs+=z;hn++;}return [e*cb-n*sb,e*sb+n*cb,z];});
 // cat timp relieful inca se incarca, altitudinile sunt aproximative: refacem incadrarea cand harta s-a linistit
 const full=hn&&map.isSourceLoaded('dem');
 if(full)elevTries=0;else if(isRoute&&!refit&&elevTries++<4){refit=true;map.once('idle',()=>{refit=false;if(is3d&&!userMoved)fitRoute(0);});}
 const W=Math.max(120,W0-pad.l-pad.r),H=Math.max(120,H0-pad.t-pad.b),ox=(pad.l-pad.r)/2,oy=(pad.t-pad.b)/2;
 const camPx=el.clientHeight/2/Math.tan(map.getVerticalFieldOfView()*k/2);
 const lonlat=(x,y)=>{const e=x*cb+y*sb,n=-x*sb+y*cb;return [lo+e/(k*R*cosl),la+n/(k*R)];};
 const h=hn?hs/hn:0;let tx=0,ty=0,d=3000;                 // camera priveste spre (tx,ty) la altitudinea medie a traseului
 for(let i=0;i<40;i++){let x0=1e9,x1=-1e9,y0=1e9,y1=-1e9;
  P.forEach(p=>{const dx=p[0]-tx,dy=p[1]-ty,dz=(p[2]||h)-h,dep=Math.max(d+dy*sp-dz*cp,d*.05),
   sx=camPx*dx/dep,sy=-camPx*(dy*cp+dz*sp)/dep;
   x0=Math.min(x0,sx);x1=Math.max(x1,sx);y0=Math.min(y0,sy);y1=Math.max(y1,sy);});
  d=Math.max(d/Math.min(W/Math.max(x1-x0,1),H/Math.max(y1-y0,1)),250);
  tx+=((x0+x1)/2-ox)*d/camPx*.7;ty-=((y0+y1)/2-oy)*d/camPx/cp*.7;}
 // Camera e hotarata. Harta vrea insa ca "centrul" sa stea pe teren: il mutam de-a lungul privirii pana unde raza atinge
 // relieful (u metri mai departe sau mai aproape). Imaginea ramane aceeasi; se schimba doar punctul de sprijin si zoom-ul.
 let u=0;
 if(hn){const f=v=>h-v*cp-(q(lonlat(tx,ty+v*sp))||h),st=Math.max(20,d*.02);
  let a=-d*.85;while(a<d*3&&f(a)>0)a+=st;
  if(a>-d*.85&&a<d*3){let lo2=a-st,hi=a;for(let i=0;i<12;i++){const m=(lo2+hi)/2;if(f(m)>0)lo2=m;else hi=m;}u=(lo2+hi)/2;}}
 camTo({center:lonlat(tx,ty+u*sp),zoom:Math.min(17,Math.log2(camPx/(d+u)*40075016.7*cosl/512)),pitch:CFG.pitch,bearing:CFG.bearing,
  elevation:hn?h-u*cp:undefined},dur);}

// ---------- traseu (GeoJSON, coordonate [lon, lat]) ----------
function label(lonlat,text){const el=document.createElement('div');
 el.innerHTML='<div class="mk pt"><i></i><span></span></div>';el.querySelector('span').textContent=text;
 new maplibregl.Marker({element:el,anchor:'center',opacityWhenCovered:'0.7'}).setLngLat(lonlat).addTo(map);}
function lineKm(c){let m=0;for(let i=1;i<c.length;i++){const a=c[i-1],b=c[i],k=Math.PI/180,
  x=(b[0]-a[0])*k*Math.cos((a[1]+b[1])/2*k),y=(b[1]-a[1])*k;m+=Math.hypot(x,y)*6371000;}
 return (m/1000).toFixed(1)+' km';}
async function loadRoute(){let g;
 try{const r=await fetch(CFG.route);if(!r.ok)throw 0;g=await r.json();}
 catch(e){return;}
 const role=f=>(f.properties||{}).role,lines=g.features.filter(f=>f.geometry.type==='LineString');
 const main=lines.find(f=>role(f)==='route')||lines[0];
 map.addSource('route',{type:'geojson',data:g});
 const isRoute=['==',['geometry-type'],'LineString'];
 const round={'line-cap':'round','line-join':'round'};
 map.addLayer({id:'route-casing',type:'line',source:'route',filter:isRoute,layout:round,paint:{'line-color':'#1f2421','line-width':7.5,'line-opacity':.85}},'a-top');
 map.addLayer({id:'route-line',type:'line',source:'route',filter:isRoute,layout:round,paint:{'line-color':'#e8692b','line-width':4.5}},'a-top');
 if(main){const b=new maplibregl.LngLatBounds();main.geometry.coordinates.forEach(c=>b.extend(c));routeBounds=b;routeCoords=main.geometry.coordinates;
  $('bfit').disabled=false;}
 g.features.forEach(f=>{if(f.geometry.type==='Point'&&!['access','no_volunteers'].includes(role(f)))
  label(f.geometry.coordinates,f.properties?.name||'');});
 if(fx&&fx.trees)fx.trees.refresh();if(main&&!userMoved)fitRoute(0);if(lastState)drawMarkers(lastState);}

// ---------- drone si alerte pe harta ----------
function hasPos(o){return (o.lat||o.lon)&&Math.abs(o.lat)<=90&&Math.abs(o.lon)<=180;}
function lost(s,d){return s.now-d.seen>=6;}
function meters(a,b){const k=Math.PI/180;return Math.hypot((b.lon-a.lon)*k*Math.cos((a.lat+b.lat)/2*k),(b.lat-a.lat)*k)*6371000;}
function selectedDroneId(s){
 if(!selected)return null;
 if(selected[0]==='d')return Number(selected.slice(1));
 return s.alerts.find(a=>'a'+a.id===selected)?.drone??null;}
function updateDroneMarker(key,d,active){
 let m=markers[key],changed=false;
 if(!m){const el=document.createElement('button');el.type='button';el.className='drone-marker';
  el.setAttribute('role','button');el.setAttribute('aria-label','Drone '+d.id);el.setAttribute('aria-pressed','false');
  el.innerHTML='<span class="mk drone"><b class="drone-wave" aria-hidden="true"></b><i>'+ic('drone')+'<b class="drone-number"></b></i></span>';
  el.querySelector('.drone-number').textContent=d.id;
  el.addEventListener('click',ev=>{ev.stopPropagation();pick(key,false);});
  el.style.zIndex=2;
  m=markers[key]=new maplibregl.Marker({element:el,anchor:'center',opacityWhenCovered:'1'}).setLngLat([d.lon,d.lat]).addTo(map);changed=true;}
 else if(d.id!==followId||focusingDrone){const p=m.getLngLat();if(p.lng!==d.lon||p.lat!==d.lat){m.setLngLat([d.lon,d.lat]);changed=true;}}
 const el=m.getElement(),box=el.firstChild;
 if(el.lastSeen!==d.seen){el.lastSeen=d.seen;
  if(!reduce&&!document.hidden){const wave=box.firstChild;
   wave.getAnimations().forEach(a=>a.cancel());
   wave.animate([{transform:'scale(1)',opacity:.75},{transform:'scale(1.85)',opacity:0}],{duration:1350,easing:'ease-out'});}}
 if(box.classList.contains('sel')!==active){box.classList.toggle('sel',active);el.setAttribute('aria-pressed',String(active));el.style.zIndex=active?5:2;changed=true;}
 return changed;}
// Allow ten metres for GPS rounding and small deviations along the course.
function onRoute(d){
 const xScale=111320*Math.cos(d.lat*Math.PI/180),yScale=111320;
 for(let i=1;i<routeCoords.length;i++){
  const [lon,lat]=routeCoords[i-1],[nextLon,nextLat]=routeCoords[i];
  const x=(d.lon-lon)*xScale,y=(d.lat-lat)*yScale,dx=(nextLon-lon)*xScale,dy=(nextLat-lat)*yScale;
  const length=dx*dx+dy*dy,t=length?Math.max(0,Math.min(1,(x*dx+y*dy)/length)):0;
  if(Math.hypot(x-t*dx,y-t*dy)<=10)return true;
 }
 return false;
}
function drawMarkers(s){if(!map||!routeCoords.length)return;const keep={},activeId=selectedDroneId(s);let changed=false;
 Object.values(s.drones).forEach(d=>{
  if(d.camera_test||lost(s,d)||!hasPos(d)||!onRoute(d))return;
  keep['d'+d.id]=1;
  if(updateDroneMarker('d'+d.id,d,d.id===activeId))changed=true;});
 Object.keys(markers).forEach(k=>{if(!keep[k]){markers[k].remove();delete markers[k];changed=true;}});
 const marker=markers['d'+activeId];
 if(followId!==null&&!markers['d'+followId]){stopFollowing();map.stop();}
 if(focusPending&&marker){focusPending=false;followId=activeId;followFix=s.drones[activeId];focusDrone(marker.getLngLat());}
 else followLatest();
 if(changed&&!map.isMoving())scheduleLabels();}
let labelsFrame=0;
function scheduleLabels(){if(!labelsFrame)labelsFrame=requestAnimationFrame(()=>{labelsFrame=0;declutter();});}
// Etichetele nu stau peste marcaje. Eticheta unei drone sau alerte se ascunde cat timp e sub bulina altui marcaj (a dronei,
// si sub eticheta unei alerte); marcajul selectat si-o pastreaza. Eticheta unui punct de pe traseu trece pe partea cealalta
// sau, daca nici acolo nu are loc, se ascunde.
function declutter(){if(!map)return;const box=map.getContainer(),R=n=>n.getBoundingClientRect();
 const hit=(a,b)=>a.left<b.right&&a.right>b.left&&a.top<b.bottom&&a.bottom>b.top;
 const busy=[...box.querySelectorAll('.mk.drone')].map(R);
 const fr=$('stage').getBoundingClientRect(),inStage=r=>r.left>=fr.left&&r.right<=fr.right;
 box.querySelectorAll('.mk.pt').forEach(m=>{const c=m.lastChild,free=()=>{const r=R(c);return !busy.some(b=>hit(r,b));};
  m.classList.remove('flip');c.style.visibility='';if(free())return;
  m.classList.add('flip');if(free()&&inStage(R(c)))return;m.classList.remove('flip');
  c.style.visibility='hidden';});}

// ---------- drona cu trusa: linie de la drona aleasa pana la alerta ----------
// Statia doar noteaza trimiterea (nu comanda drona). Linia si timpul estimat se calculeaza din pozitiile primite pe radio.
const NEAR_M=15;

function etaParts(m){const sec=Math.max(10,Math.round(m/CFG.kitSpeed/10)*10);return [Math.floor(sec/60),sec%60];}
function etaText(m){const p=etaParts(m);return [p[0]?p[0]+' min':'',p[1]?p[1]+' s':''].filter(Boolean).join(' ');}
// Drona propusa pentru trusa: cea mai apropiata drona activa cu pozitie, de preferat alta decat cea care a semnalat.
// O camera de test nu e drona: nu duce trusa.
function kitPick(s,a){if(!hasPos(a))return null;let best=null;
 const busy=new Set(s.alerts.filter(x=>x.status==='confirmed'&&x.kit).map(x=>x.kit.drone));
 Object.values(s.drones).forEach(d=>{if(d.camera_test||busy.has(d.id)||lost(s,d)||!hasPos(d))return;const m=meters(d,a),other=d.id!==a.drone;
  if(!best||(other&&!best.other)||(other===best.other&&m<best.m))best={d,m,other};});
 return best;}
function kitState(s,a){const d=s.drones[a.kit.drone];
 if(!d||lost(s,d))return 'no signal';
 if(!hasPos(d)||!hasPos(a))return 'no position';
 const m=meters(d,a);return m<NEAR_M?'at the alert position':'about '+etaText(m)+' away';}
// ---------- panouri: alerte si flota ----------
const STATES={review:'To Review',confirmed:'Confirmed',closed:'Closed',dismissed:'False Alarm'};
const stationClock=new Intl.DateTimeFormat('en-GB',{hour:'2-digit',minute:'2-digit',second:'2-digit'});
function setText(el,t){if(el.textContent!==t)el.textContent=t;}
function isOpen(a){return a.status==='review'||a.status==='confirmed';}        // asteapta inca ceva de la operator
function title(a){return NAMES[a.kind]||'Alert';}
function droneLabel(a){return 'Drone '+a.drone;}
// Inlocuieste continutul doar cand s-a schimbat si pastreaza focusul de la tastatura pe acelasi buton.
function setHTML(el,h){if(el._h===h)return;const f=document.activeElement,k=f&&el.contains(f)?f.dataset.fk:null;
 el.innerHTML=h;el._h=h;if(!k)return;
 const n=el.querySelector('[data-fk="'+k+'"]')||el.querySelector('[data-fk^="'+k.split('-')[0]+'-"]');if(n)n.focus({preventScroll:true});}
function card(s,a){const k='a'+a.id,pos=hasPos(a),st=a.status,sel=selected===k;let acts;
 const sent=a.kit?`<div class="step done">${ic('check')}<span><b>Drone ${a.kit.drone} sent</b>
   ${st==='confirmed'?'<small>'+kitState(s,a)+'</small>':''}</span></div>`:'';
 if(st==='review')acts=`<div class="acts"><button class="btn pri" data-fk="${k}-1" onclick="act(${a.id},'confirm')">Confirm</button>
  <button class="btn" data-fk="${k}-2" onclick="act(${a.id},'dismiss')">False Alarm</button></div>`;
 else if(st==='confirmed'){const c=kitPick(s,a);
  const send=c?`<button class="btn pri" data-fk="${k}-1" onclick="act(${a.id},'kit',${c.d.id})">Send Drone</button>`
   :`<button class="btn" disabled>Send Drone</button><small class="note">${pos?'No drone available':'No alert position'}</small>`;
  acts=`${sent||'<div class="dispatch">'+send+'</div>'}<div class="foot"><button class="link" data-fk="${k}-3" onclick="act(${a.id},'undo')">Undo</button>
   <button class="btn sm" data-fk="${k}-4" onclick="act(${a.id},'close')">Close Alert</button></div>`;}
 else if(st==='closed')acts=sent
  +`<button class="link" data-fk="${k}-3" onclick="act(${a.id},'undo')">Reopen</button>`;
 else acts=`<button class="link" data-fk="${k}-3" onclick="act(${a.id},'undo')">Undo</button>`;
 return `<article class="card ${sel?'sel':''}" data-key="${k}" aria-label="${title(a)}, ${droneLabel(a)}, ${STATES[st]}">
 <button class="head" data-fk="${k}-0" aria-pressed="${sel}" title="Select alert" onclick="pick('${k}',true)">
 <span class="ico ${st}">${ic(st==='closed'?'check':a.kind==='X_SIGN'?'x':'bang')}</span>
 <span class="tt"><span class="top"><span class="nm">${title(a)}</span><span class="pill ${st}">${STATES[st]}</span></span>
 <span class="meta">${droneLabel(a)}</span></span></button>
 <div class="tiles"><div class="tile"><b>${a.conf}<span class="u">%</span></b><small>${a.camera_test?'person confidence':'confidence'}</small></div>
 <div class="tile"><b>${a.dist.toFixed(1)}<span class="u">M</span></b><small>distance</small></div>
 <div class="tile"><b>${Math.round(a.bearing)}°</b><small>bearing</small></div>
 <div class="tile coords"><b>${pos?a.lat.toFixed(5)+', '+a.lon.toFixed(5):'—'}</b><small>Coordinates</small></div></div>
 ${acts}</article>`;}
function row(s,a){const k='a'+a.id,d=a.status==='dismissed';
 return `<button class="row" data-key="${k}" data-fk="${k}-0" onclick="pick('${k}',true)"><span class="ico ${d?'':'ok'}">${ic(d?(a.kind==='X_SIGN'?'x':'bang'):'check')}</span>
 <span class="tt"><span class="nm">${title(a)}</span><span class="meta">${droneLabel(a)}</span></span>
 <span class="go">${ic('chev')}</span></button>`;}
function droneRow(s,d){const k='d'+d.id,L=lost(s,d),sel=selected===k,low=d.battery!==255&&d.battery<25,ago=Math.max(0,Math.round(s.now-d.seen));
 const job=s.alerts.find(a=>a.kit&&a.kit.drone===d.id&&a.status==='confirmed');
 const batt=d.battery===255?'Battery unknown':ic('batt')+d.battery+'<span class="u">%</span>';
 const seg=(h,c)=>'<span class="seg'+(c?' '+c:'')+'">'+h+'</span>';
 const what=L?seg('No signal','bad')+seg('last heard '+(ago<90?ago+' s':Math.round(ago/60)+' min')+' ago')
  :seg(batt)+(job?seg('Sent to '+droneLabel(job)):low?seg('Low battery','warn'):seg(hasPos(d)?'Live':'No position'));
 return `<button class="row ${sel?'sel':''}" data-key="${k}" data-fk="${k}" aria-pressed="${sel}" title="${hasPos(d)?'Show on the map':'No position, not on the map'}" onclick="pick('${k}',true)">
 <span class="num ${L?'off':''}">${d.id}</span><span class="tt"><span class="nm">Drone ${d.id}</span>
 <span class="meta fl">${what}</span></span>${sel?'<span class="chk">'+ic('check')+'</span>':''}</button>`;}
const LOCAL=!embed&&['localhost','127.0.0.1','[::1]'].includes(location.hostname);
// ---------- traseu desenat pe harta ----------
// Doar pe laptopul statiei. Fiecare click pe harta adauga un punct; Save il trimite statiei, care il scrie intr-un fisier
// separat (route.geojson ramane neatins) si toate paginile deschise se incarca din nou cu el.
let drawPts=null,drawErr='';
function drawData(){return {type:'FeatureCollection',features:[
 {type:'Feature',properties:{},geometry:{type:'LineString',coordinates:drawPts.length>1?drawPts:[]}},
 ...drawPts.map((c,i)=>({type:'Feature',properties:{first:i===0},geometry:{type:'Point',coordinates:c}}))]};}
function drawSync(){const n=drawPts.length;map.getSource('draw').setData(drawData());
 $('draw-n').textContent=drawErr||(n?n+(n===1?' point':' points')+(n>1?' \u00b7 '+lineKm(drawPts):''):'Click the map to add points');
 $('draw-undo').disabled=!n;$('draw-save').disabled=n<2;}
function drawClick(e){drawErr='';drawPts.push([+e.lngLat.lng.toFixed(6),+e.lngLat.lat.toFixed(6)]);drawSync();}
function drawStart(){if(!map||drawPts)return;drawPts=[];drawErr='';
 if(!map.getSource('draw')){map.addSource('draw',{type:'geojson',data:drawData()});
  map.addLayer({id:'draw-casing',type:'line',source:'draw',layout:{'line-cap':'round','line-join':'round'},paint:{'line-color':'#0a1a2f','line-width':7.5,'line-opacity':.85}});
  map.addLayer({id:'draw-line',type:'line',source:'draw',layout:{'line-cap':'round','line-join':'round'},paint:{'line-color':'#a9ccff','line-width':4.5}});
  map.addLayer({id:'draw-pts',type:'circle',source:'draw',filter:['==',['geometry-type'],'Point'],
   paint:{'circle-radius':['case',['get','first'],7,5],'circle-color':'#fff','circle-stroke-color':'#0a1a2f','circle-stroke-width':2}});}
 document.body.classList.add('drawing','fleet-off');fleetTouched=true;map.on('click',drawClick);map.doubleClickZoom.disable();
 $('draw').hidden=false;drawSync();$('draw-undo').focus();}
function drawUndo(){drawErr='';drawPts.pop();drawSync();}
function drawEnd(){if(!drawPts)return;drawPts=null;map.off('click',drawClick);map.doubleClickZoom.enable();
 map.getSource('draw').setData({type:'FeatureCollection',features:[]});document.body.classList.remove('drawing');$('draw').hidden=true;
 if(lastState)render(lastState);}
function routePost(body){return fetch('/api/route',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}).then(r=>r.ok,()=>false);}
function drawSave(){$('draw-save').disabled=true;routePost({coords:drawPts}).then(ok=>{
 if(ok){location.reload();return;}drawErr='The station did not save the route. Try again.';drawSync();});}
function routeReset(){routePost({reset:true}).then(ok=>{if(ok)location.reload();});}
function routeActs(s){if(!LOCAL||drawPts)return '';
 return '<button class="link" data-fk="route-1" onclick="drawStart()">Draw New Route</button>'
  +(s.drawn?'<button class="link" data-fk="route-2" onclick="routeReset()">Use the Original Route</button>':'');}
let historyOpen=false;
function toggleHistory(){historyOpen=!historyOpen;if(lastState)render(lastState);}
function render(s){
 const owner=selectedDroneId(s);
 const video=$('video'),hide=owner!==CFG.cameraDrone;
 if(video.hidden!==hide){video.hidden=hide;syncVideo();}
 if(embed)return;
 const dr=Object.values(s.drones).filter(d=>!d.camera_test).sort((a,b)=>a.id-b.id),live=dr.filter(d=>!lost(s,d)).length,rev=s.alerts.filter(a=>a.status==='review').length;
 setHTML($('st-al'),rev+'<span class="u">'+(rev===1?'ALERT':'ALERTS')+'</span>');
 setHTML($('st-dr'),live+'/'+dr.length+'<span class="u">DRONES</span>');setText($('st-up'),stationClock.format(s.now*1000));
 ['ab','tb'].forEach(id=>{setText($(id),String(rev));if($(id).hidden!==!rev)$(id).hidden=!rev;});
 $('open-alerts').setAttribute('aria-label','Open alerts panel'+(rev?', '+rev+' to review':''));
 const titleText=(rev?'('+rev+') ':'')+'Runner Safety Base Station';if(document.title!==titleText)document.title=titleText;
 // sus: alertele care asteapta o decizie si cea selectata; restul, mai jos, pe un rand fiecare
 const top=s.alerts.filter(isOpen),rest=s.alerts.filter(a=>!isOpen(a));
 let h='';
 // fara alerte statia nu spune "totul e in regula": spune doar ce stie (daca aude drone sau nu)
 if(!s.alerts.length)h=live?`<div class="empty"><span class="okc idle">${ic('bell')}</span><h3>No Alerts</h3>
  <p>Detected help signals and fallen runners appear here for review.</p></div>`
  :`<div class="empty"><span class="okc idle">${ic('drone')}</span><h3>No Drones Live</h3><p>Nothing can be detected until a drone reports in.</p></div>`;
 else if(!s.alerts.some(isOpen))h=`<div class="clear"><span class="okc">${ic('check')}</span>Nothing is waiting for a decision.</div>`;
 h+=top.map(a=>card(s,a)).join('');
 if(rest.length){
  h+=`<button class="history-toggle" data-fk="history" onclick="toggleHistory()" aria-expanded="${historyOpen}">History (${rest.length}) <span aria-hidden="true">${historyOpen?'▾':'▸'}</span></button>`;
  if(historyOpen)h+=rest.map(a=>selected==='a'+a.id?card(s,a):row(s,a)).join('');
 }
 setHTML($('alist'),h);
 setHTML($('dlist'),dr.length?'<div class="group">'+dr.map(d=>droneRow(s,d)).join('')+'</div>'
  :'<div class="empty soft"><h3>Waiting for the First Drone</h3><p>Drones appear here as soon as the station hears from them.</p></div>');
 setHTML($('routeacts'),routeActs(s));
 setText($('raw'),s.raw.join('\\n')||'No packets yet.');}
// Selectie: click pe marker evidentiaza cardul (si deschide panoul lui); click pe card evidentiaza markerul si (doar atunci) duce harta la el.
function setSelection(key,fly){
 const previousDrone=lastState&&selectedDroneId(lastState);
 selected=key||null;
 const nextDrone=lastState&&selectedDroneId(lastState);
 if(followId!==null&&followId!==nextDrone){stopFollowing();map.stop();}
 focusPending=!!(selected&&fly&&!(previousDrone===nextDrone&&followId===nextDrone));
 if(lastState){render(lastState);drawMarkers(lastState);}}
function pick(key,fromCard){const next=selected===key?null:key;
 if(next&&!fromCard&&!embed){const name=key[0]==='a'?'alerts':'fleet';document.body.classList.remove(name+'-off');setTab(name);}
 setSelection(next,true);
 if(embed&&!fromCard)tell({type:'pick',key:selected});
 if(!selected)return;
 const c=document.querySelector('[data-key="'+key+'"]');if(c)c.scrollIntoView({block:'nearest',behavior:reduce?'auto':'smooth'});}
function beep(){try{const a=new AudioContext(),o=a.createOscillator();o.connect(a.destination);o.frequency.value=880;o.start();o.stop(a.currentTime+.4);}catch(e){}}
function linkState(ok){$('n-link').hidden=ok;$('st-up').parentNode.classList.toggle('stale',!ok);}
// ---------- video: un singur flux, cel dat statiei cu --video ----------
const vimg=$('vimg'),VSRC=vimg?.dataset.src;let vidDown=false,vidTry=0;
function syncVideo(){if(!vimg)return;
 if(document.hidden||$('video').hidden){if(vimg.hasAttribute('src'))vimg.removeAttribute('src');}
 else if(!vimg.hasAttribute('src')){vidDown=false;vidTry=0;vidShow();vimg.src=VSRC;}}
document.addEventListener('visibilitychange',syncVideo);syncVideo();
function vidShow(){if(!vimg)return;$('video').classList.toggle('down',vidDown);$('vmsg').hidden=!vidDown;}
function vidSize(){const big=$('video').classList.toggle('big');$('vsize').setAttribute('aria-pressed',big);
 $('vsize').setAttribute('aria-label',big?'Shrink the video':'Enlarge the video');}
if(vimg){vimg.addEventListener('error',()=>{if(vimg.hasAttribute('src')){vidDown=true;vidShow();}});vimg.addEventListener('load',()=>{vidDown=false;vidShow();});
}
// ---------- legatura cu statia ----------
async function post(u){try{await fetch(u,{method:'POST'});}catch(e){}tick(true);}
function act(id,action,drone){return post('/api/alert?id='+id+'&action='+action+(drone===undefined?'':'&drone='+drone));}
// Statia repornita poate avea alt video sau alt traseu: pagina (si harta din aplicatia de tableta) se incarca din nou.
let boot,vidWas,polling=false,refreshRequested=false;
async function tick(refresh=false){
 if(polling){if(refresh)refreshRequested=true;return;}
 polling=true;
 try{await updateStation();}finally{polling=false;if(refreshRequested){refreshRequested=false;tick();}}}
async function updateStation(){let s;try{s=await (await fetch('/api/state')).json();}catch(e){linkState(false);return;}
 const bk=s.boot+':'+s.route;if(boot===undefined)boot=bk;else if(bk!==boot&&!drawPts){location.reload();return;}
 // cu video prin statie: cand sursa nu raspunde, mesajul acopera ultimul cadru ramas; cand revine, fluxul se reia
 if(vimg&&s.video===false&&!vidDown){vidDown=true;vidShow();}
 if(vimg?.hasAttribute('src')&&s.video===true&&vidDown&&!vidWas){vimg.src=VSRC+(VSRC.includes('?')?'&':'?')+'r='+Date.now();}
 vidWas=s.video;
 linkState(true);lastState=s;render(s);       // panoul nu depinde de harta
 toastSync(s);
 try{drawMarkers(s);}catch(e){console.warn('map:',e);}
 if(vimg?.hasAttribute('src')&&vidDown&&++vidTry%5===0)vimg.src=VSRC;
 if(s.alerts.length>lastAlert){if(lastAlert||s.alerts.length){beep();const a=s.alerts[0];$('say').textContent='New alert: '+title(a)+', '+droneLabel(a)+', to review.';}
  lastAlert=s.alerts.length;}
 tellMap();}
// ---------- nota de alerta noua: cat timp panoul de alerte nu se vede, alerta iese din clopotel ----------
// Alertele gasite la prima citire nu sunt "noi". O alerta e recunoscuta dupa numar si ora, ca statia repornita o ia de la 1.
const TOAST_MS=12000,akey=a=>a.id+':'+a.time;let known=null,tq=[],tkey=null,ttimer=0;
const alertsVisible=()=>matchMedia('(min-width:960px)').matches?!document.body.classList.contains('alerts-off'):document.body.dataset.tab==='alerts';
function toastHTML(a,more){
 return `<button class="th" data-fk="t0" title="Open in the alerts panel" aria-label="${title(a)}, ${droneLabel(a)}, to review. Opens it in the alerts panel" onclick="toastOpen(${a.id})">
 <span class="ico review">${ic(a.kind==='X_SIGN'?'x':'bang')}</span>
 <span class="tt"><span class="nm">${title(a)}</span><span class="meta">${droneLabel(a)}</span></span>
 <span class="go">${ic('chev')}</span></button>
 <div class="acts"><button class="btn pri" data-fk="t1" onclick="toastAct(${a.id},'confirm')">Confirm</button><button class="btn" data-fk="t2" onclick="toastAct(${a.id},'dismiss')">False Alarm</button></div>
 ${more?'<p class="tm">'+more+' more new alert'+(more>1?'s':'')+'</p>':''}`;}
function toastSync(s){if(embed)return;const first=!known;if(first)known=new Set();
 const fresh=s.alerts.filter(a=>!known.has(akey(a)));fresh.forEach(a=>known.add(akey(a)));
 const wait=new Set(s.alerts.filter(a=>a.status==='review').map(akey));
 tq=alertsVisible()?[]:tq.filter(k=>wait.has(k)).concat(first?[]:fresh.filter(a=>a.status==='review').sort((x,y)=>x.time-y.time||x.id-y.id).map(akey));
 const a=tq.length?s.alerts.find(x=>akey(x)===tq[0]):null,k=a?akey(a):null,el=$('toast');
 if(a)setHTML($('toast-in'),toastHTML(a,tq.length-1));
 el.classList.toggle('on',!!a);
 if(k===tkey)return;
 const swap=!!(k&&tkey);tkey=k;clearTimeout(ttimer);
 el.classList.remove('sw');
 if(!k)return;
 ttimer=setTimeout(()=>{tq=tq.filter(x=>x!==k);if(lastState)toastSync(lastState);},TOAST_MS);
 if(swap){void el.offsetWidth;el.classList.add('sw');}        // o alerta ii ia locul alteia: doar textul se schimba
 else{const b=$('open-alerts');b.classList.remove('ring');void b.offsetWidth;b.classList.add('ring');}}
function toastDrop(id){const a=lastState&&lastState.alerts.find(x=>x.id===id);if(a)tq=tq.filter(k=>k!==akey(a));if(lastState)toastSync(lastState);}
function toastAct(id,action){toastDrop(id);act(id,action);}
// atinsa, nota deschide panoul de alerte la alerta ei si duce harta la marker
function toastOpen(id){const key='a'+id;tq=[];document.body.classList.remove('alerts-off');setTab('alerts');
 if(selected===key)selected=null;pick(key,true);
 if(lastState)toastSync(lastState);}
setTab('alerts');
document.addEventListener('DOMContentLoaded',()=>{try{initMap();}catch(e){mapFail("The map didn't start. Alerts still work in the panel.");}},{once:true});
setInterval(tick,1000);tick();
</script></body></html>"""


def map_config():
    return {
        "center": ROUTE_CENTER, "route": "/route.geojson", "cameraDrone": C.LAPTOP_CAMERA_DRONE_ID,
        "pitch": C.MAP_PITCH_DEG, "bearing": C.MAP_BEARING_DEG,
        "defaultBase": C.MAP_DEFAULT_BASE,
        "base": {"tiles": C.MAP_BASE_TILES, "attribution": C.MAP_BASE_ATTRIBUTION},
        "sat": {"tiles": C.MAP_SAT_TILES, "maxzoom": C.MAP_SAT_MAXZOOM, "attribution": C.MAP_SAT_ATTRIBUTION},
        "dem": {"tiles": DEM_TILES or C.MAP_DEM_TILES, "encoding": C.MAP_DEM_ENCODING, "maxzoom": C.MAP_DEM_MAXZOOM,
                "exaggeration": C.MAP_DEM_EXAGGERATION, "attribution": C.MAP_DEM_ATTRIBUTION,
                "resolution": C.MAP_DEM_RESOLUTION_M},
        "kitSpeed": C.KIT_DRONE_SPEED_MPS,
        "vector": {"url": C.MAP_VECTOR_URL, "glyphs": C.MAP_GLYPHS_URL},
        "fx": {"enabled": C.MAP_FX, "tilePx": C.MAP_FX_TILE_PX, "sunAz": C.MAP_SUN_AZIMUTH_DEG,
               "sunAlt": C.MAP_SUN_ALTITUDE_DEG, "shade": C.MAP_FX_SHADE, "trees": C.MAP_TREES, "post": C.MAP_POST_FX}}


def head_extra():
    """Bibliotecile incarcate de pagina; adresele sunt in config.py. Interfata foloseste fonturile sistemului."""
    tags = [f'<link rel="stylesheet" href="{C.MAPLIBRE_CSS}" media="print" onload="this.media=\'all\'">',
            f'<script defer src="{C.MAPLIBRE_JS}"></script>']
    if C.MAP_FX:
        tags.append('<script defer src="/map_fx.js"></script>')
    return "\n".join(tags)


def video_html():
    """Caseta video din pagina: un singur flux, cel dat cu --video; fara adresa, un mesaj scurt."""
    if not VIDEO_URL:
        return ('<div class="pip none" id="video" hidden><div class="pip-msg"><b>No Video Feed</b>'
                '<span>Start the station with <code>--video</code> to watch the drone camera here.</span></div></div>')
    return ('<figure class="pip" id="video" hidden>'
            f'<img id="vimg" data-src="{html.escape("/video" if VIDEO_RELAY else VIDEO_URL, quote=True)}" '
            f'alt="Live video from Drone {C.LAPTOP_CAMERA_DRONE_ID}">'
            f'<figcaption class="chip">Drone {C.LAPTOP_CAMERA_DRONE_ID} camera</figcaption>'
            '<div class="pip-msg" id="vmsg" hidden><b>Video Feed Not Reachable</b>'
            + ('<span>The camera is off or its program stopped. The picture comes back by itself.</span></div>'
               if VIDEO_RELAY else
               '<span>Check the address given to <code>--video</code>. Trying again every 5 seconds.</span></div>') +
            '<button class="ctl glass" id="vsize" aria-label="Enlarge the video" aria-pressed="false" title="Resize" '
            'onclick="vidSize()"><svg class="i" viewBox="0 0 24 24" aria-hidden="true">'
            '<path d="M14 5h5v5 M19 5l-6 6 M10 19H5v-5 M5 19l6-6"/></svg></button></figure>')


VIDEO_STALE_S = 3.0                  # fara cadru nou atat timp, sursa e socotita oprita
_frames = threading.Condition()
_frame = {"jpeg": None, "at": 0.0, "n": 0}
_feed = []                           # firul care citeste sursa, pornit la prima cerere


def video_feed():
    """Citeste fara oprire fluxul MJPEG de la --video si tine minte ultimul cadru. Daca sursa cade sau ingheata (program
    repornit, camera scoasa), se leaga din nou; paginile deschise raman pe /video si primesc cadrele cand revin."""
    while True:
        try:
            with urllib.request.urlopen(VIDEO_URL, timeout=4) as up:       # si citirea are 4 s: o sursa muta se reia
                buf = b""
                while True:
                    chunk = up.read1(65536)
                    if not chunk:
                        break
                    buf += chunk
                    while True:
                        start = buf.find(b"\xff\xd8")
                        end = buf.find(b"\xff\xd9", start + 2) if start >= 0 else -1
                        if end < 0:
                            break
                        with _frames:
                            _frame.update(jpeg=buf[start:end + 2], at=time.time(), n=_frame["n"] + 1)
                            _frames.notify_all()
                        buf = buf[end + 2:]
                    if len(buf) > 4_000_000:                               # nu e un flux de imagini
                        break
        except (OSError, ValueError):
            pass
        time.sleep(1)


def video_start():
    with _frames:
        if not _feed:
            _feed.append(threading.Thread(target=video_feed, daemon=True))
            _feed[0].start()


def video_up():
    """Cu --relay-video: vin cadre noi de la sursa? (None fara releu.) Pagina acopera atunci ultimul cadru ramas pe ecran."""
    if not (VIDEO_RELAY and VIDEO_URL):
        return None
    video_start()
    return time.time() - _frame["at"] < VIDEO_STALE_S


def load_route(path):
    """Citeste traseul (GeoJSON, coordonate [lon, lat]) si centrul lui; fara fisier, harta porneste fara traseu."""
    global ROUTE_BYTES, ROUTE_CENTER, ROUTE_LEGEND
    ROUTE_LEGEND = ""
    try:
        with open(path, "rb") as f:
            ROUTE_BYTES = f.read()
        route = json.loads(ROUTE_BYTES)
        lines = [f for f in route["features"] if f["geometry"]["type"] == "LineString"]
        pts = [point for line in lines for point in line["geometry"]["coordinates"]]
        main = next((f for f in lines if (f.get("properties") or {}).get("role") == "route"), None)
        if lines:
            coords = (main or lines[0])["geometry"]["coordinates"]
            if coords and coords[-1] != coords[0]:
                coords.append(coords[0])
                ROUTE_BYTES = json.dumps(route).encode()
            km = sum(6371 * math.hypot(math.radians(b[0]-a[0]) * math.cos(math.radians((a[1]+b[1])/2)),
                                      math.radians(b[1]-a[1])) for a, b in zip(coords, coords[1:]))
            ROUTE_LEGEND = f'<li><i class="lg route"></i><span>Route ({km:.1f} km)</span></li>'
        ROUTE_CENTER = [sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)]
    except (OSError, ValueError, KeyError, ZeroDivisionError) as e:
        ROUTE_BYTES = None
        print("traseu indisponibil:", e)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype, negotiate_gzip=False):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        if negotiate_gzip:
            self.send_header("Vary", "Accept-Encoding")
            encodings = self.headers.get("Accept-Encoding", "").lower().split(",")
            if len(body) >= 1024 and any(token.strip() == "gzip" for token in encodings):
                body = gzip.compress(body, compresslevel=1)
                self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def relay_video(self):
        """Fluxul MJPEG de la --video, dat mai departe din ultimul cadru citit de video_feed. Tableta are nevoie doar de
        portul statiei, sursa poate asculta numai pe laptop (127.0.0.1), iar legatura ramane deschisa cat sursa lipseste."""
        video_start()
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        sent = 0
        try:
            while True:
                with _frames:
                    _frames.wait_for(lambda: _frame["n"] != sent, timeout=10)
                    n, jpeg = _frame["n"], _frame["jpeg"]
                if n == sent or jpeg is None:
                    continue
                sent = n
                self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n" % len(jpeg)
                                 + jpeg + b"\r\n")
        except OSError:                      # pagina s-a inchis
            pass

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            page = (PAGE.replace("__VIDEO__", video_html()).replace("__HEAD_EXTRA__", head_extra())
                    .replace("__BODY_CLASS__", "" if VIDEO_URL else "novideo")
                    .replace("__ROUTE_LEGEND__", ROUTE_LEGEND)
                    .replace("__MAP_CONFIG__", json.dumps(map_config())))
            self._send(200, page.encode(), "text/html; charset=utf-8")
        elif path == "/halo.png":
            with open(os.path.join(os.path.dirname(__file__), "halo.png"), "rb") as logo:
                self._send(200, logo.read(), "image/png")
        elif path == "/route.geojson" and ROUTE_BYTES is not None:
            self._send(200, ROUTE_BYTES, "application/geo+json")
        elif path == "/map_fx.js":           # aspectul "teren" al hartii; fara fisier, pagina ramane pe harta simpla
            try:
                with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "map_fx.js"), "rb") as f:
                    self._send(200, f.read(), "text/javascript; charset=utf-8")
            except OSError:
                self._send(404, b"not found", "text/plain")
        elif path == "/api/state":
            video = video_up()
            with LOCK:
                body = json.dumps({**STATE, "here": HERE, "boot": BOOT, "route": ROUTE_REV, "drawn": ROUTE_DRAWN,
                                   "video": video, "now": time.time()}, separators=(",", ":")).encode()
            self._send(200, body, "application/json", negotiate_gzip=True)
        elif path == "/video" and VIDEO_RELAY and VIDEO_URL:
            self.relay_video()
        else:
            self._send(404, b"not found", "text/plain")

    def do_POST(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)

        def num(key):
            try:
                return int(q.get(key, ["0"])[0])
            except ValueError:
                return 0
        if u.path == "/api/ack":             # "am chemat ajutor": ruta de dinainte, pastrata
            alert_action(num("id"), "help")
            self._send(200, b"{}", "application/json")
        elif u.path == "/api/alert":         # confirm | dismiss | kit (cu drone=ID) | close | undo
            ok = alert_action(num("id"), q.get("action", [""])[0], num("drone"))
            self._send(200 if ok else 409, json.dumps({"ok": ok}).encode(), "application/json")
        elif u.path in ("/api/here", "/api/route"):
            # /api/here: locul laptopului, {"lat", "lon", "acc"} sau {"clear": true}
            # /api/route: traseul desenat in pagina, {"coords": [[lon, lat], ...]} sau {"reset": true}
            # Doar de pe laptopul statiei si doar ca JSON, ca alt aparat sau o pagina straina din acelasi browser
            # sa nu le poata schimba.
            local = self.client_address[0] in ("127.0.0.1", "::1", "::ffff:127.0.0.1")
            if not local or not (self.headers.get("Content-Type") or "").startswith("application/json"):
                self._send(403, b'{"ok": false}', "application/json")
                return
            try:
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n)) if 0 < n <= 200000 else {}
            except ValueError:
                body = {}
            if not isinstance(body, dict):
                body = {}
            if u.path == "/api/route":
                ok = reset_route() if body.get("reset") is True else save_route(body.get("coords") or [])
            else:
                ok = clear_here() if body.get("clear") is True else set_here(body.get("lat"), body.get("lon"), body.get("acc"))
            self._send(200 if ok else 400, json.dumps({"ok": ok}).encode(), "application/json")
        else:
            self._send(404, b"not found", "text/plain")


def main():
    global VIDEO_URL, VIDEO_RELAY, DEM_TILES, ROUTE_ORIGINAL, ROUTE_DRAWN
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", default="", help="adresa fluxului de pe drona, ex. http://192.168.1.50:8080/stream")
    ap.add_argument("--relay-video", action="store_true",
                    help="statia trece ea imaginea mai departe (pagina cere /video): tableta are nevoie doar de portul statiei")
    ap.add_argument("--udp-port", type=int, default=C.BASE_UDP_PORT)
    ap.add_argument("--http-port", type=int, default=C.BASE_HTTP_PORT)
    ap.add_argument("--serial", default="", help="port serial al receptorului radio, ex. COM5")
    ap.add_argument("--baud", type=int, default=9600)
    ap.add_argument("--route", default="",
                    help="traseul cursei, GeoJSON cu coordonate [lon, lat]; implicit cel desenat in pagina, daca exista, "
                         "altfel " + C.ROUTE_FILE)
    ap.add_argument("--dem-url", default="", help="alta sursa de relief (tigle raster-dem); implicit cea din config.py")
    ap.add_argument("--here", default="", metavar="LAT,LON",
                    help="locul laptopului, pentru camera de test (altfel se poate lua din browser, din pagina statiei)")
    args = ap.parse_args()
    if args.here and not set_here(*(args.here.split(",") + [None, None])[:2], src="typed"):
        ap.error("--here asteapta LAT,LON, de exemplu --here 46.7712,23.6236")
    VIDEO_URL = args.video
    VIDEO_RELAY = args.relay_video
    DEM_TILES = args.dem_url
    ROUTE_ORIGINAL = args.route or os.path.join(os.path.dirname(os.path.abspath(__file__)), C.ROUTE_FILE)
    ROUTE_DRAWN = not args.route and os.path.exists(DRAWN_PATH)
    load_route(DRAWN_PATH if ROUTE_DRAWN else ROUTE_ORIGINAL)
    for alert in STATE["alerts"]:
        fill_demo_location(alert)
    threading.Thread(target=udp_listener, args=(args.udp_port,), daemon=True).start()
    if args.serial:
        threading.Thread(target=serial_listener, args=(args.serial, args.baud), daemon=True).start()
    print(f"Statia de baza: http://localhost:{args.http_port}   (UDP {args.udp_port})")
    ThreadingHTTPServer(("0.0.0.0", args.http_port), Handler).serve_forever()


if __name__ == "__main__":
    main()
