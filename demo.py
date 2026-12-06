"""Demo-ul de pe laptop, cu o singura comanda: statia de baza + camera laptopului (brat ridicat).

  python demo.py                  # statia + camera 0
  python demo.py --fleet          # in plus, doua drone simulate langa traseu
  python demo.py --source 1       # alta camera (sau un fisier video)
  python demo.py --no-camera      # porneste cu camera oprita
  python demo.py --drone drona.local   # imaginea vine de la drona (drone_node.py pe Raspberry), nu de la laptop

Cat merge: scrieti c si Enter ca sa opriti sau sa porniti doar camera (statia si alertele raman).

Tableta are nevoie doar de adresa statiei (portul 8000): imaginea camerei trece prin statie, deci o vede oricine e
in aceeasi retea. Ctrl+C opreste tot. Doar biblioteca standard. Statia merge cu Python-ul cu care ati pornit demo.py;
detectia, cu cel din .venv, daca exista (camera_test.py cere Python 3.10 sau mai nou)."""
import argparse
import json
import os
import queue
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request

import config as C

ROOT = os.path.dirname(os.path.abspath(__file__))


def lan_ip():
    """Adresa laptopului in reteaua locala (cea pe care o vede tableta)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))      # nu trimite nimic: afla doar pe ce interfata ar iesi
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def detection_python():
    for p in (os.path.join(ROOT, ".venv", "bin", "python"), os.path.join(ROOT, ".venv", "Scripts", "python.exe")):
        if os.path.exists(p):
            return p
    return sys.executable


# macOS arata fereastra de acces la camera doar cat traieste programul care a cerut-o, iar OpenCV renunta dupa o zecime
# de secunda. Programul de mai jos cere o data si, daca macOS chiar a intrebat, asteapta raspunsul. Cod de iesire:
# 0 = camera se deschide, 2 = accesul e refuzat, 3 = intrebarea a ramas fara raspuns, 1 = alta problema (camera lipsa...).
CAMERA_ACCESS = """
import os, sys, tempfile, time
import cv2

def attempt():
    with tempfile.TemporaryFile() as said:        # ce scrie OpenCV: asa aflam de intrebare si de refuz
        keep = os.dup(2)
        os.dup2(said.fileno(), 2)
        try:
            cap = cv2.VideoCapture(int(sys.argv[1]))
            ok = cap.isOpened()
            cap.release()
        finally:
            os.dup2(keep, 2)
            os.close(keep)
        said.seek(0)
        return ok, said.read()

ok, said = attempt()                                  # prima incercare cere accesul
asked = b"not authorized" in said
os.environ["OPENCV_AVFOUNDATION_SKIP_AUTH"] = "1"     # urmatoarele doar verifica raspunsul
end = time.time() + (float(sys.argv[2]) if asked else 0)
while not ok and b"denied" not in said and time.time() < end:
    time.sleep(1)
    ok, said = attempt()
