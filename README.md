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
| `tracker.yaml` | pragurile de urmărire, coborâte pentru oameni întinși |
| `fake_fleet.py` | drone simulate pe hartă, marcate „simulat” |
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

## Ce nu a fost testat

- Un om real întins pe jos, văzut de sus dintr-un unghi de 45 de grade. Fotografia rotită e doar o
  aproximare; modelul dă scoruri mici pentru oameni întinși, deci acesta e primul lucru de probat.
- Semnul X cu o persoană reală (doar pe puncte construite de mână).

- `mav.py` și apropierea nu au fost rulate nici în simulator, nici pe dronă. Probați întâi în
  simulatorul ArduPilot (SITL): `--mav udp:127.0.0.1:14550 --approach`.
- `SerialLink` (radio pe port serial) nu a fost rulat pe hardware.
- Camera Pi (`--source picam`) nu a fost rulată.
