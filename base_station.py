"""Statia de baza: primeste pachete (UDP sau port serial), arata harta si alertele in browser.
Doar biblioteca standard.   python base_station.py [--video http://IP_PI:8080/stream] [--serial COM5]"""
import argparse
import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import config as C
from link import FLAG_GPS, FLAG_SIM, KIND_NAMES, MSG_STATUS, PACKET_SIZE, Packet

STATE = {"alerts": [], "drones": {}, "raw": []}
LOCK = threading.Lock()
VIDEO_URL = ""


def handle_packet(data, now=None):
    now = now or time.time()
    p = Packet.unpack(data)
    with LOCK:
        STATE["raw"] = ([f"{time.strftime('%H:%M:%S', time.localtime(now))}  {data.hex()}"] + STATE["raw"])[:8]
        STATE["drones"][p.drone_id] = {
            "id": p.drone_id, "lat": p.lat, "lon": p.lon, "battery": p.battery_pct,
            "gps": bool(p.flags & FLAG_GPS), "sim": bool(p.flags & FLAG_SIM), "seen": now}
        if p.kind != MSG_STATUS:
            STATE["alerts"].insert(0, {
                "id": len(STATE["alerts"]) + 1, "kind": KIND_NAMES.get(p.kind, "?"), "drone": p.drone_id,
                "track": p.track_id, "lat": p.lat, "lon": p.lon, "gps": bool(p.flags & FLAG_GPS),
                "sim": bool(p.flags & FLAG_SIM), "dist": p.dist_m, "bearing": p.bearing_deg,
                "conf": p.conf_pct, "time": now, "ack": False})
    return p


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


