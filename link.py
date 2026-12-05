"""Pachete mici (20 de octeti), la fel pe UDP si pe LoRa. Doar biblioteca standard
(pyserial e necesar numai pentru SerialLink)."""
import socket
import struct
from dataclasses import dataclass

MSG_STATUS, MSG_FALLEN, MSG_X_SIGN, MSG_ARM_UP = 0, 1, 2, 3
KIND_NAMES = {MSG_STATUS: "STATUS", MSG_FALLEN: "FALLEN", MSG_X_SIGN: "X_SIGN", MSG_ARM_UP: "ARM_UP"}
FLAG_GPS = 1          # coordonatele vin de la GPS (altfel sunt puse manual)
FLAG_SIM = 2          # drona simulata
FLAG_CAMERA_TEST = 4  # camera de test, fara telemetrie de zbor

_FMT = "<BBBBHiiHhBB"  # 20 octeti
PACKET_SIZE = struct.calcsize(_FMT)


@dataclass
class Packet:
    kind: int
    drone_id: int
    seq: int = 0
    flags: int = 0
    track_id: int = 0
    lat: float = 0.0
    lon: float = 0.0
    dist_m: float = 0.0        # distanta drona-tinta
    bearing_deg: float = 0.0   # directia tintei fata de drona
    battery_pct: int = 255     # 255 = necunoscut
    conf_pct: int = 0

    def pack(self):
        return struct.pack(
            _FMT, self.kind, self.drone_id, self.seq & 0xFF, self.flags, self.track_id & 0xFFFF,
            int(round(self.lat * 1e7)), int(round(self.lon * 1e7)),
            max(0, min(65535, int(round(self.dist_m * 10)))),
            max(-32768, min(32767, int(round(self.bearing_deg * 10)))),
            self.battery_pct & 0xFF, self.conf_pct & 0xFF)

    @staticmethod
    def unpack(data):
        if len(data) != PACKET_SIZE:
            raise ValueError(f"pachet de {len(data)} octeti, asteptam {PACKET_SIZE}")
        k, d, s, f, tid, lat, lon, dist, brg, bat, conf = struct.unpack(_FMT, data)
        return Packet(k, d, s, f, tid, lat / 1e7, lon / 1e7, dist / 10, brg / 10, bat, conf)


class UdpLink:
    """Pentru dezvoltare si demo pe Wi-Fi."""

    def __init__(self, host, port):
        self.addr = (host, port)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def send(self, packet):
        self.sock.sendto(packet.pack(), self.addr)

    def close(self):
        self.sock.close()


class SerialLink:
    """Pentru un modul radio transparent pe UART (LoRa de tip E32/E220 sau ESP cu firmware propriu).
    NETESTAT pe hardware: verificati viteza si modul de lucru al modulului vostru."""

    def __init__(self, port, baud=9600):
        import serial  # pyserial
        self.ser = serial.Serial(port, baud, timeout=0)

    def send(self, packet):
        self.ser.write(packet.pack())
