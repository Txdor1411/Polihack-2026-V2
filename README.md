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
| `base_station.py` | stația de bază: hartă, flotă, verificarea alertelor și intervenția |
| `camera_test.py` | test cu cameră sau fișier video, braț ridicat, alerte UDP și previzualizare live |
| `demo.py` | demo-ul de pe laptop cu o singură comandă: stația + camera (+ drone simulate) |
| `map_fx.js` | aspectul „Teren” al hărții: sol desenat de shader, copaci și clădiri 3D (opțional) |
| `tracker.yaml` | pragurile de urmărire, coborâte pentru oameni întinși |
| `fake_fleet.py` | drone simulate pe hartă, marcate „simulat” |
| `fake_alert.py` | o alertă de test, marcată „simulat” (nu trece prin detecție) |
| `route.geojson` | traseul cursei afișat pe hartă; acum un „Demo route” — înlocuiți-l |
| `test_logic.py` | teste automate |
| `test_station.py` | teste pentru deciziile operatorului din stația de bază |
| `tablet/` | aplicația de tabletă (Expo Go): aceeași stație, cu panouri din Liquid Glass-ul iPadOS |

## Testul cu cameră pe laptop

Instalați dependențele din `requirements.txt` într-un mediu Python activ. Din rădăcina proiectului, porniți stația și camera în **două terminale**.

```sh
python base_station.py --video http://127.0.0.1:8080/stream
```

```sh
python camera_test.py --source 0 --base-host 127.0.0.1
```

Deschideți `http://localhost:8000`. Ridicați un braț lângă cap și țineți-l drept timp de o secundă, cu umărul, cotul și încheietura în cadru. Fiecare persoană are propriul număr. O menținere produce o singură alertă **Raised arm**, marcată **Camera test** în **To Review**. Coborâți brațul înainte de a repeta. Operatorul poate alege **Confirm** sau **False Alarm**. Camera nu măsoară poziția pe traseu, distanța sau direcția. Alerta apare în listă, iar fluxul live arată persoanele numerotate.

Implicit, camera are ID-ul 240 și trimite un pachet de stare la fiecare două secunde cât timp primește cadre. Alertele folosesc `ARM_UP` (tip 3) cu `FLAG_CAMERA_TEST` (`0x04`) în pachetele existente de 20 de octeți, pe UDP 5005. Câmpul de încredere reprezintă detecția persoanei. Pentru o altă cameră folosiți `--source 1`, calea unui fișier video sau un URL acceptat de OpenCV. Modelul implicit este `yolo26n-pose.pt`. La prima rulare se descarcă prin Ultralytics sau puteți alege greutățile locale cu `--model CALE`. Opriți cele două procese cu Ctrl+C în terminalele lor.

Pentru o tabletă din aceeași rețea, porniți camera cu `--stream-host 0.0.0.0` și dați stației `--video http://IP_LAPTOP:8080/stream`, înlocuind `IP_LAPTOP` cu IP-ul laptopului. Pe tabletă folosiți `http://IP_LAPTOP:8000`. Fluxul este accesibil implicit doar pe laptop.

### Cu o singură comandă

```sh
python3 demo.py --fleet
```

`demo.py` pornește stația, camera laptopului și, cu `--fleet`, două drone simulate lângă traseu; Ctrl+C le
oprește pe toate. Scrie adresa pentru laptop (`http://localhost:8000`) și pe cea pentru tabletă. Alte opțiuni:
`--source 1` (altă cameră sau un fișier video), `--no-camera` (pornește cu camera oprită),
`--drone drona.local` (imaginea vine de la dronă, unde rulează `drone_node.py --base-host <adresa laptopului>`), `--route alt.geojson`,
`--fleet LAT,LON` (dronele simulate lângă alt punct), `--here LAT,LON` (locul laptopului, scris de mână).

- **Doar camera.** Cât merge `demo.py`, scrieți `c` și Enter în terminalul lui: oprește sau pornește numai camera;
  stația și alertele rămân. Cât e oprită, caseta video spune asta în loc să țină ultimul cadru.
