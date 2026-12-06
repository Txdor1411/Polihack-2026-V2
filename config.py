"""Toate valorile de reglat sunt aici. Calibrati-le pe hardware-ul vostru."""

# --- Camera ---
FRAME_W = 640
FRAME_H = 480
HFOV_DEG = 62.0          # unghi orizontal de vedere al camerei (Pi Camera v2 ~62)
VFOV_DEG = 49.0          # unghi vertical de vedere
CAM_TILT_DEG = 45.0      # cat e inclinata camera in jos fata de orizontala

# --- Detectie ---
MODEL = "yolo11n-pose.pt"
IMGSZ = 640                 # 416 e de ~2 ori mai rapid pe Raspberry, dar rateaza oamenii intinsi
DET_CONF = 0.15             # jos intentionat: oamenii intinsi primesc scoruri mici; alerta cere oricum 5 s
KPT_CONF = 0.30             # sub acest scor o articulatie nu e desenata si nu intra in reguli

FALL_SECONDS = 5.0       # cat sta intins + nemiscat pana la alerta (in realitate 10-15 s)
STILL_FRAC = 0.35        # miscare maxima (fractiune din latura mare a chenarului) ca sa conteze "nemiscat"
LYING_ASPECT = 1.25      # latime/inaltime chenar peste care consideram "intins"
X_SECONDS = 1.0          # cat trebuie tinut semnul X
LOST_SECONDS = 2.0       # dupa cat timp uitam o persoana disparuta

# --- Estimarea distantei (om in picioare) ---
# Calibrare: un coleg sta la REF_DIST_M metri; notati inaltimea chenarului in pixeli.
REF_DIST_M = 3.0
REF_HEIGHT_PX = 300.0

# --- Apropiere ---
TARGET_DIST_M = 2.5      # unde se opreste drona
DIST_TOL_M = 0.3
V_MAX = 0.4              # m/s inainte, maxim
KP_FWD = 0.4             # m/s pe metru de eroare
YAW_MAX = 0.5            # rad/s
KP_YAW = 0.8             # rad/s la eroare orizontala maxima
ALIGN_LIMIT = 0.3        # inainteaza doar daca tinta e la mai putin de 30% de centru
TARGET_LOST_S = 1.0      # fara detectie atat timp -> viteza zero

# --- Retea ---
BASE_HOST = "127.0.0.1"
BASE_UDP_PORT = 5005
BASE_HTTP_PORT = 8000
STREAM_PORT = 8080
STATUS_PERIOD_S = 2.0
DRONE_ID = 1