PAGE = """<!doctype html><html lang="ro"><head><meta charset="utf-8"><title>Statie de baza</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>
body{margin:0;font-family:system-ui,sans-serif;background:#111;color:#eee;display:grid;grid-template-columns:1fr 380px;height:100vh}
#left{display:grid;grid-template-rows:1fr 1fr;min-height:0}#map{min-height:0}
#video{background:#000;display:flex;align-items:center;justify-content:center;min-height:0}
#video img{max-width:100%;max-height:100%}
#side{overflow:auto;padding:12px;border-left:1px solid #333}
h2{font-size:14px;text-transform:uppercase;color:#aaa;margin:14px 0 6px}
.card{background:#1c1c1c;border-left:4px solid #d33;padding:8px 10px;margin-bottom:8px;border-radius:4px}
.card.ack{border-color:#3a3;opacity:.7}.card b{font-size:16px}
.tag{font-size:11px;background:#444;border-radius:3px;padding:1px 5px;margin-left:4px}
button{background:#d33;color:#fff;border:0;padding:6px 10px;border-radius:4px;cursor:pointer;margin-top:6px}
.drone{font-size:13px;padding:3px 0}pre{font-size:11px;color:#8c8;white-space:pre-wrap;word-break:break-all}
</style></head><body>
<div id="left"><div id="map"></div><div id="video">__VIDEO__</div></div>
<div id="side"><h2>Alerte</h2><div id="alerts"></div><h2>Drone</h2><div id="drones"></div>
<h2>Ultimele pachete radio (20 de octeti)</h2><pre id="raw"></pre></div>
<script>
const NAMES={FALLEN:"Om cazut",X_SIGN:"Semnal de ajutor"};
let map=null,markers={},lastAlert=0,centered=false;
try{map=L.map('map').setView([46.77,23.59],13);
L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{attribution:'&copy; OpenStreetMap'}).addTo(map);}catch(e){
document.getElementById('map').textContent='Harta indisponibila (fara internet)';}
function beep(){try{const a=new AudioContext(),o=a.createOscillator();o.connect(a.destination);o.frequency.value=880;o.start();o.stop(a.currentTime+.4);}catch(e){}}
function mark(key,lat,lon,color,label){if(!map||(!lat&&!lon))return;
 if(!markers[key])markers[key]=L.circleMarker([lat,lon],{radius:9,color:color,fillOpacity:.7}).addTo(map);
 markers[key].setLatLng([lat,lon]).setStyle({color:color}).bindTooltip(label);
 if(!centered){map.setView([lat,lon],16);centered=true;}}
async function ack(id){await fetch('/api/ack?id='+id,{method:'POST'});tick();}
async function tick(){const s=await (await fetch('/api/state')).json();
 document.getElementById('alerts').innerHTML=s.alerts.map(a=>`<div class="card ${a.ack?'ack':''}">
 <b>${NAMES[a.kind]||a.kind}</b>${a.sim?'<span class="tag">simulat</span>':''}<br>
 drona ${a.drone} &middot; persoana #${a.track} &middot; ${new Date(a.time*1000).toLocaleTimeString()}<br>
 ${a.dist.toFixed(1)} m de drona, directie ${a.bearing.toFixed(0)}&deg;<br>
 ${(a.lat||a.lon)?a.lat.toFixed(6)+', '+a.lon.toFixed(6)+(a.gps?' (GPS)':' (pozitie manuala)'):'fara pozitie'}<br>
 ${a.ack?'Echipa medicala trimisa':`<button onclick="ack(${a.id})">Confirma si trimite echipa</button>`}</div>`).join('')||'Nicio alerta.';
 document.getElementById('drones').innerHTML=Object.values(s.drones).map(d=>`<div class="drone">
 Drona ${d.id}${d.sim?'<span class="tag">simulata</span>':''} &middot; baterie ${d.battery==255?'?':d.battery+'%'}
 &middot; ${s.now-d.seen<6?'activa':'fara semnal'}</div>`).join('');
 document.getElementById('raw').textContent=s.raw.join('\\n');
 Object.values(s.drones).forEach(d=>mark('d'+d.id,d.lat,d.lon,d.sim?'#888':'#39f','Drona '+d.id+(d.sim?' (simulata)':'')));
 s.alerts.forEach(a=>mark('a'+a.id,a.lat,a.lon,a.ack?'#3a3':'#d33',NAMES[a.kind]||a.kind));
 if(s.alerts.length>lastAlert){if(lastAlert||s.alerts.length)beep();lastAlert=s.alerts.length;}}
setInterval(tick,1000);tick();
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            video = f'<img src="{VIDEO_URL}" alt="video">' if VIDEO_URL else "Fara flux video (porniti cu --video)"
            self._send(200, PAGE.replace("__VIDEO__", video).encode(), "text/html; charset=utf-8")
        elif path == "/api/state":
            with LOCK:
                body = json.dumps({**STATE, "now": time.time()}).encode()
            self._send(200, body, "application/json")
        else:
            self._send(404, b"not found", "text/plain")

    def do_POST(self):
        u = urlparse(self.path)
        if u.path == "/api/ack":
            aid = int(parse_qs(u.query).get("id", ["0"])[0])
            with LOCK:
                for a in STATE["alerts"]:
                    if a["id"] == aid:
                        a["ack"] = True
            self._send(200, b"{}", "application/json")
        else:
            self._send(404, b"not found", "text/plain")


def main():
    global VIDEO_URL
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", default="", help="adresa fluxului de pe drona, ex. http://192.168.1.50:8080/stream")
    ap.add_argument("--udp-port", type=int, default=C.BASE_UDP_PORT)
    ap.add_argument("--http-port", type=int, default=C.BASE_HTTP_PORT)
    ap.add_argument("--serial", default="", help="port serial al receptorului radio, ex. COM5")
    ap.add_argument("--baud", type=int, default=9600)
    args = ap.parse_args()
    VIDEO_URL = args.video
    threading.Thread(target=udp_listener, args=(args.udp_port,), daemon=True).start()
    if args.serial:
        threading.Thread(target=serial_listener, args=(args.serial, args.baud), daemon=True).start()
    print(f"Statia de baza: http://localhost:{args.http_port}   (UDP {args.udp_port})")
    ThreadingHTTPServer(("0.0.0.0", args.http_port), Handler).serve_forever()


if __name__ == "__main__":
    main()