- **Traseu desenat pe hartă.** În pagina deschisă pe laptop, **Fleet → Draw New Route**: fiecare click pe hartă
  adaugă un punct, **Undo** îl scoate pe ultimul, **Save Route** îl salvează. Stația îl scrie în
  `route.drawn.geojson` (nu intră în git; `route.geojson` rămâne neatins), paginile deschise și aplicația de
  tabletă se încarcă din nou cu el, iar dronele simulate pornite cu `--fleet` se mută lângă el. La următoarea
  pornire stația îl folosește tot pe el, dacă nu primește `--route`. **Use the Original Route** îl șterge.
  Se desenează doar linia traseului (cu Start și Finish), nu și sectorul fără voluntari.
- Stația merge cu Python-ul cu care ați pornit `demo.py`, iar detecția cu cel din `.venv`, dacă există
  (`camera_test.py` cere Python 3.10 sau mai nou). Pe macOS firewall-ul întreabă separat pentru fiecare Python
  care primește conexiuni din rețea; de aceea imaginea camerei rămâne pe laptop (`127.0.0.1:8080`) și trece
  prin stație: pagina o cere de la `/video` (`--relay-video`), iar tableta are nevoie doar de portul 8000.
  Imaginea o vede deci oricine ajunge la stație în aceeași rețea.
- La prima pornire macOS întreabă de accesul la cameră pentru programul din care ați pornit (Terminal,
  VS Code…). `demo.py` așteaptă răspunsul până la 10 minute; stația merge între timp.
- **Locul camerei pe hartă.** Camera de test nu trimite poziție. În pagina deschisă pe laptop
  (`http://localhost:8000`), în **Fleet**, **Use This Laptop's Location** cere browserului locul laptopului și
  îl dă stației (`POST /api/here`, primit doar de pe laptop). De atunci camera apare pe hartă, iar alertele ei
  noi primesc un pin acolo, cu sursa **Laptop** și precizia spusă de browser. E locul laptopului, nu poziția
  măsurată a alergătorului, iar alertele venite înainte rămân fără pin. Dacă stația repornește, pagina trimite
  locul din nou singură, cât timp browserul mai are voie. Fără browser: `--here LAT,LON`.
- Pasul **Send Kit Drone** propune doar drone, niciodată camera de test. Dronele simulate stau lângă traseu;
  pentru un demo într-o sală, puneți-le lângă voi cu `--fleet LAT,LON` și dați stației un traseu din zonă.

## Demonstrația existentă pentru cădere și semnul X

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

## Stația de bază

Pagina de la `http://localhost:8000` este în engleză și e gândită pentru laptop (Mac) și tabletă (iPad); sub
960 px lățime harta rămâne pe tot ecranul, panoul urcă de jos peste ea, iar panourile se aleg din bara de jos
(Alerts / Fleet / Map).

Panourile, butoanele hărții, meniul și bara de file sunt din „Liquid Glass”: sticlă închisă, translucidă, prin
care se vede harta. E făcută doar din CSS (`backdrop-filter`), deci merge în Safari și în Chrome. Densitatea
sticlei e aleasă ca textul să rămână lizibil și peste stilul de hartă cel mai deschis. Dacă sistemul are pornit
„Reduce Transparency” sau browserul nu știe `backdrop-filter`, panourile devin opace, cu aceleași culori.

- Harta ocupă tot ecranul. Peste ea stau două panouri care se pot strânge: **Fleet** (stânga) și **Alerts** (dreapta).
  Între 960 și 1199 px lățime (laptop mic, tabletă culcată) Fleet stă strâns, ca harta să aibă loc; regula
  urmează lățimea ferestrei până când operatorul deschide sau strânge el panoul.
- **Alerts** e locul unde un om verifică ce a detectat drona. Fiecare alertă nouă e „To Review”:
  - **Confirm** sau **False Alarm**;
  - după confirmare: **Mark Help Called** (operatorul sună echipa medicală și notează aici; stația nu sună
    pe nimeni; e vechiul `POST /api/ack`) și **Send Kit Drone** (alege cea mai apropiată dronă activă cu poziție);
  - **Close Alert** când s-a terminat; **Undo** / **Start Over** / **Reopen** pentru greșeli.
- Cât timp panoul Alerts e strâns (pe ecran îngust: cât e deschisă altă filă), o alertă nouă apare ca
  **notificare** care crește din clopoțelul din dreapta-sus: numele alertei, drona, ora, încrederea și aceleași
  două butoane, **Confirm** și **False Alarm**. Atinsă, deschide panoul la alerta ei. După 12 secunde se
  strânge la loc în clopoțel; alerta rămâne „To Review” în panou și în numărul galben de pe clopoțel. Dacă vin
  mai multe, apar pe rând („1 more new alert”). Alertele care existau deja când s-a deschis pagina nu sunt
  anunțate, iar cu panoul deschis nu apare nimic: alerta se vede direct în listă.
