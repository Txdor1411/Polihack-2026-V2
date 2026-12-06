"""Reguli de detectie: semnul X si om cazut. Doar biblioteca standard, usor de testat."""
import math
from dataclasses import dataclass, field

import config as C

NOSE, L_SH, R_SH, L_EL, R_EL, L_WR, R_WR, L_HIP, R_HIP = 0, 5, 6, 7, 8, 9, 10, 11, 12


def _ok(kconf, idxs, min_conf):
    return kconf is None or all(kconf[i] >= min_conf for i in idxs)


def segments_cross(a, b, c, d):
    """Segmentele a-b si c-d se intersecteaza propriu-zis (nu doar se ating la capete)."""
    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0


def is_x_sign(kpts, kconf=None, min_conf=C.KPT_CONF):
    """Semn de ajutor: brate incrucisate deasupra capului. kpts = 17 puncte (x, y), format COCO.

    Cand bratele se incruciseaza, modelul incurca des stanga cu dreapta, asa ca acceptam trei dovezi:
    incheieturi in ordine inversa fata de umeri, antebrate care se intersecteaza, sau brate ridicate
    mult deasupra capului, cu incheieturile mai apropiate decat coatele.
    """
    if kpts is None or len(kpts) < 13 or not _ok(kconf, (NOSE, L_SH, R_SH, L_WR, R_WR), min_conf):
        return False
    nose, ls, rs, lw, rw = kpts[NOSE], kpts[L_SH], kpts[R_SH], kpts[L_WR], kpts[R_WR]
    if not (lw[1] < nose[1] and rw[1] < nose[1]):        # y mic = sus in imagine
        return False
    if (lw[0] - rw[0]) * (ls[0] - rs[0]) < 0:            # ordinea incheieturilor e inversa fata de umeri
        return True
    if kconf is not None and _ok(kconf, (L_EL, R_EL), min_conf) and \
            segments_cross(kpts[L_EL], lw, kpts[R_EL], rw):
        return True
    # Modelul leaga de obicei fiecare incheietura de cotul de pe aceeasi parte chiar cand bratele sunt
    # incrucisate, deci nu putem cere dovada incrucisarii. Acceptam brate ridicate mult deasupra capului
    # (nu doar "mainile pe cap") care se aduna spre interior.
    sw = abs(ls[0] - rs[0])                              # latimea umerilor, ca unitate de masura
    gap = abs(lw[0] - rw[0])
    if sw <= 0 or min(nose[1] - lw[1], nose[1] - rw[1]) < 0.6 * sw or gap > 0.8 * sw:
        return False
    if kconf is not None and _ok(kconf, (L_EL, R_EL), min_conf):
        return gap < abs(kpts[L_EL][0] - kpts[R_EL][0])
    return True


class KeypointSmoother:
    """Filtru One Euro pe fiecare articulatie: scoate tremuratul cand omul sta, fara intarziere cand se misca."""

    def __init__(self, min_cutoff=1.0, beta=0.02, d_cutoff=1.0):
        self.min_cutoff, self.beta, self.d_cutoff = min_cutoff, beta, d_cutoff
        self.state = {}          # track_id -> {"t": ultima data vazut, "k": [None | (t, x, y, vx, vy)]}

    @staticmethod
    def _alpha(cutoff, dt):
        return 1.0 / (1.0 + 1.0 / (2 * math.pi * cutoff * dt))

    def update(self, t, tid, kpts, kconf=None, min_conf=C.KPT_CONF):
        if kpts is None:
            return None
        st = self.state.setdefault(tid, {"t": t, "k": [None] * len(kpts)})
        st["t"] = t
        out = []
        for i, (x, y) in enumerate(kpts):
            prev = st["k"][i] if i < len(st["k"]) else None
            if kconf is not None and kconf[i] < min_conf:
                st["k"][i] = None                       # punct nesigur: nu tragem dupa noi o pozitie veche
                out.append((x, y))
                continue
            if prev is None or t - prev[0] <= 0 or t - prev[0] > 1.0:
                st["k"][i] = (t, x, y, 0.0, 0.0)
                out.append((x, y))
                continue
            pt, px, py, pvx, pvy = prev
            dt = t - pt
            a_d = self._alpha(self.d_cutoff, dt)
            vx = pvx + a_d * ((x - px) / dt - pvx)
            vy = pvy + a_d * ((y - py) / dt - pvy)
            a = self._alpha(self.min_cutoff + self.beta * math.hypot(vx, vy), dt)
            nx, ny = px + a * (x - px), py + a * (y - py)
            st["k"][i] = (t, nx, ny, vx, vy)
            out.append((nx, ny))
        for old_id in [k for k, v in self.state.items() if t - v["t"] > 2.0]:
            del self.state[old_id]
        return out


