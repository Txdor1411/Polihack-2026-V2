# Dronă de siguranță pentru curse — prototip

Drona detectează un om căzut sau un semn de ajutor (brațe încrucișate deasupra capului), trimite o alertă
de 20 de octeți la bază și se poate apropia de persoană până la 2,5 metri.

## Fișiere

| Fișier | Ce face |
|---|---|
| `config.py` | toate valorile de reglat (praguri, viteze, calibrare cameră) |
| `logic.py` | regulile: om întins și nemișcat, semnul X |
| `control.py` | estimarea distanței și comanda de apropiere |
| `link.py` | pachetul radio de 20 de octeți, trimis prin UDP sau port serial |
| `mav.py` | legătura cu ArduPilot |
| `drone_node.py` | programul de pe dronă: cameră, detecție, alertă, flux video, apropiere |
| `base_station.py` | stația de bază: hartă, alerte, confirmare |
| `map_fx.js` | aspectul „Teren” al hărții: sol desenat de shader, copaci și clădiri 3D (opțional) |
| `tracker.yaml` | pragurile de urmărire, coborâte pentru oameni întinși |
| `fake_fleet.py` | drone simulate pe hartă, marcate „simulat” |
| `fake_alert.py` | o alertă de test, marcată „simulat” (nu trece prin detecție) |
| `route.geojson` | traseul cursei afișat pe hartă; acum un „Traseu demo” — înlocuiți-l |
| `test_logic.py` | teste automate |

## Pornire pe laptop, fără dronă

```
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python base_station.py --video http://localhost:8080/stream
.venv\Scripts\python drone_node.py --source 0 --show
```

Deschideți `http://localhost:8000`. Stați întinși 5 secunde în fața camerei sau țineți brațele
încrucișate deasupra capului o secundă: alerta apare în pagină.

Drone simulate pe hartă: `.venv\Scripts\python fake_fleet.py --lat 46.7712 --lon 23.6236`

Teste: `python -m unittest`

## Harta 3D

`http://localhost:8000` arată traseul peste relief real (MapLibre GL JS, sursă DEM `raster-dem` + `terrain`),
în vedere oblică, cu zoom, rotire, comutator 2D/3D și „Încadrează traseul”. Harta nu se recentrează la
actualizări; se mută doar la click pe un card sau pe butoanele de sub hartă.

```
python base_station.py
python fake_fleet.py --lat 46.5640 --lon 23.6830 --n 2
python fake_alert.py --lat 46.5668 --lon 23.6850     # alertă de test cu poziție
python fake_alert.py                                 # alertă de test fără poziție: doar în listă
```

Pe macOS și Linux comanda este `python3`.

- Traseul: `route.geojson`, coordonate `[lon, lat]`. Linia cu `role: "route"` e traseul, cea cu
  `role: "no_volunteers"` e sectorul fără voluntari, punctele au `role` `start` / `access`. Alt fișier: `--route`.
  Traseul inclus e demonstrativ (Cheile Turzii, poteci din OpenStreetMap), nu traseul oficial.
- Fundalul hărții are trei moduri:
  - „Teren” (implicit, `map_fx.js`): solul e desenat local de un shader din relief (lumină, umbre aruncate de
    creste, văi, stâncă pe pantele abrupte) și colorat după imaginile din satelit; peste el, copaci și clădiri
    3D, ape, drumuri și nume de locuri. În orașe clădirile sunt gri, iar parcurile, gazonul și cartierele sunt
    verzi, cu copaci prin curți.
  - „Satelit”: Sentinel-2 cloudless 2016 (EOX, CC BY 4.0), cu aceleași detalii 3D.
  - „Hartă”: OpenStreetMap simplu.
- Copacii sunt decor, nu copaci măsurați: stau pe o grilă fixă acolo unde imaginea din satelit arată
  vegetație și în pădurile / parcurile din OpenStreetMap. Clădirile, drumurile și numele vin din
  OpenStreetMap (tigle vectoriale OpenFreeMap).
- Toate sursele sunt în `config.py` și nu cer cheie: tigle OpenStreetMap, relief Terrain Tiles din AWS Open
  Data, imagini EOX, tigle vectoriale și fonturi OpenFreeMap, MapLibre de pe unpkg și fonturile Barlow (Google
  Fonts). Atribuirea fiecărei surse rămâne afișată pe hartă. Satelitul, tiglele vectoriale și fonturile sunt
  opționale: cu șirul gol în `config.py` pagina merge fără ele. Dacă treceți la un furnizor cu cheie, nu o
  puneți în repo.
