"""Drone SIMULATE pentru harta de la baza: trimit doar mesaje de stare, marcate vizibil ca simulate.
   python fake_fleet.py --lat 46.7712 --lon 23.6236 --n 3"""
import argparse
import math
import time

import config as C
from link import FLAG_SIM, MSG_STATUS, Packet, UdpLink

ap = argparse.ArgumentParser()
ap.add_argument("--lat", type=float, required=True)
ap.add_argument("--lon", type=float, required=True)
ap.add_argument("--n", type=int, default=3)
ap.add_argument("--base-host", default=C.BASE_HOST)
args = ap.parse_args()

link = UdpLink(args.base_host, C.BASE_UDP_PORT)
t0, seq = time.time(), 0
while True:
    t = time.time() - t0
    for i in range(args.n):
        # fiecare drona patruleaza un sector de ~150 m, inainte si inapoi
        phase = math.sin(t / 20 + i)
        lat = args.lat + (i + 1) * 0.0015
        lon = args.lon + phase * 0.001
        battery = max(5, 100 - int((t / 6 + i * 23) % 95))     # rotatie: fiecare se descarca pe rand
        seq += 1
        link.send(Packet(MSG_STATUS, 10 + i, seq, FLAG_SIM, lat=lat, lon=lon, battery_pct=battery))
    time.sleep(C.STATUS_PERIOD_S)