- „Send Kit Drone” este deocamdată **doar notat în stație** (eticheta „DEMO” pe card, pe hartă și în Fleet):
  nu se trimite nicio comandă dronei. Linia de pe hartă și timpul estimat se calculează din pozițiile primite
  pe radio și din `KIT_DRONE_SPEED_MPS` (`config.py`).
- Fără alerte, panoul spune „No Alerts” dacă stația aude măcar o dronă și „No Drones Live” dacă nu aude
  niciuna. Nu afișează niciodată „totul e în regulă”: fără drone nu are de unde ști.
- **Fleet** arată dronele auzite de stație: baterie, „Low battery” sub 25%, „No signal” după 6 secunde fără
  pachete, „No position”. Tot acolo: legenda hărții și ultimele pachete radio.
- Video: un singur flux, cel dat cu `--video`, într-o casetă peste hartă care se poate mări. Fără `--video`
  caseta spune cum se pornește; dacă adresa nu răspunde, spune asta și reîncearcă la 5 secunde.
- API: `GET /api/state`; `POST /api/ack?id=N`; `POST /api/alert?id=N&action=confirm|dismiss|kit|close|undo`
  (`kit` cere și `drone=ID`; răspunde 409 dacă acțiunea nu se potrivește cu starea alertei).

### Pe iPad

Nu trebuie instalat nimic pe tabletă și nu trebuie cablu: stația ascultă pe toate interfețele de rețea.

1. Mac-ul și iPad-ul stau pe aceeași rețea Wi-Fi. Dacă rețeaua sălii nu lasă dispozitivele să se vadă între
   ele, puneți-le pe amândouă pe hotspotul unui telefon.
2. Pe Mac, `ipconfig getifaddr en0` arată adresa laptopului, de exemplu `192.168.1.23`.
3. Pe iPad, în Safari: `http://192.168.1.23:8000` (cu adresa de la pasul 2).
4. La prima pornire macOS poate întreba dacă Python are voie să primească conexiuni: alegeți „Allow”.
5. Opțional: Share → „Add to Home Screen”. Pagina se deschide apoi pe tot ecranul, fără barele Safari.

### Aplicația de tabletă (Expo Go)

Folderul `tablet/` e o aplicație Expo (SDK 58) care rulează în Expo Go, fără cont de dezvoltator și fără
build. Harta e chiar pagina stației, încărcată în modul „doar hartă” (`http://<laptop>:8000/?embed=1`);
panourile Fleet și Alerts, notificarea de alertă nouă, bara de file și butoanele hărții sunt native, din
Liquid Glass-ul sistemului
(iPadOS 26 sau mai nou; pe versiuni mai vechi rămân opace). Aplicația citește aceleași date
(`GET /api/state`, o dată pe secundă) și apasă aceleași butoane (`POST /api/ack`, `POST /api/alert`).

1. Pe iPad, instalați **Expo Go** din App Store. Mac-ul și iPad-ul stau pe aceeași rețea Wi-Fi
   (cablul nu ajută; Expo Go se leagă prin rețea).
2. Pe Mac, într-un terminal, porniți stația: `python base_station.py`.
3. În alt terminal, o singură dată `cd tablet && npm install`, apoi `npx expo start`.
4. Pe iPad, scanați cu Camera codul QR din terminal. La prima pornire Expo Go cere acces la rețeaua
   locală: alegeți „Allow”. Tot atunci macOS poate întreba dacă `node` și Python au voie să primească
   conexiuni: alegeți „Allow”.
5. Aplicația caută stația pe laptopul care o servește, pe portul 8000. Dacă stația e pe altă adresă,
   o scrieți în ecranul „Station Not Found” sau, mai târziu, la Fleet → „Change”.

Butonul albastru cu roată dințată e al Expo Go (meniul lui de dezvoltare), nu al aplicației. Se poate
trage în alt colț. Nu apare dacă aplicația se deschide cu adresa
`exp://<adresa laptopului>:8081?__expo_disable_fab=1`: cât merge `npx expo start`, rulați în alt terminal
`cd tablet && npm run qr` și scanați cu Camera codul afișat (adresa se poate scrie și în Safari, pe iPad).
Dacă Expo a pornit pe alt port sau Mac-ul are mai multe rețele: `npm run qr -- 8082`,
`npm run qr -- 192.168.1.20`.

