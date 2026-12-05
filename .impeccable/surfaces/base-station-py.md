---
version: 1
slug: "base-station-py"
primary_target: "base_station.py"
related_targets: []
---

# Base station screen

Scope: the single screen served at `/` by `base_station.py`. Visitor mode: Operate.

Audience and job: a race safety operator on a laptop (tablet as fallback) who reviews what the drones detect and starts an intervention. Constraints: English copy, map look unchanged, no invented data, kit dispatch simulated in the demo.

Memorable moment: the operator confirms an alert and the kit drone's path draws across the terrain toward the runner.

Unresolved: whether runner positions get bib numbers later; whether kit dispatch becomes a real command.

## Direction contract

THESIS: the terrain is the screen; everything else is a dark sheet resting on it. Refuses the three-column dashboard with a header bar and a boxed map.

OWN-WORLD: dark Liquid Glass sheets with 28px corners (tinted charcoal, the terrain showing through; opaque #222327 when transparency is reduced), grouped rows as darker wells in the glass, round translucent controls over the map, one blue accent (#60A0F8) for actions and selection, yellow for "needs review", red for a confirmed emergency. System sans, bold titles, values with small bold capital unit suffixes (11px, typed as capitals).

STORY: the operator sees a detection, checks its numbers and where it is on the terrain, confirms or dismisses it, then marks that help was called, records a kit drone, and follows it on the map. The station has no detection frame to show: alerts arrive over radio as numbers only, and the one video feed is whatever `--video` points at.

FIRST VIEWPORT: full-bleed 3D map. Left, a narrow Fleet sheet that hugs its content: the drones, the map legend, the last radio packets folded away. Right, the Alerts sheet: counts strip, every alert that waits for a decision opened with its four values and its actions, earlier alerts as rows below. Between the sheets: round glass map controls top right (map style, 3D, whole route, compass), scale and attribution bottom left, the single drone-camera tile bottom right. From 960 to 1199px Fleet stays collapsed to a round button until the operator opens it; under 960px the map stays full-bleed under one bottom glass sheet and a floating glass tab bar picks Alerts, Fleet or Map.

Shipped differently from the first draft of this contract, on purpose: no filter pills (nothing to filter in a demo), no detection frame (no such data), video as its own tile over the map instead of inside Fleet (one feed, not per drone), map controls as a vertical group instead of a bottom-centre pill. Help and kit dispatch are only recorded by the station; the kit dispatch carries a DEMO tag wherever it shows.

FORM: floating sheets over a live map, in the Slopes app's vocabulary. seed: none (pinned) "hai sa copiem designul aplicatiei slopes". Material pinned later by the user: "please use liquid glass where you can on the tablet version, i will have it on my ipad and also on the laptop if you can, i will have a mac".

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
