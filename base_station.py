"""Statia de baza: primeste pachete (UDP sau port serial), arata harta si alertele in browser.
Doar biblioteca standard.   python base_station.py [--video http://IP_PI:8080/stream] [--serial COM5]"""
import argparse
import json
import os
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
DEM_TILES = ""                       # --dem-url: alta sursa de relief (sau una gresita, pentru testul de fallback)
ROUTE_BYTES = None
ROUTE_CENTER = [23.59, 46.77]        # [lon, lat]; inlocuit cu centrul traseului la incarcare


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
<meta name="viewport" content="width=device-width, initial-scale=1">
__HEAD_EXTRA__
<style>
:root{--bg:#f2e8d5;--rail:#2e392c;--rail-on:#1c2d20;--rail-ic:#b4b2a4;--green:#215d3f;--orange:#e8692b;--peach:#fde1c3;
--ink:#1f2421;--muted:#8d877e;--text2:#6f6961;--card:#f7f1e3;--card2:#fffaf0;--line:#ddd3c0;--red:#b8322a;--red-soft:#f4dcd6;
--f-cond:"Barlow Condensed","Arial Narrow",sans-serif;--f-body:"Barlow",system-ui,sans-serif;--f-mono:ui-monospace,"SF Mono",Menlo,Consolas,monospace}
*{box-sizing:border-box}
body{margin:0;font:14px/1.4 var(--f-body);background:var(--bg);color:var(--ink);display:grid;grid-template-columns:56px 1fr 400px;height:100vh;overflow:hidden}
button{font:inherit;color:inherit;cursor:pointer}
/* --- bara din stanga --- */
#rail{background:var(--rail);display:flex;flex-direction:column;align-items:center;padding:10px 0;gap:4px;box-shadow:1px 0 #00000014}
#rail .brand{width:38px;height:38px;margin-bottom:12px}
#rail button{width:56px;height:46px;background:none;border:0;border-left:3px solid transparent;color:var(--rail-ic);display:flex;align-items:center;justify-content:center}
#rail button:hover{color:#fff}#rail button.on{background:var(--rail-on);border-left-color:var(--orange);color:#fff}
#rail svg{width:22px;height:22px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
#rail .grow{flex:1}
.link{display:flex;flex-direction:column;align-items:center;gap:5px;font:600 10px var(--f-cond);letter-spacing:.08em;color:var(--rail-ic);text-align:center}
.link i{width:9px;height:9px;border-radius:50%;background:#6fbf8b;box-shadow:0 0 0 3px #6fbf8b33}
.link.off i{background:var(--red);box-shadow:0 0 0 3px #b8322a44}.link.off{color:#f0b3ad}
/* --- coloana hartii --- */
#left{display:grid;grid-template-rows:58fr auto 42fr;min-height:0;min-width:0}
.lay-map #left{grid-template-rows:1fr auto auto}.lay-video #left{grid-template-rows:0 0 1fr}
.lay-video #mapwrap,.lay-video #strip{visibility:hidden;overflow:hidden;padding:0;border:0}
#mapwrap{position:relative;min-height:0;background:#e6dcc4}#map{position:absolute;inset:0}
#mapmsg{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;padding:24px;text-align:center;color:var(--text2);font-size:15px}
.float{position:absolute;z-index:5;background:var(--card);border-radius:8px;box-shadow:0 0 0 1px #1e181226,0 2px 6px #281e141f}
#brandcard{top:12px;left:12px;padding:8px 14px 9px}
#brandcard b{display:block;font:700 24px/1 var(--f-cond);letter-spacing:.05em;text-transform:uppercase}
#brandcard span{display:block;margin-top:4px;font:500 10.5px/1 var(--f-cond);letter-spacing:.22em;color:var(--muted);text-transform:uppercase}
#mapbar{position:absolute;top:12px;right:12px;z-index:5;display:flex;gap:8px;align-items:stretch;flex-wrap:wrap;justify-content:flex-end;max-width:calc(100% - 260px)}
.seg,.btn{display:flex;background:var(--card);border-radius:8px;box-shadow:0 0 0 1px #1e181226,0 2px 6px #281e141f;overflow:hidden;border:0;padding:0}
.seg button,.btn{font:600 13px var(--f-cond);letter-spacing:.06em;text-transform:uppercase;color:var(--text2)}
.seg button{background:none;border:0;padding:7px 11px}.btn{padding:7px 12px;color:var(--ink)}
.seg button.on{background:var(--ink);color:var(--card2)}.seg button:disabled{opacity:.4;cursor:not-allowed}
.seg button:hover:not(.on):not(:disabled),.btn:hover{background:var(--peach);color:var(--ink)}
#mapnote{position:absolute;top:74px;left:12px;z-index:5;background:var(--peach);color:#7c3a12;border-left:3px solid var(--orange);font-size:12.5px;font-weight:600;padding:7px 10px;border-radius:0 6px 6px 0;max-width:60%;box-shadow:0 2px 6px #281e141f}
.maplibregl-ctrl-top-right{top:46px}.maplibregl-ctrl-top-right .maplibregl-ctrl{margin:10px 12px 0 0}
.maplibregl-ctrl-group{background:var(--card)!important;border-radius:8px!important;box-shadow:0 0 0 1px #1e181226,0 2px 6px #281e141f!important}
.maplibregl-ctrl-group button+button{border-top:1px solid var(--line)!important}
.maplibregl-ctrl-scale{background:#f7f1e3d9!important;border-color:var(--ink)!important;color:var(--ink)!important;font:600 11px var(--f-cond)!important;letter-spacing:.05em}
.maplibregl-ctrl-attrib{background:#f7f1e3d9!important;font:11px var(--f-body)!important;color:var(--text2)}.maplibregl-ctrl-attrib a{color:var(--text2)!important}
/* --- markere pe harta --- */
.mk{position:relative;cursor:pointer}
.mk i{display:block;width:15px;height:15px;border-radius:50%;background:var(--green);border:2.5px solid var(--card2);box-shadow:0 0 0 1.5px var(--ink),0 2px 5px #0006}
.mk span{position:absolute;left:22px;top:-5px;white-space:nowrap;font:600 12.5px/1.15 var(--f-cond);letter-spacing:.06em;text-transform:uppercase;
 color:var(--card2);background:#1f2421ee;border-radius:5px;padding:3px 7px 4px;box-shadow:0 2px 5px #0004}
.mk small{display:block;font:500 10.5px/1.2 var(--f-body);letter-spacing:.01em;text-transform:none;color:#d8d2c2}
.mk.sim i{background:#8d877e}.mk.lost i{background:#5d5a56;border-style:dashed}.mk.lost span{background:#5d5a56ee}
.mk.alert i{background:var(--red);border-radius:3px;transform:rotate(45deg)}.mk.alert span{background:#8f2b22f2}
.mk.alert.ack i{background:var(--green)}.mk.alert.ack span{background:#215d3ff2}
.mk.sel i{box-shadow:0 0 0 2px var(--ink),0 0 0 5px var(--orange),0 2px 6px #0008}
.mk.sel span{background:var(--peach);color:var(--ink);box-shadow:0 0 0 1.5px var(--orange),0 2px 5px #0004}.mk.sel small{color:var(--text2)}
.mk.pt{cursor:default}.mk.pt i{width:13px;height:13px;background:var(--card2);border:3px solid var(--ink);box-shadow:0 2px 5px #0006}
.mk.pt.access i{border-color:var(--green);border-radius:3px}.mk.pt.sector i{display:none}
.mk.pt.sector span{left:0;transform:translateX(-50%);background:var(--ink);color:var(--peach);box-shadow:0 0 0 1px var(--peach),0 2px 5px #0004}
/* --- banda de sub harta --- */
#strip{display:flex;gap:8px;padding:8px 12px;overflow-x:auto;border-top:1px solid var(--line);background:var(--bg)}
.step{flex:none;display:flex;align-items:center;gap:10px;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:6px 14px 6px 10px;text-align:left}
button.step:hover{background:var(--peach);border-color:var(--orange)}div.step{cursor:default}
.step .t{font:500 10px/1 var(--f-cond);letter-spacing:.14em;text-transform:uppercase;color:var(--muted)}
.step .v{font:600 14px/1.2 var(--f-cond);letter-spacing:.05em;text-transform:uppercase;color:var(--ink);margin-top:3px}
.lg{flex:none;width:26px;height:0;border-top:4px solid var(--orange)}
.lg.sector{border-top:4px dashed var(--ink)}
.lg.dot{width:13px;height:13px;border:2.5px solid var(--card2);border-radius:50%;background:var(--green);box-shadow:0 0 0 1.5px var(--ink)}
.lg.dot.start{background:var(--card2);border:3px solid var(--ink);box-shadow:none}
.lg.dot.access{background:var(--card2);border:3px solid var(--green);border-radius:3px;box-shadow:none}
.lg.dot.sim{background:#8d877e}.lg.dot.alert{background:var(--red);border-radius:3px;transform:rotate(45deg)}
/* --- video --- */
#video{background:#161a17;color:#b4b2a4;display:flex;align-items:center;justify-content:center;min-height:0;overflow:hidden;font-size:13px}
#video img{max-width:100%;max-height:100%}
.lay-map #video{height:0}.novideo.lay-map #video{height:auto;padding:7px 12px;font-size:12px}
/* --- panoul din dreapta --- */
#side{overflow:auto;padding:12px 14px 20px;border-left:1px solid var(--line);background:var(--bg)}
#stats{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}
.stat{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:8px 10px}
.stat span{display:block;font:500 10px/1 var(--f-cond);letter-spacing:.14em;text-transform:uppercase;color:var(--muted)}
.stat b{display:block;margin-top:5px;font:700 24px/1 var(--f-cond);letter-spacing:.02em;font-variant-numeric:tabular-nums}
.stat.hot{background:var(--red-soft);border-color:#e3b3ac}.stat.hot b{color:var(--red)}
h2{font:600 14px/1 var(--f-cond);letter-spacing:.1em;text-transform:uppercase;color:var(--ink);margin:18px 0 10px;padding-bottom:7px;border-bottom:1px solid var(--line);position:relative}
h2:after{content:"";position:absolute;left:0;bottom:-1px;width:44px;height:2px;background:var(--orange)}
.card{display:flex;gap:10px;background:var(--card);border:1px solid var(--line);border-left:4px solid var(--red);padding:10px 12px;margin-bottom:8px;border-radius:8px;cursor:pointer}
.card .ic{flex:none;width:30px;height:30px;border-radius:50%;background:var(--red);color:#fff;font:700 18px/30px var(--f-cond);text-align:center}
.card .bd{flex:1;min-width:0}.card b{font:700 18px/1.1 var(--f-cond);letter-spacing:.05em;text-transform:uppercase}
.card .num{font:600 14px var(--f-cond);color:var(--muted);margin-left:4px}
.card .meta{font-size:13px;color:var(--text2);margin-top:2px}
.card.ack{border-left-color:var(--green)}.card.ack .ic{background:var(--green)}.card.ack b{color:var(--text2)}
.card.sel,.drone.sel{background:var(--peach);border-color:var(--orange);box-shadow:0 0 0 1px var(--orange)}
.pos{display:block;font-size:12px;color:var(--text2);margin-top:6px;padding-top:6px;border-top:1px dashed var(--line)}
.pos .xy{font:12px var(--f-mono);color:var(--ink)}
.tag{display:inline-block;vertical-align:2px;font:600 10.5px/1 var(--f-cond);letter-spacing:.1em;text-transform:uppercase;background:#e4e1d2;color:var(--text2);border-radius:999px;padding:3px 7px;margin-left:6px}
.tag.sim{background:#f5e6c6;color:#7c5212}.tag.lost{background:var(--red-soft);color:#7d1d16}
.card button{background:var(--ink);color:var(--card2);border:0;padding:8px 12px;border-radius:7px;margin-top:9px;font:600 13.5px var(--f-cond);letter-spacing:.07em;text-transform:uppercase;width:100%}
.card button:hover{background:var(--green)}
.done{margin-top:8px;font:600 13px var(--f-cond);letter-spacing:.06em;text-transform:uppercase;color:var(--green)}
.empty{color:var(--muted);font-size:13px;padding:2px 0 4px}
.drone{display:grid;grid-template-columns:auto 1fr auto;align-items:center;gap:4px 10px;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:8px 12px;margin-bottom:6px;cursor:pointer}
.drone .nm{font:600 15px var(--f-cond);letter-spacing:.06em;text-transform:uppercase}
.drone .bat{font:600 13px var(--f-cond);color:var(--text2);font-variant-numeric:tabular-nums}
.drone .bar{grid-column:1/-1;height:5px;border-radius:999px;background:#e2d9c7;overflow:hidden}.drone .bar u{display:block;height:100%;background:var(--green);border-radius:999px}
.drone .bar u.low{background:var(--red)}.drone.lost .bar u{background:var(--muted)}
pre{font:11px/1.5 var(--f-mono);color:#3f5446;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:8px 10px;margin:0;white-space:pre-wrap;word-break:break-all;min-height:30px}
</style></head><body class="__BODY_CLASS__">
<nav id="rail">
<svg class="brand" viewBox="0 0 38 38" aria-label="Sta\u021bie de baz\u0103"><circle cx="19" cy="19" r="18" fill="#1c2d20" stroke="#b4b2a4" stroke-width="1"/>
<path d="M6 27 14.5 13l5 8 3.5-5L32 27Z" fill="none" stroke="#f2e8d5" stroke-width="1.8" stroke-linejoin="round"/><circle cx="25.5" cy="10" r="2.4" fill="#e8692b" stroke="none"/></svg>
<button data-lay="split" title="Hart\u0103 \u0219i video" onclick="setLay('split')"><svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 13h18"/></svg></button>
<button data-lay="map" title="Doar harta" onclick="setLay('map')"><svg viewBox="0 0 24 24"><path d="M9 4 3 6.5v13.5l6-2.5 6 2.5 6-2.5V4l-6 2.5Z"/><path d="M9 4v13.5M15 6.5V20"/></svg></button>
<button data-lay="video" title="Doar video" onclick="setLay('video')"><svg viewBox="0 0 24 24"><rect x="3" y="6" width="13" height="12" rx="2"/><path d="m16 10.5 5-3v9l-5-3"/></svg></button>
<div class="grow"></div><div class="link" id="link"><i></i><span>LIVE</span></div></nav>
<div id="left"><div id="mapwrap"><div id="map"></div>
<div class="float" id="brandcard"><b>Sta\u021bie de baz\u0103</b><span>Detec\u021bie \u00b7 Alert\u0103 \u00b7 Interven\u021bie</span></div>
<div id="mapbar"><span class="seg" id="baseseg"><button data-base="teren" onclick="setBase('teren')" disabled>Teren</button><button data-base="sat" onclick="setBase('sat')">Satelit</button><button data-base="osm" onclick="setBase('osm')">Hart\u0103</button></span>
<span class="seg"><button id="b2d" onclick="set3d(false)">2D</button><button id="b3d" onclick="set3d(true)" disabled>3D</button></span>
<button class="btn" onclick="fitRoute()">\u00cencadreaz\u0103 traseul</button></div>
<div id="mapnote" hidden></div></div>
<div id="strip"></div>
<div id="video">__VIDEO__</div></div>
<aside id="side"><div id="stats"><div class="stat" id="st-al"><span>Alerte active</span><b>0</b></div>
<div class="stat" id="st-dr"><span>Drone active</span><b>0/0</b></div><div class="stat" id="st-up"><span>Actualizat</span><b>--:--</b></div></div>
<h2>Alerte</h2><div id="alerts"></div><h2>Drone</h2><div id="drones"></div>
<h2>Ultimele pachete radio (20 de octe\u021bi)</h2><pre id="raw"></pre></aside>
<script>
const CFG=__MAP_CONFIG__;
const NAMES={FALLEN:"Om c\u0103zut",X_SIGN:"Semnal de ajutor"};
const $=id=>document.getElementById(id);
let map=null,fx=null,has3d=false,is3d=false,demState='pending',base='osm',routeBounds=null,routeCoords=[],userMoved=false;
let markers={},selected=null,lastAlert=0,lastState=null;

// ---------- aspect ----------
function setLay(l){['split','map','video'].forEach(x=>document.body.classList.toggle('lay-'+x,x===l));
 document.querySelectorAll('#rail [data-lay]').forEach(b=>b.classList.toggle('on',b.dataset.lay===l));
 if(map)setTimeout(()=>map.resize(),60);}

// ---------- harta ----------
function note(msg){$('mapnote').textContent=msg;$('mapnote').hidden=!msg;}
function mapFail(msg){map=null;$('mapbar').hidden=true;$('strip').hidden=true;
 $('map').innerHTML='<div id="mapmsg"></div>';$('mapmsg').textContent=msg;}
function initMap(){
 if(!window.maplibregl){mapFail('Harta indisponibil\u0103 (biblioteca de hart\u0103 nu s-a \u00eenc\u0103rcat). Alertele r\u0103m\u00e2n \u00een panoul din dreapta.');return;}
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
   canvasContextAttributes:{antialias:true}});   // margini netede la copaci si cladiri
 }catch(e){mapFail('Harta indisponibil\u0103 pe acest browser (WebGL). Alertele r\u0103m\u00e2n \u00een panoul din dreapta.');return;}
 map.addControl(new maplibregl.NavigationControl({visualizePitch:true}),'top-right');
 map.addControl(new maplibregl.ScaleControl({maxWidth:140,unit:'metric'}),'bottom-left');
 map.addControl(new maplibregl.AttributionControl({compact:false}),'bottom-right');
 map.on('dragstart',()=>{userMoved=true;camAnim++;});map.on('wheel',()=>{userMoved=true;camAnim++;});
 map.on('error',e=>{if(e&&e.sourceId&&String(e.sourceId).startsWith('dem'))probeDem();});
 // MapLibre ascunde numele si markerele aflate in spatele reliefului dupa o "harta de adancime" pe care o reface doar
 // cand se misca camera. Daca relieful se incarca dupa ce camera s-a oprit, ele raman ascunse: o cerem din nou la fiecare
 // tigla de relief sosita. (Camp intern al MapLibre 5.24; daca dispare intr-o versiune noua, linia nu mai face nimic.)
 map.on('data',e=>{if(e.sourceId==='dem'&&e.tile){const f=map.painter&&map.painter.terrainFacilitator;if(f&&'depthDirty' in f)f.depthDirty=true;}});
 map.on('load',()=>{setBase('osm');loadRoute();probeDem();if(lastState)drawMarkers(lastState);});
 $('b2d').className='on';
}
// Fundal: "teren" (sol desenat de shader din relief, cu copaci si cladiri 3D), "sat" (acelasi relief, culori din satelit),
// "osm" (harta clasica; tot ea ramane cand relieful nu se incarca).
function setBase(m){if(!map)return;const g=!!(fx&&fx.ground);
 if(m==='teren'&&!g)m=map.getLayer('sat')?'sat':'osm';if(m==='sat'&&!g&&!map.getLayer('sat'))m='osm';base=m;
 const vis=(id,on)=>{if(map.getLayer(id))map.setLayoutProperty(id,'visibility',on?'visible':'none');};
 vis('osm',m==='osm');vis('sat',m==='sat'&&!g);vis('hills',m==='osm'||!g);
 if(fx)fx.setMode(m);
 document.querySelectorAll('#baseseg button').forEach(b=>b.classList.toggle('on',b.dataset.base===m));}
// Relieful se activeaza doar dupa ce o tigla DEM de proba chiar se incarca; altfel ramanem pe 2D.
let probing=false;
function probeDem(){if(probing||demState==='failed'||!map)return;probing=true;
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
 if(CFG.fx.enabled&&window.MapFX){try{fx=MapFX.attach(map,CFG,{route:()=>routeCoords});}catch(e){console.warn('aspectul teren nu porne\u0219te:',e);fx=null;}}
 document.querySelector('[data-base=teren]').disabled=!(fx&&fx.ground);
 setBase(CFG.defaultBase);set3d(true);if(!userMoved)fitRoute(0);}
function demFail(){if(demState==='failed')return;demState='failed';camAnim++;clampGround(true);
 if(fx){try{fx.setMode('osm');}catch(e){}fx=null;}
 if(map){try{map.setTerrain(null);if(map.getLayer('hills'))map.removeLayer('hills');
  ['dem','dem-hs'].forEach(s=>{if(map.getSource(s))map.removeSource(s);});}catch(e){}
  map.easeTo({pitch:0,bearing:0,duration:300});}
 has3d=false;is3d=false;$('b3d').disabled=true;$('b3d').className='';$('b2d').className='on';
 $('b3d').title='Relief indisponibil';document.querySelector('[data-base=teren]').disabled=true;
 if(map)setBase(base==='sat'?'sat':'osm');
 note('Relief indisponibil \u2014 hart\u0103 2D. Dronele \u0219i alertele r\u0103m\u00e2n active.');}
// ---------- camera ----------
// Cu relief, camera priveste un punct de pe teren (centrul) de la o distanta data de zoom. Mutarile facute de pagina
// spun explicit si altitudinea acelui punct: lasata sa o ghiceasca, harta o ia drept 0 pana se incarca relieful si
// camera ajunge prea jos. Cat dureaza mutarea tinem altitudinea noi; la final o preia din nou harta.
let camAnim=0;
const clampGround=on=>{if(map&&map.setCenterClampedToGround)map.setCenterClampedToGround(on);};
function camTo(t,ms){if(!map)return;const id=++camAnim,dur=document.hidden?0:(ms===undefined?600:ms);
 if(!is3d||!map.getTerrain()){const o=Object.assign({duration:dur},t);delete o.elevation;map.easeTo(o);return;}
 const c=map.getCenter(),s={x:c.lng,y:c.lat,z:map.getZoom(),p:map.getPitch(),b:map.getBearing(),e:map.getCenterElevation?map.getCenterElevation():0};
 const g=t.center||[s.x,s.y],e=t.elevation===undefined?(map.queryTerrainElevation(g)||s.e):t.elevation,z=t.zoom===undefined?s.z:t.zoom,p=t.pitch===undefined?s.p:t.pitch;
 let db=(t.bearing===undefined?s.b:t.bearing)-s.b;db=((db%360)+540)%360-180;      // rotire pe drumul scurt
 map.stop();clampGround(false);
 const t0=performance.now();
 const frame=()=>{if(id!==camAnim||!map)return;
  const x=dur>0?Math.min(1,(performance.now()-t0)/dur):1,k=x*x*(3-2*x),m=(a,b)=>a+(b-a)*k;
  map.jumpTo({center:[m(s.x,g[0]),m(s.y,g[1])],zoom:m(s.z,z),pitch:m(s.p,p),bearing:s.b+db*k,elevation:m(s.e,e)});
  if(x<1)requestAnimationFrame(frame);else map.once('idle',()=>{if(id===camAnim&&is3d)clampGround(true);});};
 frame();}
// Asteapta (cel mult 4 s) pana stim altitudinea terenului intr-un punct, apoi ruleaza fn.
function whenElev(g,fn){let n=0;const t=()=>{if(!map||!is3d)return;
 if(map.queryTerrainElevation(g)||(n>2&&map.isSourceLoaded('dem'))||n>40)fn();else{n++;setTimeout(t,100);}};t();}
function set3d(on){if(!map||(on&&!has3d))return;
 camAnim++;clampGround(true);
 const c=map.getCenter();is3d=on;map.setTerrain(on?{source:'dem',exaggeration:CFG.dem.exaggeration}:null);
 $('b3d').className=on?'on':'';$('b2d').className=on?'':'on';
 if(!userMoved&&routeCoords.length){fitRoute(600);return;}
 if(!on){map.easeTo({center:c,pitch:0,bearing:0,duration:600});return;}
 whenElev([c.lng,c.lat],()=>camTo({center:[c.lng,c.lat],pitch:CFG.pitch,bearing:CFG.bearing},600));}
let elevTries=0,refit=false;
function fitRoute(ms){fitCoords(routeCoords,ms,true);}
// Incadreaza un sir de puncte [lon, lat] in zona libera a hartii (fara titlu si fara butoane).
function fitCoords(C,ms,isRoute){if(!map||!C||!C.length)return;const dur=ms===undefined?800:ms;
 const el=map.getContainer(),W0=el.clientWidth,H0=el.clientHeight;
 const pad={t:Math.min(105,H0*.25),b:Math.min(110,H0*.2),l:70,r:Math.min(130,W0*.15)};
 if(!is3d){const b=new maplibregl.LngLatBounds();C.forEach(c=>b.extend(c));
  map.fitBounds(b,{padding:{top:pad.t,bottom:pad.b*.6,left:pad.l,right:pad.r+60},pitch:0,bearing:0,maxZoom:16.5,duration:dur});return;}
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
 const W=W0-pad.l-pad.r,H=H0-pad.t-pad.b,ox=(pad.l-pad.r)/2,oy=(pad.t-pad.b)/2;
 const camPx=H0/2/Math.tan(map.getVerticalFieldOfView()*k/2);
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
function label(lonlat,cls,text){const el=document.createElement('div');
 el.innerHTML='<div class="mk pt '+cls+'"><i></i><span></span></div>';el.querySelector('span').textContent=text;
 new maplibregl.Marker({element:el,anchor:'center',opacityWhenCovered:'0.7'}).setLngLat(lonlat).addTo(map);}
function lineKm(c){let m=0;for(let i=1;i<c.length;i++){const a=c[i-1],b=c[i],k=Math.PI/180,
  x=(b[0]-a[0])*k*Math.cos((a[1]+b[1])/2*k),y=(b[1]-a[1])*k;m+=Math.hypot(x,y)*6371000;}
 return (m/1000).toFixed(1).replace('.',',')+' km';}
function step(icon,top,val,go){const el=document.createElement(go?'button':'div');el.className='step';
 el.innerHTML='<i class="lg '+icon+'"></i><span><div class="t"></div><div class="v"></div></span>';
 el.querySelector('.t').textContent=top;el.querySelector('.v').textContent=val;
 if(go)el.onclick=()=>{userMoved=true;go();};$('strip').appendChild(el);}
function legend(){step('dot','Marker','Dron\u0103');step('dot alert','Marker','Alert\u0103');}
async function loadRoute(){let g;
 try{const r=await fetch(CFG.route);if(!r.ok)throw 0;g=await r.json();}
 catch(e){step('','Traseu','indisponibil');legend();return;}
 const role=f=>(f.properties||{}).role,lines=g.features.filter(f=>f.geometry.type==='LineString');
 const main=lines.find(f=>role(f)==='route')||lines[0];
 map.addSource('route',{type:'geojson',data:g});
 const isRoute=['==',['get','role'],'route'],isSector=['==',['get','role'],'no_volunteers'];
 const round={'line-cap':'round','line-join':'round'};
 map.addLayer({id:'route-casing',type:'line',source:'route',filter:isRoute,layout:round,paint:{'line-color':'#1f2421','line-width':7.5,'line-opacity':.85}},'a-top');
 map.addLayer({id:'route-line',type:'line',source:'route',filter:isRoute,layout:round,paint:{'line-color':'#e8692b','line-width':4.5}},'a-top');
 map.addLayer({id:'sector-casing',type:'line',source:'route',filter:isSector,layout:round,paint:{'line-color':'#fffaf0','line-width':7.5}},'a-top');
 map.addLayer({id:'sector-line',type:'line',source:'route',filter:isSector,paint:{'line-color':'#1f2421','line-width':4.5,'line-dasharray':[1.4,1.1]}},'a-top');
 if(main){const b=new maplibregl.LngLatBounds();main.geometry.coordinates.forEach(c=>b.extend(c));routeBounds=b;routeCoords=main.geometry.coordinates;
  const p=main.properties||{};step('',p.demo?'Traseu demo':'Traseu',(p.demo?'':(p.name||'')+' \u00b7 ')+lineKm(main.geometry.coordinates),()=>fitRoute());}
 g.features.forEach(f=>{const p=f.properties||{},c=f.geometry.coordinates;
  if(f.geometry.type==='Point'){const acc=p.role==='access';label(c,acc?'access':'',p.name||'');
   step('dot '+(acc?'access':'start'),acc?'Acces':'Punct',p.name||'',()=>camTo({center:c,zoom:Math.max(map.getZoom(),15.3)},800));}
  else if(p.role==='no_volunteers'){label(c[Math.floor(c.length/2)],'sector',p.name||'Sector f\u0103r\u0103 voluntari');
   step('sector',p.name||'Sector f\u0103r\u0103 voluntari',lineKm(c),()=>fitCoords(c,800));}});
 legend();if(fx&&fx.trees)fx.trees.refresh();if(main&&!userMoved)fitRoute(0);}

// ---------- drone si alerte ----------
function hasPos(o){return (o.lat||o.lon)&&Math.abs(o.lat)<=90&&Math.abs(o.lon)<=180;}
function upsert(key,o,cls,title,sub){
 if(!hasPos(o)){if(markers[key]){markers[key].remove();delete markers[key];}return;}
 let m=markers[key];
 if(!m){const el=document.createElement('div');el.innerHTML='<div><i></i><span></span></div>';
  el.addEventListener('click',ev=>{ev.stopPropagation();pick(key,false);});
  // dronele si alertele raman complet vizibile si cand relieful le-ar acoperi
  m=markers[key]=new maplibregl.Marker({element:el,anchor:'center',opacityWhenCovered:'1'}).setLngLat([o.lon,o.lat]).addTo(map);}
 else m.setLngLat([o.lon,o.lat]);          // doar muta markerul; camera nu se atinge
 const el=m.getElement(),box=el.firstChild,sp=box.querySelector('span');
 box.className='mk '+cls+(selected===key?' sel':'');el.style.zIndex=selected===key?3:(cls.includes('alert')?2:1);
 sp.textContent=title;if(sub){const s=document.createElement('small');s.textContent=sub;sp.appendChild(s);}}
function lost(s,d){return s.now-d.seen>=6;}
function drawMarkers(s){if(!map)return;const keep={};
 Object.values(s.drones).forEach(d=>{keep['d'+d.id]=1;
  upsert('d'+d.id,d,(d.sim?'sim ':'')+(lost(s,d)?'lost':''),'Dron\u0103 '+d.id,[d.sim?'Simulat':'',lost(s,d)?'F\u0103r\u0103 semnal':''].filter(Boolean).join(' \u00b7 '));});
 s.alerts.forEach(a=>{keep['a'+a.id]=1;
  upsert('a'+a.id,a,'alert'+(a.ack?' ack':''),(NAMES[a.kind]||a.kind)+' #'+a.id,(a.sim?'Simulat \u00b7 ':'')+(a.gps?'pozi\u021bie GPS dron\u0103':'pozi\u021bie manual\u0103'));});
 Object.keys(markers).forEach(k=>{if(!keep[k]){markers[k].remove();delete markers[k];}});}
function posText(a){if(!hasPos(a))return 'F\u0103r\u0103 pozi\u021bie \u2014 alerta nu apare pe hart\u0103';
 return '<span class="xy">'+a.lat.toFixed(6)+', '+a.lon.toFixed(6)+'</span><br>'+(a.gps?'Pozi\u021bie din GPS-ul dronei la semnalare':'Pozi\u021bie introdus\u0103 manual pe dron\u0103')
  +' \u2014 nu pozi\u021bia confirmat\u0103 a alerg\u0103torului';}
function render(s){
 const open=s.alerts.filter(a=>!a.ack).length,dr=Object.values(s.drones),live=dr.filter(d=>!lost(s,d)).length;
 $('st-al').className='stat'+(open?' hot':'');$('st-al').lastChild.textContent=open;
 $('st-dr').lastChild.textContent=live+'/'+dr.length;$('st-up').lastChild.textContent=new Date(s.now*1000).toLocaleTimeString();
 $('alerts').innerHTML=s.alerts.map(a=>`<div class="card ${a.ack?'ack':''} ${selected==='a'+a.id?'sel':''}" data-key="a${a.id}" onclick="pick('a${a.id}',true)">
 <div class="ic">${a.ack?'\u2713':'!'}</div><div class="bd"><b>${NAMES[a.kind]||a.kind}</b><span class="num">#${a.id}</span>${a.sim?'<span class="tag sim">Simulat</span>':''}
 <div class="meta">Drona ${a.drone} &middot; persoana #${a.track} &middot; ${new Date(a.time*1000).toLocaleTimeString()}</div>
 <div class="meta">${a.dist.toFixed(1)} m de dron\u0103, direc\u021bie ${a.bearing.toFixed(0)}&deg;</div>
 <span class="pos">${posText(a)}</span>
 ${a.ack?'<div class="done">Echipa medical\u0103 trimis\u0103</div>':`<button onclick="event.stopPropagation();ack(${a.id})">Confirm\u0103 \u0219i trimite echipa</button>`}</div></div>`).join('')||'<div class="empty">Nicio alert\u0103.</div>';
 $('drones').innerHTML=dr.map(d=>`<div class="drone ${lost(s,d)?'lost':''} ${selected==='d'+d.id?'sel':''}" data-key="d${d.id}" onclick="pick('d${d.id}',true)">
 <span class="nm">Drona ${d.id}</span><span>${d.sim?'<span class="tag sim">Simulat</span>':''}${lost(s,d)?'<span class="tag lost">F\u0103r\u0103 semnal</span>':''}${hasPos(d)?'':'<span class="tag">F\u0103r\u0103 pozi\u021bie</span>'}</span>
 <span class="bat">baterie ${d.battery==255?'?':d.battery+'%'}</span>
 <span class="bar"><u class="${d.battery<25?'low':''}" style="width:${d.battery==255?0:d.battery}%"></u></span></div>`).join('')||'<div class="empty">Nicio dron\u0103 v\u0103zut\u0103 \u00eenc\u0103.</div>';
 $('raw').textContent=s.raw.join('\\n');}
// Selectie: click pe marker evidentiaza cardul; click pe card evidentiaza markerul si (doar atunci) duce harta la el.
function pick(key,fromCard){selected=selected===key?null:key;
 if(lastState){render(lastState);try{drawMarkers(lastState);}catch(e){}}
 if(!selected)return;
 if(fromCard){if(map&&markers[key]){const p=markers[key].getLngLat();camTo({center:[p.lng,p.lat]},600);}}
 else{const c=document.querySelector('[data-key="'+key+'"]');if(c)c.scrollIntoView({block:'nearest',behavior:'smooth'});}}
function beep(){try{const a=new AudioContext(),o=a.createOscillator();o.connect(a.destination);o.frequency.value=880;o.start();o.stop(a.currentTime+.4);}catch(e){}}
function linkState(ok){$('link').className='link'+(ok?'':' off');$('link').lastChild.textContent=ok?'LIVE':'F\u0102R\u0102 LEG\u0102TUR\u0102';}
async function ack(id){await fetch('/api/ack?id='+id,{method:'POST'});tick();}
async function tick(){let s;try{s=await (await fetch('/api/state')).json();}catch(e){linkState(false);return;}
 linkState(true);lastState=s;render(s);       // panoul nu depinde de harta
 try{if(map&&map.loaded())drawMarkers(s);}catch(e){console.warn('harta:',e);}
 if(s.alerts.length>lastAlert){if(lastAlert||s.alerts.length)beep();lastAlert=s.alerts.length;}}
setLay(document.body.classList.contains('novideo')?'map':'split');
try{initMap();}catch(e){mapFail('Harta indisponibil\u0103. Alertele r\u0103m\u00e2n \u00een panoul din dreapta.');}
setInterval(tick,1000);tick();
</script></body></html>"""


def map_config():
    return {
        "center": ROUTE_CENTER, "route": "/route.geojson",
        "pitch": C.MAP_PITCH_DEG, "bearing": C.MAP_BEARING_DEG,
        "defaultBase": C.MAP_DEFAULT_BASE,
        "base": {"tiles": C.MAP_BASE_TILES, "attribution": C.MAP_BASE_ATTRIBUTION},
        "sat": {"tiles": C.MAP_SAT_TILES, "maxzoom": C.MAP_SAT_MAXZOOM, "attribution": C.MAP_SAT_ATTRIBUTION},
        "dem": {"tiles": DEM_TILES or C.MAP_DEM_TILES, "encoding": C.MAP_DEM_ENCODING, "maxzoom": C.MAP_DEM_MAXZOOM,
                "exaggeration": C.MAP_DEM_EXAGGERATION, "attribution": C.MAP_DEM_ATTRIBUTION,
                "resolution": C.MAP_DEM_RESOLUTION_M},
        "vector": {"url": C.MAP_VECTOR_URL, "glyphs": C.MAP_GLYPHS_URL},
        "fx": {"enabled": C.MAP_FX, "tilePx": C.MAP_FX_TILE_PX, "sunAz": C.MAP_SUN_AZIMUTH_DEG,
               "sunAlt": C.MAP_SUN_ALTITUDE_DEG, "shade": C.MAP_FX_SHADE, "trees": C.MAP_TREES, "post": C.MAP_POST_FX}}


def head_extra():
    """Biblioteci si fonturi incarcate de pagina; adresele sunt in config.py."""
    tags = [f'<link rel="stylesheet" href="{C.MAPLIBRE_CSS}">', f'<script src="{C.MAPLIBRE_JS}"></script>']
    if C.MAP_FX:
        tags.append('<script src="/map_fx.js"></script>')
    if C.UI_FONT_CSS:
        tags.append(f'<link rel="stylesheet" href="{C.UI_FONT_CSS}">')
    return "\n".join(tags)


def load_route(path):
    """Citeste traseul (GeoJSON, coordonate [lon, lat]) si centrul lui; fara fisier, harta porneste fara traseu."""
    global ROUTE_BYTES, ROUTE_CENTER
    try:
        with open(path, "rb") as f:
            ROUTE_BYTES = f.read()
        pts = [c for ft in json.loads(ROUTE_BYTES)["features"] if ft["geometry"]["type"] == "LineString"
               for c in ft["geometry"]["coordinates"]]
        ROUTE_CENTER = [sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)]
    except (OSError, ValueError, KeyError, ZeroDivisionError) as e:
        ROUTE_BYTES = None
        print("traseu indisponibil:", e)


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
            page = (PAGE.replace("__VIDEO__", video).replace("__HEAD_EXTRA__", head_extra())
                    .replace("__BODY_CLASS__", "" if VIDEO_URL else "novideo")
                    .replace("__MAP_CONFIG__", json.dumps(map_config())))
            self._send(200, page.encode(), "text/html; charset=utf-8")
        elif path == "/route.geojson" and ROUTE_BYTES is not None:
            self._send(200, ROUTE_BYTES, "application/geo+json")
        elif path == "/map_fx.js":           # aspectul "teren" al hartii; fara fisier, pagina ramane pe harta simpla
            try:
                with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "map_fx.js"), "rb") as f:
                    self._send(200, f.read(), "text/javascript; charset=utf-8")
            except OSError:
                self._send(404, b"not found", "text/plain")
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
    global VIDEO_URL, DEM_TILES
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", default="", help="adresa fluxului de pe drona, ex. http://192.168.1.50:8080/stream")
    ap.add_argument("--udp-port", type=int, default=C.BASE_UDP_PORT)
    ap.add_argument("--http-port", type=int, default=C.BASE_HTTP_PORT)
    ap.add_argument("--serial", default="", help="port serial al receptorului radio, ex. COM5")
    ap.add_argument("--baud", type=int, default=9600)
    ap.add_argument("--route", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), C.ROUTE_FILE),
                    help="traseul cursei, GeoJSON cu coordonate [lon, lat]")
    ap.add_argument("--dem-url", default="", help="alta sursa de relief (tigle raster-dem); implicit cea din config.py")
    args = ap.parse_args()
    VIDEO_URL = args.video
    DEM_TILES = args.dem_url
    load_route(args.route)
    threading.Thread(target=udp_listener, args=(args.udp_port,), daemon=True).start()
    if args.serial:
        threading.Thread(target=serial_listener, args=(args.serial, args.baud), daemon=True).start()
    print(f"Statia de baza: http://localhost:{args.http_port}   (UDP {args.udp_port})")
    ThreadingHTTPServer(("0.0.0.0", args.http_port), Handler).serve_forever()


if __name__ == "__main__":
    main()