Regulile de afișare (texte, stări, drona propusă pentru trusă) sunt aceleași ca în pagină și sunt scrise
a doua oară în `tablet/src/station.ts`: dacă se schimbă în `base_station.py`, se schimbă și acolo.

## Harta 3D

`http://localhost:8000` arată traseul peste relief real (MapLibre GL JS, sursă DEM `raster-dem` + `terrain`),
în vedere oblică, cu zoom, rotire, comutator 3D și „Show the whole route”. Harta nu se recentrează la
actualizări; se mută doar la click pe o dronă sau pe o alertă din panouri.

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
- Fundalul hărții are trei moduri (butonul cu straturi):
  - „Terrain” (implicit, `map_fx.js`): solul e desenat local de un shader din relief (lumină, umbre aruncate de
    creste, văi, stâncă pe pantele abrupte) și colorat după imaginile din satelit; peste el, copaci și clădiri
    3D, ape, drumuri și nume de locuri. În orașe clădirile sunt gri, iar parcurile, gazonul și cartierele sunt
    verzi, cu copaci prin curți.
  - „Satellite”: Sentinel-2 cloudless 2016 (EOX, CC BY 4.0), cu aceleași detalii 3D.
  - „Map”: OpenStreetMap simplu.
- Copacii sunt decor, nu copaci măsurați: stau pe o grilă fixă acolo unde imaginea din satelit arată
  vegetație și în pădurile / parcurile din OpenStreetMap. Clădirile, drumurile și numele vin din
  OpenStreetMap (tigle vectoriale OpenFreeMap).
- Toate sursele sunt în `config.py` și nu cer cheie: tigle OpenStreetMap, relief Terrain Tiles din AWS Open
  Data, imagini EOX, tigle vectoriale și fonturi OpenFreeMap (pentru numele de pe hartă) și MapLibre de pe
  unpkg. Interfața folosește fonturile sistemului. Atribuirea fiecărei surse e afișată pe hartă: pornește
  desfăcută și se strânge într-un buton „i” la prima mișcare a hărții. Satelitul și tiglele vectoriale sunt
  opționale: cu șirul gol în `config.py` pagina merge fără ele. Dacă treceți la un furnizor cu cheie, nu o
  puneți în repo.
- Reglaje în `config.py`: `MAP_FX` (`False` = hartă simplă, fără shadere), `MAP_TREES` (desimea și mărimea
  copacilor; `urban` = câți apar prin cartiere), `MAP_SUN_AZIMUTH_DEG` / `MAP_SUN_ALTITUDE_DEG` (lumina),
  `MAP_POST_FX` (claritate, contrast), `MAP_PITCH_DEG` / `MAP_BEARING_DEG` (vederea de pornire) și
  `MAP_DEM_EXAGGERATION` (cât de accentuat e relieful).
- Aspectul „Terrain” cere WebGL2. Fără el, sau fără `map_fx.js`, rămân „Satellite” și „Map”, tot în 3D.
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

- 48 de teste automate pentru reguli, comandă, pachet, stația de bază și testul cu cameră
  (`test_camera.py` cere pachetele din `requirements.txt`).
- Lanțul complet pe laptop, cu un video de test (o fotografie cu oameni, rotită la orizontală):
  detecție, alertă „căzut” după 5 secunde, pachet primit la bază, flux video. Circa 25 ms pe cadru
  pe procesorul laptopului.
- Harta, într-un browser Chromium la 1440×900, cu `fake_fleet.py` și `fake_alert.py`: traseul demo în 3D și
  în 2D, un oraș (Cluj-Napoca), cele trei fundaluri, selecția marker ↔ card fără recentrare la actualizări,
  confirmarea unei alerte, harta fără relief (`--dem-url` greșit) și cu `MAP_FX = False`.
- Stația de bază, în Chromium la 1440×900, 1280×800, 1024×768 și 820×1180, și în Safari pe un simulator de
  iPad (iOS 27), în picioare și culcat: panourile de sticlă, filele Alerts / Fleet / Map, confirmarea unei
  alerte, încadrarea traseului deasupra panoului.
- Aplicația de tabletă (`tablet/`), în Expo Go pe un simulator de iPad (iOS 27), în picioare și culcat:
  panourile din Liquid Glass peste harta 3D, filele, selecția marker ↔ card în ambele sensuri, confirmarea
  unei alerte, meniul de fundaluri, „Station Not Found” cu stația oprită și reconectarea când pornește.
