#!/bin/bash
# Instalare pe Raspberry Pi 4, Raspberry Pi OS pe 64 de biti.   Rulati:  bash setup_pi.sh
# NETESTAT pe un Raspberry real: daca un pas da eroare, mesajul lui spune ce lipseste.
set -e
cd "$(dirname "$0")"

if [ "$(uname -m)" != "aarch64" ]; then
    echo "Trebuie Raspberry Pi OS pe 64 de biti (aici: $(uname -m)). Rescrieti cardul cu varianta 64-bit."
    exit 1
fi

sudo apt-get update
sudo apt-get install -y python3-venv python3-pip libgl1 libglib2.0-0 alsa-utils
sudo apt-get install -y python3-picamera2 || echo "picamera2 nu s-a instalat: merge doar webcam USB (--source 0)"

# Portul serial catre controlerul de zbor: fara consola pe el, Bluetooth oprit ca sa fie stabil.
sudo raspi-config nonint do_serial_hw 0 || true
sudo raspi-config nonint do_serial_cons 1 || true
CFG=/boot/firmware/config.txt; [ -f "$CFG" ] || CFG=/boot/config.txt
grep -q "^dtoverlay=disable-bt" "$CFG" || echo "dtoverlay=disable-bt" | sudo tee -a "$CFG" > /dev/null

# Mediul Python vede si pachetele de sistem (picamera2). Pastram aceeasi generatie de numpy ca sistemul,
# altfel picamera2 nu mai porneste.
python3 -m venv --system-site-packages .venv
NP=$(python3 -c "import numpy; print(numpy.__version__.split('.')[0])" 2>/dev/null || echo "")
PIN=""; [ "$NP" = "1" ] && PIN="numpy<2"
.venv/bin/pip install --upgrade pip
.venv/bin/pip install $PIN ultralytics ncnn pymavlink pyserial lap

.venv/bin/python - <<'PY'
import cv2, ncnn, ultralytics
from ultralytics import YOLO
import numpy as np, time
m = YOLO("yolo11n-pose_ncnn_model", task="pose")
f = np.zeros((480, 640, 3), np.uint8)
m.predict(f, imgsz=480, verbose=False)
t = time.time()
for _ in range(5):
    m.predict(f, imgsz=480, verbose=False)
print(f"OK: ultralytics {ultralytics.__version__}, {(time.time() - t) / 5 * 1000:.0f} ms pe cadru")
PY

echo
echo "Gata. Reporniti o data (sudo reboot) pentru portul serial, apoi:"
echo "  .venv/bin/python drone_node.py --source 0 --model yolo11n-pose_ncnn_model --imgsz 480 --base-host <IP laptop>"
