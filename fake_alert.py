"""Alerta de TEST pentru harta de la baza: un singur pachet, marcat vizibil ca simulat.
Nu trece prin detectie si nu comanda nicio drona.
   python fake_alert.py --lat 46.5668 --lon 23.6850          # cu pozitie (manuala)
   python fake_alert.py                                      # fara pozitie: apare doar in lista"""
import argparse

import config as C
from link import FLAG_SIM, MSG_FALLEN, MSG_X_SIGN, Packet, UdpLink

ap = argparse.ArgumentParser()
ap.add_argument("--lat", type=float, default=0.0)
ap.add_argument("--lon", type=float, default=0.0)
ap.add_argument("--kind", choices=["fallen", "x"], default="fallen")
ap.add_argument("--drone", type=int, default=10)
ap.add_argument("--base-host", default=C.BASE_HOST)
args = ap.parse_args()

kind = MSG_FALLEN if args.kind == "fallen" else MSG_X_SIGN
UdpLink(args.base_host, C.BASE_UDP_PORT).send(
    Packet(kind, args.drone, 1, FLAG_SIM, track_id=1, lat=args.lat, lon=args.lon,
           dist_m=4.0, bearing_deg=10.0, conf_pct=50))
print("alerta de test (simulata) trimisa")
