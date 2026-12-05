# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

A race safety operator at the base of a running race. One person, on a laptop first; a tablet is the fallback when a laptop is not at hand. They watch the course while drones patrol it and must decide quickly whether a detection is a real emergency.

## Product Purpose

Drones patrol the route of a running race and detect runners who have fallen or who signal for help with an X sign. The base station shows drones and detections on a real-terrain 3D map. A person reviews every detection before anything happens, then calls for help, sends a drone carrying a first-aid kit, or both. Success is a short, trustworthy path from "the drone saw something" to "help is on the way".

## Positioning

A human decides between detection and intervention, and the drone that found the runner can also be the first responder by carrying a first-aid kit to them.

## Operating Context

- Hackathon project (Polihack 2026). The demo is short and should mostly show the drone, so the app shows only what is useful in it.
- One screen: the map, a fleet panel over it, and one alerts panel that covers both review and intervention.
- Served by `base_station.py` (Python standard library, page embedded in the file, `map_fx.js` served from disk). The page polls `GET /api/state` every second and records operator decisions with `POST /api/alert` (confirm, dismiss, kit, close, undo); `POST /api/ack` is kept as "Mark Help Called".
- Test data comes from `fake_fleet.py` and `fake_alert.py`; simulated alerts are marked as simulated.

## Capabilities and Constraints

- The interface is in English.
- Existing and kept: 3D MapLibre map with real relief, the race route, drones and alerts from the API, a 2D fallback when relief does not load, live video, alert polling, acknowledge.
- An alert without a position stays in the list and gets no pin on the map. Nothing is invented.
- The camera never recenters on its own when data updates.
- No secret keys in the repo; map sources are keyless and keep their attribution.
- Detection, drone control, radio communication and the intervention flow in code are not to be changed without the team's say.
- Cut from scope: race log, race setup.
- Assumed, not confirmed by the team: runner positions are anonymous points where a drone sees a person (no bib numbers, no GPS trackers).
- Assumed, not confirmed by the team: "send drone with first-aid kit" is simulated on the map in the demo; no real command is sent.

## Brand Commitments

- The map keeps its current look.
- Material: Liquid Glass, at the team's request, for the sheets, the map controls, the menu and the tab bar. The station runs on an iPad and a Mac. It is dark tinted glass kept dense enough that secondary text holds 4.5:1 over the lightest map style, and it turns opaque when the system asks for reduced transparency.
- Everything outside the map follows the design language of the Slopes app, at the team's request: dark sheets over the map, round floating controls, grouped rows, a blue accent. Pill filters from that language were left out: with the handful of alerts a demo produces there is nothing to filter (Product Principle 3). Its name, logo, icons and artwork are not used.

## Evidence on Hand

- Map screenshots in the session folder (`harta-3d-munte.jpg`, `harta-3d-oras.jpg`).
- No recorded video frames, real incidents or measured response times exist yet. Do not fabricate them; label demo data as simulated.

## Product Principles

1. A person decides. No intervention starts from an unreviewed detection.
2. The map is the product; panels float over it and never replace it.
3. Show only what helps in the moment. If it is not useful in the demo, it is not on screen.
4. Never invent data. No pin without a position, and simulated data says so.
