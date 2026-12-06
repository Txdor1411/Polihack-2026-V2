"""Toate valorile de reglat sunt aici. Calibrati-le pe hardware-ul vostru."""

# --- Camera ---
LAPTOP_CAMERA_DRONE_ID = 1
FRAME_W = 640
FRAME_H = 480
HFOV_DEG = 62.0          # unghi orizontal de vedere al camerei (Pi Camera v2 ~62)
VFOV_DEG = 49.0          # unghi vertical de vedere
CAM_TILT_DEG = 45.0      # cat e inclinata camera in jos fata de orizontala

# --- Detectie ---
MODEL = "yolo11n-pose.pt"
IMGSZ = 640                 # 416 e de ~2 ori mai rapid pe Raspberry, dar rateaza oamenii intinsi
DET_CONF = 0.15             # jos intentionat: oamenii intinsi primesc scoruri mici; alerta cere oricum 5 s
KPT_CONF = 0.40          # incredere minima pentru un punct de pe corp

FALL_SECONDS = 5.0       # cat sta intins + nemiscat pana la alerta (in realitate 10-15 s)
STILL_FRAC = 0.35        # miscare maxima (fractiune din latura mare a chenarului) ca sa conteze "nemiscat"
LYING_ASPECT = 1.25      # latime/inaltime chenar peste care consideram "intins"
X_SECONDS = 1.0          # cat trebuie tinut semnul X
ARM_SECONDS = 1.0        # cat trebuie tinut un brat ridicat (drone_node.py)
ARM_GAP_S = 0.7          # pauza maxima intre doua cadre cu bratul sus (pe Raspberry sunt ~4 cadre/s)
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

# --- Harta 3D din statia de baza ---
# Surse publice, fara cheie. Pentru alt furnizor schimbati doar valorile de aici (nu puneti chei secrete in repo).
MAPLIBRE_JS = "https://unpkg.com/maplibre-gl@5.24.1/dist/maplibre-gl.js"
MAPLIBRE_CSS = "https://unpkg.com/maplibre-gl@5.24.1/dist/maplibre-gl.css"
MAP_BASE_TILES = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
MAP_BASE_ATTRIBUTION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
# Relief (DEM): Terrain Tiles (Mapzen/Tilezen) din AWS Open Data, codare "terrarium", pana la zoom 15.
MAP_DEM_TILES = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
MAP_DEM_ENCODING = "terrarium"
MAP_DEM_MAXZOOM = 15
MAP_DEM_ATTRIBUTION = ('Relief: <a href="https://github.com/tilezen/joerd/blob/master/docs/attribution.md">'
                       'Terrain Tiles (Mapzen, EU-DEM, SRTM)</a>')
MAP_DEM_EXAGGERATION = 1.4   # cat de accentuat e relieful in 3D
MAP_PITCH_DEG = 62           # inclinarea vederii 3D de pornire
MAP_BEARING_DEG = -35        # rotirea vederii 3D de pornire
# Imagini din satelit: Sentinel-2 cloudless 2016 (EOX), licenta CC BY 4.0. Sir gol = fara butonul "Satelit".
MAP_SAT_TILES = "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/g/{z}/{y}/{x}.jpg"
MAP_SAT_MAXZOOM = 14
MAP_SAT_ATTRIBUTION = ('<a href="https://s2maps.eu">Sentinel-2 cloudless</a> by EOX IT Services GmbH '
                       '(contains modified Copernicus Sentinel data 2016)')
MAP_DEFAULT_BASE = "teren"   # fundalul de pornire: "teren", "sat" sau "osm"
MAP_DEM_RESOLUTION_M = 28    # rezolutia reala a datelor de relief din zona (EU-DEM ~25-30 m); umbrele se calculeaza la scara ei
# Detalii vectoriale (paduri, ape, drumuri, cladiri, nume de locuri): OpenFreeMap, fara cheie. Sir gol = fara ele.
MAP_VECTOR_URL = "https://tiles.openfreemap.org/planet"
MAP_GLYPHS_URL = "https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf"   # fonturile numelor de pe harta
# Aspectul "teren" (map_fx.js): sol desenat de shader din relief, copaci si cladiri 3D, shader final. False = harta simpla.
MAP_FX = True
MAP_FX_TILE_PX = 256         # procedural ground texture; route and labels render independently
MAP_FX_SHADE = 1.6           # cat de apasat e relieful in lumina si umbre (nu schimba geometria)
MAP_SUN_AZIMUTH_DEG = 262    # de unde bate soarele (grade de la nord, in sensul acelor de ceas); din stanga vederii de pornire
MAP_SUN_ALTITUDE_DEG = 38    # cat de sus e soarele; mai jos = umbre mai lungi
# Copacii sunt decor: pusi pe o grila fixa acolo unde imaginea din satelit arata padure (si in padurile / parcurile
# din OpenStreetMap), nu copaci masurati. spacing = pasul grilei in metri, scale = marimea lor, radius = pana unde
# se pun in jurul punctului privit (metri), max = cati cel mult, routeClear = culoar liber pe langa traseu (metri),
# conifers = cati sunt brazi la munte (de la ~700 m in sus; spre ses scad treptat, in oras raman mai mult foioase),
# urban = cat de des apar copaci prin cartiere, in curti si intre blocuri (0 = deloc; mai multi unde satelitul vede verde).
MAP_TREES = {"spacing": 24, "density": 0.9, "conifers": 0.65, "bushes": 0.02, "scale": 0.85, "minZoom": 13.3,
             "radius": 1500, "max": 3000, "routeClear": 14, "urban": 0.8}
MAP_POST_FX = {"enabled": False, "sharpen": 0.35, "contrast": 0.18, "saturation": 1.06, "vignette": 0.22}
# Drona cu trusa: viteza de croaziera presupusa (m/s), folosita doar pentru timpul estimat afisat in statia de baza.
# Statia nu comanda drona; "Send Kit Drone" doar noteaza trimiterea.
KIT_DRONE_SPEED_MPS = 8.0
ROUTE_FILE = "route.geojson"  # traseul cursei; inlocuiti fisierul cu traseul real