sys.exit(0 if ok else 2 if b"denied" in said else 3 if asked else 1)
"""


def listening(port):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(0.4)
    try:
        return s.connect_ex(("127.0.0.1", port)) == 0
    finally:
        s.close()


def route_center(port):
    """Centrul traseului pe care il arata statia acum (cel din fisier sau cel desenat in pagina): lat, lon."""
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/route.geojson", timeout=2) as r:
        pts = [c for ft in json.load(r)["features"] if ft["geometry"]["type"] == "LineString"
               for c in ft["geometry"]["coordinates"]]
    return sum(p[1] for p in pts) / len(pts), sum(p[0] for p in pts) / len(pts)


def route_rev(port):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/state", timeout=1) as r:
            return json.load(r).get("route")
    except (OSError, ValueError):
        return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", default="0", help="camera (numar), fisier video sau URL, pentru camera_test.py")
    ap.add_argument("--model", default="", help="alt model de pozitii pentru camera_test.py")
    ap.add_argument("--no-camera", action="store_true", help="porneste cu camera oprita (c + Enter o porneste)")
    ap.add_argument("--drone", default="", metavar="ADRESA",
                    help="numele sau adresa dronei: statia arata imaginea ei (portul %d), camera laptopului ramane oprita"
                    % C.STREAM_PORT)
    ap.add_argument("--fleet", nargs="?", const="route", default="", metavar="LAT,LON",
                    help="doua drone simulate: langa traseu (fara valoare) sau langa punctul dat")
    ap.add_argument("--route", default="", help="alt fisier de traseu (GeoJSON) pentru statie")
    ap.add_argument("--here", default="", metavar="LAT,LON",
                    help="pozitia laptopului, pusa de mana (altfel se poate lua din browser, din pagina statiei)")
    args = ap.parse_args()

    py = detection_python()
    ip = lan_ip()
    drone = ""
    if args.drone:
        try:                                      # adresa IPv4, cautata o data: numele .local se rezolva incet
            drone = socket.gethostbyname(args.drone)
        except OSError:
            sys.exit(f"Nu gasesc drona la {args.drone}: e pornita si in aceeasi retea cu laptopul?")
    for port, what in ((C.BASE_HTTP_PORT, "statia"), (C.STREAM_PORT, "imaginea camerei")):
        if listening(port) and not (drone and port == C.STREAM_PORT):
            sys.exit(f"Portul {port} ({what}) e deja ocupat: opriti programul care il foloseste si porniti din nou.")
    def packages():
        if subprocess.call([py, "-c", "import cv2, ultralytics"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL):
            print("Lipsesc pachetele de detectie. Intr-un mediu cu Python 3.10 sau mai nou:\n"
                  "  python3 -m venv .venv && .venv/bin/pip install -r requirements.txt\n"
                  "(pe Windows: .venv\\Scripts\\pip). Statia merge mai departe fara camera.", flush=True)
            return False
        return True

    procs = {}                                    # nume -> (comanda, proces)

    def start(name, script=None, *extra):
        # grup separat: Ctrl+C ajunge doar aici, iar de aici le oprim curat pe toate
        own = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt"
               else {"start_new_session": True})
        # doar detectia are nevoie de pachetele din .venv; statia ramane pe Python-ul cu care a pornit demo.py
        # (pe macOS, firewall-ul intreaba separat pentru fiecare Python care primeste conexiuni din retea)
        run = py if script == "camera_test.py" else sys.executable
        cmd = [run, os.path.join(ROOT, script), *extra] if script else procs[name][0]      # fara script: porneste din nou
        procs[name] = (cmd, subprocess.Popen(cmd, cwd=ROOT, **own))

    def stop_all():
        for _, p in procs.values():
            if p.poll() is None:
                p.terminate()
        end = time.time() + 4
        for _, p in procs.values():
            try:
                p.wait(max(0.1, end - time.time()))
            except subprocess.TimeoutExpired:
                p.kill()

    for sig in ("SIGTERM", "SIGHUP"):             # si la inchiderea ferestrei de terminal oprim tot
        if hasattr(signal, sig):
            signal.signal(getattr(signal, sig), lambda *_: sys.exit(0))
    try:
        port = C.BASE_HTTP_PORT
        station = ["--video", f"http://{drone or '127.0.0.1'}:{C.STREAM_PORT}/stream", "--relay-video"]
        if args.route:
            station += ["--route", args.route]
        if args.here:
            station += ["--here", args.here]
        start("statia", "base_station.py", *station)
        for _ in range(40):                       # restul porneste dupa ce statia asculta
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/api/state", timeout=0.5).close()
                break
            except OSError:
                time.sleep(0.25)

        def fleet_start():
            try:
                lat, lon = route_center(port) if args.fleet == "route" else map(float, args.fleet.split(","))
            except (OSError, ValueError, KeyError, ZeroDivisionError):
                print("Dronele simulate nu au pornit: nu am un traseu sau un punct LAT,LON pentru ele.", flush=True)
                return
            start("dronele simulate", "fake_fleet.py", "--lat", f"{lat:.5f}", "--lon", f"{lon:.5f}", "--n", "2")

        def stop(name):
            p = procs.pop(name)[1]
            p.terminate()
            try:
                p.wait(4)
            except subprocess.TimeoutExpired:
                p.kill()

        def camera_start():
            """Porneste camera; pe macOS cere intai accesul si asteapta raspunsul. True daca a pornit."""
            if not packages():
                return False
            if sys.platform == "darwin" and args.source.isdecimal():
                print("Astept accesul la camera: daca macOS intreaba, apasati Allow.", flush=True)
                asking = subprocess.Popen([py, "-c", CAMERA_ACCESS, args.source, "600"], cwd=ROOT, start_new_session=True)
                procs["accesul la camera"] = (None, asking)        # ca stop_all sa-l opreasca la Ctrl+C
                code = asking.wait()
                del procs["accesul la camera"]
                if code in (2, 3):
                    print(("macOS refuza accesul la camera" if code == 2 else "Intrebarea de acces la camera a stat 10 "
                           "minute fara raspuns") + "; statia merge mai departe fara camera.\nDati voie programului din "
                          "care ati pornit (Terminal, VS Code...) in System Settings > Privacy & Security > Camera,\napoi "
                          "scrieti c si Enter.", flush=True)
                    return False
            extra = ["--source", args.source, "--base-host", "127.0.0.1"]      # imaginea ramane pe 127.0.0.1
            if args.model:
                extra += ["--model", args.model]
            start("camera", "camera_test.py", *extra)
            print("Camera e pornita. c + Enter o opreste.", flush=True)
            return True

        if args.fleet:
            fleet_start()
        print(f"\nDemo pornit.\n"
              f"  Pe laptop:   http://localhost:{port}\n"
              f"  Pe tableta:  statia e la {ip}:{port} (aceeasi retea Wi-Fi)\n"
              + (f"  Imaginea:    de la drona ({args.drone}, {drone}); pe ea: drone_node.py --base-host {ip}\n" if drone else
                 "  Camera:      c + Enter o opreste sau o porneste; ridicati un brat langa cap o secunda\n") +
              "  Traseu:      in pagina de pe laptop, Fleet > Draw New Route\n"
              "  Ctrl+C opreste tot.\n", flush=True)

        keys = queue.Queue()

        def read_keys():
            try:
                for line in sys.stdin:
                    keys.put(line.strip().lower())
            except (OSError, ValueError):
                pass
        threading.Thread(target=read_keys, daemon=True).start()

        if not args.no_camera and not drone:
            camera_start()
        camera_up, quick_stops, rev, rev_at = time.time(), 0, route_rev(port), time.time()
        while True:
            time.sleep(0.5)
            while not keys.empty():
                if keys.get() != "c":
                    continue
                if drone:
                    print("Cu --drone imaginea vine de la drona; camera laptopului ramane oprita.", flush=True)
                    continue
                if "camera" in procs:
                    stop("camera")
                    print("Camera e oprita. c + Enter o porneste din nou.", flush=True)
                elif camera_start():
                    camera_up, quick_stops = time.time(), 0
            if args.fleet == "route" and time.time() - rev_at > 2:       # traseu nou in pagina: dronele simulate il urmeaza
                rev_at, now = time.time(), route_rev(port)
                if now is not None and now != rev:
                    rev = now
                    if "dronele simulate" in procs:
                        stop("dronele simulate")
                    fleet_start()
            for name, (_, p) in list(procs.items()):
                if p.poll() is None:
                    continue
                if name == "statia":
                    print(f"\nStatia s-a oprit (cod {p.returncode}).", flush=True)
                    return 1
                if name != "camera":
                    print(f"\n{name} s-au oprit (cod {p.returncode}); statia merge mai departe.", flush=True)
                    del procs[name]
                    continue
                # camera: o pornim din nou (un cablu miscat sau alt program care a luat-o pentru o clipa)
                quick_stops = quick_stops + 1 if time.time() - camera_up < 30 else 1
                if quick_stops > 5:
                    print("\nCamera nu porneste; statia merge mai departe fara ea. Verificati ca nu o foloseste alt "
                          "program si ca programul din care ati pornit\nare voie la camera (System Settings > Privacy & "
                          "Security > Camera), apoi scrieti c si Enter. Alta camera: --source 1", flush=True)
                    del procs[name]
                    continue
                print(f"\nCamera s-a oprit (cod {p.returncode}); o pornesc din nou in 3 secunde.", flush=True)
                time.sleep(3)
                start("camera")
                camera_up = time.time()
    except KeyboardInterrupt:
        return 0
    finally:
        stop_all()


if __name__ == "__main__":
    sys.exit(main())
