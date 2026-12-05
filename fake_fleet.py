"""Send simulated fleet telemetry along the route currently served by the station."""
import argparse
from bisect import bisect_right
import json
import math
import time
from urllib.request import urlopen

import config as C
from link import FLAG_SIM, MSG_STATUS, Packet, UdpLink


def read_course(url):
    with urlopen(url, timeout=2) as response:
        lines = [f for f in json.load(response)["features"] if f["geometry"]["type"] == "LineString"]
    if not lines:
        raise ValueError("No line in station route")
    course = next((f for f in lines if (f.get("properties") or {}).get("role") == "route"), lines[0])
    points = course["geometry"]["coordinates"]
    lengths = [0.0]
    for (x, y), (xx, yy) in zip(points, points[1:]):
        lengths.append(lengths[-1] + 111320 * math.hypot((xx-x)*math.cos(math.radians((y+yy)/2)), yy-y))
    if lengths[-1] <= 0:
        raise ValueError("Empty course")
    return points, lengths


def position(points, lengths, distance):
    total = lengths[-1]
    along = total - abs(distance % (2 * total) - total)
    if along >= total:
        return points[-1]
    i = bisect_right(lengths, along) - 1
    fraction = (along - lengths[i]) / (lengths[i+1] - lengths[i])
    return tuple(a + fraction * (b-a) for a, b in zip(points[i], points[i+1]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lat", type=float)
    parser.add_argument("--lon", type=float)
    parser.add_argument("--n", type=int, default=3)
    parser.add_argument("--base-host", default=C.BASE_HOST)
    parser.add_argument("--http-port", type=int, default=C.BASE_HTTP_PORT)
    args = parser.parse_args()
    if (args.lat is None) != (args.lon is None) or args.n < 1:
        parser.error("Supply both starting coordinates or neither, and at least one drone")
    url = f"http://{args.base_host}:{args.http_port}/route.geojson"
    link = UdpLink(args.base_host, C.BASE_UDP_PORT)
    course, next_check, start, offset, seq = None, 0, 0, 0, 0
    try:
        while True:
            now = time.monotonic()
            if now >= next_check:
                next_check = now + 5
                try:
                    current = read_course(url)
                except (OSError, ValueError, KeyError):
                    course = None
                else:
                    if current != course:
                        course, start = current, now
                        points, lengths = course
                        if args.lat is not None:
                            i = min(range(len(points)), key=lambda j: math.hypot(
                                (points[j][0]-args.lon)*math.cos(math.radians(args.lat)), points[j][1]-args.lat))
                            offset = lengths[i]
            if course:
                elapsed = now - start
                for i in range(args.n):
                    lon, lat = position(points, lengths, offset + elapsed * 6 + lengths[-1] * (i + 0.5) / args.n)
                    battery = max(5, 100 - int((elapsed / 6 + i * 23) % 95))
                    seq += 1
                    link.send(Packet(MSG_STATUS, 10+i, seq, FLAG_SIM, lat=lat, lon=lon, battery_pct=battery))
            time.sleep(C.STATUS_PERIOD_S)
    finally:
        link.close()


if __name__ == "__main__":
    main()
