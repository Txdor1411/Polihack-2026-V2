"""Reguli de detectie: semnul X si om cazut. Doar biblioteca standard, usor de testat."""
from dataclasses import dataclass, field

import config as C

NOSE, L_SH, R_SH, L_WR, R_WR, L_HIP, R_HIP = 0, 5, 6, 9, 10, 11, 12


def _ok(kconf, idxs, min_conf):
    return kconf is None or all(kconf[i] >= min_conf for i in idxs)


def is_x_sign(kpts, kconf=None, min_conf=C.KPT_CONF):
    """Bratele incrucisate deasupra capului. kpts = 17 puncte (x, y), format COCO."""
    if kpts is None or len(kpts) < 13 or not _ok(kconf, (NOSE, L_SH, R_SH, L_WR, R_WR), min_conf):
        return False
    nose, ls, rs, lw, rw = kpts[NOSE], kpts[L_SH], kpts[R_SH], kpts[L_WR], kpts[R_WR]
    above = lw[1] < nose[1] and rw[1] < nose[1]          # y mic = sus in imagine
    crossed = (lw[0] - rw[0]) * (ls[0] - rs[0]) < 0      # ordinea incheieturilor e inversa fata de umeri
    return above and crossed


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