def is_lying(box, kpts=None, kconf=None, min_conf=C.KPT_CONF):
    """Intins pe jos: trunchi mai mult orizontal decat vertical, sau chenar lat."""
    x1, y1, x2, y2 = box
    w, h = x2 - x1, y2 - y1
    if h <= 0:
        return False
    if kpts is not None and len(kpts) >= 13 and _ok(kconf, (L_SH, R_SH, L_HIP, R_HIP), min_conf):
        sx = (kpts[L_SH][0] + kpts[R_SH][0]) / 2
        sy = (kpts[L_SH][1] + kpts[R_SH][1]) / 2
        hx = (kpts[L_HIP][0] + kpts[R_HIP][0]) / 2
        hy = (kpts[L_HIP][1] + kpts[R_HIP][1]) / 2
        if abs(sx - hx) + abs(sy - hy) > 0.15 * max(w, h):   # trunchi vizibil, nu degenerat
            return abs(sx - hx) > abs(sy - hy)
    # Soldurile nu se vad (om asezat sau taiat de marginea imaginii): chenarul e lat fara ca omul sa fie
    # intins. Daca are capul clar deasupra umerilor, e drept.
    if kpts is not None and len(kpts) >= 7 and kconf is not None and _ok(kconf, (NOSE, L_SH, R_SH), min_conf):
        sx = (kpts[L_SH][0] + kpts[R_SH][0]) / 2
        sy = (kpts[L_SH][1] + kpts[R_SH][1]) / 2
        nx, ny = kpts[NOSE]
        if sy - ny > abs(nx - sx) and sy - ny > 0.1 * h:
            return False
    # Chenar taiat de marginea imaginii si fara trunchi vizibil: nu stim cum sta omul, deci nu alarmam.
    edge = 4
    if x1 <= edge or y1 <= edge or x2 >= C.FRAME_W - edge or y2 >= C.FRAME_H - edge:
        return False
    return w / h > C.LYING_ASPECT


@dataclass
class Person:
    last_seen: float
    box: tuple
    anchor: tuple = None         # pozitia de la care masuram "nemiscat"
    lying_since: float = None
    x_since: float = None
    fall_sent: bool = False
    x_sent: bool = False


@dataclass
class Event:
    kind: str                    # "FALLEN" sau "X_SIGN"
    track_id: int
    box: tuple
    t: float


@dataclass
class EventDetector:
    people: dict = field(default_factory=dict)

    def _inherit(self, tid, box, t, active_ids):
        """Trackerul schimba uneori numarul unei persoane intinse; preluam starea celei vechi de langa."""
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        size = max(box[2] - box[0], box[3] - box[1])
        for old_id, p in list(self.people.items()):
            if old_id in active_ids or p.anchor is None or t - p.last_seen > C.LOST_SECONDS:
                continue
            if abs(p.anchor[0] - cx) + abs(p.anchor[1] - cy) < C.STILL_FRAC * size:
                del self.people[old_id]
                return p
        return None

    def update(self, t, tracks):
        """tracks: lista de dict {id, box, kpts, kconf}. Intoarce evenimentele noi."""
        events = []
        active_ids = {tr["id"] for tr in tracks}
        for tr in tracks:
            tid, box = tr["id"], tuple(tr["box"])
            p = self.people.get(tid) or self._inherit(tid, box, t, active_ids) or Person(last_seen=t, box=box)
            self.people[tid] = p
            p.last_seen, p.box = t, box
            cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
            size = max(box[2] - box[0], box[3] - box[1])

            # --- om cazut: intins si nemiscat un timp ---
            lying = is_lying(box, tr.get("kpts"), tr.get("kconf"))
            moved = p.anchor is None or abs(cx - p.anchor[0]) + abs(cy - p.anchor[1]) > C.STILL_FRAC * size
            if not lying:
                p.lying_since, p.anchor, p.fall_sent = None, None, False
            elif moved or p.lying_since is None:
                p.anchor, p.lying_since = (cx, cy), t
            elif not p.fall_sent and t - p.lying_since >= C.FALL_SECONDS:
                p.fall_sent = True
                events.append(Event("FALLEN", tid, box, t))

            # --- semnul X tinut un timp ---
            if is_x_sign(tr.get("kpts"), tr.get("kconf")):
                p.x_since = p.x_since if p.x_since is not None else t
                if not p.x_sent and t - p.x_since >= C.X_SECONDS:
                    p.x_sent = True
                    events.append(Event("X_SIGN", tid, box, t))
            else:
                p.x_since, p.x_sent = None, False

        for tid in [k for k, p in self.people.items() if t - p.last_seen > C.LOST_SECONDS]:
            del self.people[tid]
        return events

    def lying_progress(self, tid, t):
        """0..1, pentru cronometrul desenat pe ecran."""
        p = self.people.get(tid)
        if not p or p.lying_since is None:
            return 0.0
        return min(1.0, (t - p.lying_since) / C.FALL_SECONDS)