- Mișcarea hărții pe fundalul cu copaci (Terrain), în Safari pe un simulator de iPad (iOS 27, 2360×1376):
  aceeași secvență de 13 mutări, rotiri și zoom-uri, înainte și după optimizarea din `map_fx.js`. Înainte:
  circa 40 de cadre de peste 100 ms pe secvență, multe de o jumătate de secundă. După: niciun cadru peste
  50 ms, cel mai lung 26–41 ms. Capturile hărții din aceleași unghiuri (Terrain și Satellite) au ieșit la fel
  pixel cu pixel, în afara liniei animate a dronei cu trusa. A fost rulată și calea de rezervă, în care solul
  e desenat de pagină (fără worker, cu worker care nu pornește, cu worker care cade pe parcurs).
- Notificarea de alertă nouă, cu `fake_alert.py`: în pagină (Chromium, 1280×800 și 600×820) și în aplicația
  de tabletă (Expo Go pe simulatorul de iPad, culcat și în picioare): creșterea din clopoțel, Confirm,
  False Alarm, două alerte la rând, deschiderea panoului la alerta atinsă, strângerea după 12 secunde.
  Mișcarea a fost privită cadru cu cadru: în pagină din mărimea citită la fiecare cadru, în aplicație
  dintr-o filmare a simulatorului.
- `npm run qr` (în `tablet/`): codul desenat în terminal a fost citit înapoi cu un decodor și dă adresa bună.
- `demo.py --fleet` pe un MacBook (macOS, Python 3.9 pentru stație, 3.12 în `.venv` pentru detecție): camera
  laptopului se deschide după ce accesul e acordat, imaginea ajunge în pagină prin `/video` și la adresa din
  rețea, „Camera test 240” apare în Fleet, iar închiderea terminalului oprește tot. Detecția a rulat și pe un
  video de probă (o fotografie cu oameni): persoanele sunt numerotate în imagine.
- Locul laptopului: `POST /api/here` (refuzat din rețea, fără JSON sau cu valori greșite), camera și alerta ei
  nouă puse pe hartă, cardul cu sursa „Laptop”, drona cu trusa aleasă dintre drone. În Chromium, cu locul dat
  de un browser simulat (un punct de probă), nu de unul adevărat.

## Ce nu a fost testat

- Desenarea traseului cu mouse-ul sau cu degetul: punctele au fost puse din cod, în Chromium, la 1280×800.
  Salvarea, reîncărcarea paginii, revenirea la traseul inițial și mutarea dronelor simulate au fost probate așa.
- Locul laptopului citit de un browser adevărat (Safari sau Chrome, cu Location Services) și etichetele lui
  în aplicația de tabletă: acolo codul a fost doar verificat de TypeScript.
- `demo.py` pe Windows și pe Linux.
- Un om real întins pe jos, văzut de sus dintr-un unghi de 45 de grade. Fotografia rotită e doar o
  aproximare; modelul dă scoruri mici pentru oameni întinși, deci acesta e primul lucru de probat.
- Semnul X cu o persoană reală (doar pe puncte construite de mână).

- `mav.py` și apropierea nu au fost rulate nici în simulator, nici pe dronă. Probați întâi în
  simulatorul ArduPilot (SITL): `--mav udp:127.0.0.1:14550 --approach`.
- `SerialLink` (radio pe port serial) nu a fost rulat pe hardware.
- Camera Pi (`--source picam`) nu a fost rulată.
- Aplicația de tabletă pe un iPad real (doar pe simulator): Expo Go din App Store, rețeaua Wi‑Fi a sălii
  și cum se citește sticla pe ecranul adevărat rămân de probat înainte de demo.
- Viteza hărții nu a fost măsurată pe un iPad real: cifrele de mai sus sunt din simulator, iar pe tabletă
  mișcarea a fost doar privită.
- Notificarea de alertă nouă pe un iPad real, în Safari și cu „Reduce Motion” pornit (doar în Chromium și pe
  simulator). Codul de la `npm run qr` nu a fost scanat cu camera unui iPad.
- Pagina pe un iPad real, în Safari pe Mac, în Firefox, pe telefon ori pe un calculator fără placă grafică
  (pe simulatorul de iPad a mers). Harta cere internet pentru tigle: fără conexiune rămân panoul de alerte
  și lista de drone.