- Reglaje în `config.py`: `MAP_FX` (`False` = hartă simplă, fără shadere), `MAP_TREES` (desimea și mărimea
  copacilor; `urban` = câți apar prin cartiere), `MAP_SUN_AZIMUTH_DEG` / `MAP_SUN_ALTITUDE_DEG` (lumina),
  `MAP_POST_FX` (claritate, contrast), `MAP_PITCH_DEG` / `MAP_BEARING_DEG` (vederea de pornire) și
  `MAP_DEM_EXAGGERATION` (cât de accentuat e relieful).
- Aspectul „Teren” cere WebGL2. Fără el, sau fără `map_fx.js`, rămân „Satelit” și „Hartă”, tot în 3D.
- Butoanele din bara din stânga aleg aspectul: hartă și video, doar harta, doar video. Fără `--video`,
  pagina pornește pe „doar harta”.
- Dacă relieful nu se încarcă, harta rămâne 2D și spune asta; panoul de alerte nu depinde de hartă.
  Probă: `python base_station.py --dem-url "http://127.0.0.1:9/{z}/{x}/{y}.png"`.
- Poziția unei alerte este cea trimisă de dronă (GPS-ul dronei la semnalare sau poziția pusă manual),
  nu poziția confirmată a alergătorului. O alertă fără poziție apare doar în listă, fără pin.

## Pe Raspberry

```
python drone_node.py --source picam --base-host <IP laptop> --mav /dev/serial0 --approach
```

- Pentru viteză, exportați modelul: `yolo export model=yolo11n-pose.pt format=ncnn` și porniți cu
  `--model yolo11n-pose_ncnn_model`.
- Dacă merge prea încet, puneți `IMGSZ = 416` în `config.py`. Atenție: la 416 un om întins a fost
  ratat în testul nostru (scor 0,24 față de 0,41 la 640). Verificați cu un coleg întins pe jos.
- Mesajul vocal: puneți un fișier `mesaj_ajutor.wav` lângă program; se redă când drona ajunge la țintă.
- Radio în loc de Wi-Fi: `--radio /dev/ttyUSB0` pe dronă și `--serial COM5` la bază.

## Siguranță

- Programul nu armează, nu decolează și nu schimbă modul de zbor. Trimite viteze doar cât timp
  pilotul ține drona în modul GUIDED; la ieșirea din GUIDED nu mai are niciun efect.
- Viteza înainte e limitată la `V_MAX` (0,4 m/s) și nu e niciodată negativă.
- Dacă ținta dispare din imagine mai mult de o secundă, comanda devine zero.

## De calibrat înainte de zbor

1. `REF_HEIGHT_PX`: un coleg stă în picioare la 3 metri de cameră; notați înălțimea chenarului în pixeli.
2. `CAM_TILT_DEG`, `HFOV_DEG`, `VFOV_DEG`: pentru camera și montajul vostru.
3. `FALL_SECONDS`: 5 pentru demo; în realitate 10–15.

## Ce a fost testat

- 26 de teste automate pentru reguli, comandă, pachet și stația de bază.
- Lanțul complet pe laptop, cu un video de test (o fotografie cu oameni, rotită la orizontală):
  detecție, alertă „căzut” după 5 secunde, pachet primit la bază, flux video. Circa 25 ms pe cadru
  pe procesorul laptopului.
- Harta, într-un browser Chromium la 1440×900, cu `fake_fleet.py` și `fake_alert.py`: traseul demo în 3D și
  în 2D, un oraș (Cluj-Napoca), cele trei fundaluri, selecția marker ↔ card fără recentrare la actualizări,
  confirmarea unei alerte, harta fără relief (`--dem-url` greșit) și cu `MAP_FX = False`.

## Ce nu a fost testat

- Un om real întins pe jos, văzut de sus dintr-un unghi de 45 de grade. Fotografia rotită e doar o
  aproximare; modelul dă scoruri mici pentru oameni întinși, deci acesta e primul lucru de probat.
- Semnul X cu o persoană reală (doar pe puncte construite de mână).

- `mav.py` și apropierea nu au fost rulate nici în simulator, nici pe dronă. Probați întâi în
  simulatorul ArduPilot (SITL): `--mav udp:127.0.0.1:14550 --approach`.
- `SerialLink` (radio pe port serial) nu a fost rulat pe hardware.
- Camera Pi (`--source picam`) nu a fost rulată.
- Harta în Firefox sau Safari, pe telefon ori pe un calculator fără placă grafică. Harta cere internet
  pentru tigle: fără conexiune rămân panoul de alerte și lista de drone.
