---
name: Runner Safety Base Station
description: Dark Liquid Glass sheets and round controls floating over a full-bleed 3D terrain map, for one race safety operator.
colors:
  accent: "#60a0f8"
  accent-ink: "#0a1a2f"
  wash: "rgba(96,160,248,.18)"
  wash-text: "#8cbbfa"
  wash-sub: "#b9c6da"
  review: "#f7e674"
  review-ink: "#1c1b10"
  alarm: "#d23c45"
  warn: "#ffa0a6"
  done: "#6fdb8c"
  done-wash: "rgba(111,219,140,.14)"
  done-sub: "#c3e6cd"
  text: "#ffffff"
  text2: "#c4c4cc"
  text3: "#dcdce2"
  pill: "#47474c"
  pill-text: "#e4e4e9"
  fill: "rgba(255,255,255,.14)"
  tile: "rgba(255,255,255,.075)"
  card: "rgba(11,12,15,.34)"
  hair: "rgba(255,255,255,.1)"
  lg-rim: "rgba(255,255,255,.14)"
  page: "#1b1c1f"
  panel-opaque: "#222327"
  control-opaque: "#3c3d43"
  card-opaque: "#2c2c2e"
  tile-opaque: "#343338"
  video-backing: "#131416"
  map-chip: "rgba(34,35,39,.92)"
  route: "#e8692b"
  kit-line: "#a9ccff"
typography:
  headline:
    fontFamily: "-apple-system, BlinkMacSystemFont, 'SF Pro Text', Inter, 'Segoe UI', Roboto, sans-serif"
    fontSize: "22px"
    fontWeight: 700
    lineHeight: 1.35
    letterSpacing: "-0.01em"
  section:
    fontFamily: "-apple-system, BlinkMacSystemFont, 'SF Pro Text', Inter, 'Segoe UI', Roboto, sans-serif"
    fontSize: "19px"
    fontWeight: 700
    lineHeight: 1.35
  value:
    fontFamily: "-apple-system, BlinkMacSystemFont, 'SF Pro Text', Inter, 'Segoe UI', Roboto, sans-serif"
    fontSize: "17px"
    fontWeight: 600
    lineHeight: 1.35
    fontFeature: "tnum"
  title:
    fontFamily: "-apple-system, BlinkMacSystemFont, 'SF Pro Text', Inter, 'Segoe UI', Roboto, sans-serif"
    fontSize: "15px"
    fontWeight: 600
    lineHeight: 1.35
  body:
    fontFamily: "-apple-system, BlinkMacSystemFont, 'SF Pro Text', Inter, 'Segoe UI', Roboto, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.35
    fontFeature: "tnum"
  meta:
    fontFamily: "-apple-system, BlinkMacSystemFont, 'SF Pro Text', Inter, 'Segoe UI', Roboto, sans-serif"
    fontSize: "13px"
    fontWeight: 400
    lineHeight: 1.35
  label:
    fontFamily: "-apple-system, BlinkMacSystemFont, 'SF Pro Text', Inter, 'Segoe UI', Roboto, sans-serif"
    fontSize: "12px"
    fontWeight: 700
    lineHeight: 1.35
  unit:
    fontFamily: "-apple-system, BlinkMacSystemFont, 'SF Pro Text', Inter, 'Segoe UI', Roboto, sans-serif"
    fontSize: "11px"
    fontWeight: 700
    letterSpacing: "0.04em"
  mono:
    fontFamily: "ui-monospace, 'SF Mono', Menlo, Consolas, monospace"
    fontSize: "12px"
    fontWeight: 400
rounded:
  link: "8px"
  tile: "12px"
  step: "16px"
  menu: "18px"
  card: "20px"
  group: "24px"
  sheet: "28px"
  sheet-bottom: "30px"
  tabbar: "36px"
  pill: "999px"
  round: "50%"
spacing:
  xs: "4px"
  sm: "8px"
  md: "12px"
  lg: "14px"
  xl: "16px"
components:
  button-primary:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.accent-ink}"
    rounded: "{rounded.pill}"
    padding: "0 16px"
    height: "46px"
  button-secondary:
    backgroundColor: "{colors.fill}"
    textColor: "{colors.text}"
    rounded: "{rounded.pill}"
    padding: "0 16px"
    height: "46px"
  button-small:
    backgroundColor: "{colors.fill}"
    textColor: "{colors.text}"
    rounded: "{rounded.pill}"
    padding: "0 18px"
    height: "44px"
  button-link:
    textColor: "{colors.wash-text}"
    rounded: "{rounded.link}"
    padding: "0 6px"
    height: "44px"
  step-action:
    backgroundColor: "{colors.wash}"
    textColor: "{colors.wash-text}"
    rounded: "{rounded.step}"
    padding: "8px 14px"
    height: "56px"
  step-done:
    backgroundColor: "{colors.done-wash}"
    textColor: "{colors.done}"
    rounded: "{rounded.step}"
    padding: "8px 14px"
  step-off:
    backgroundColor: "{colors.tile}"
    textColor: "{colors.text2}"
    rounded: "{rounded.step}"
    padding: "8px 14px"
  pill-review:
    backgroundColor: "{colors.review}"
    textColor: "{colors.review-ink}"
    rounded: "{rounded.pill}"
    padding: "4px 10px"
  pill-confirmed:
    backgroundColor: "{colors.alarm}"
    textColor: "{colors.text}"
    rounded: "{rounded.pill}"
    padding: "4px 10px"
  pill-closed:
    backgroundColor: "rgba(111,219,140,.16)"
    textColor: "{colors.done}"
    rounded: "{rounded.pill}"
    padding: "4px 10px"
  pill-dismissed:
    backgroundColor: "{colors.fill}"
    textColor: "{colors.pill-text}"
    rounded: "{rounded.pill}"
    padding: "4px 10px"
  tag:
    backgroundColor: "{colors.fill}"
    textColor: "{colors.pill-text}"
    typography: "{typography.unit}"
    rounded: "{rounded.pill}"
    padding: "2px 7px"
  card:
    backgroundColor: "{colors.card}"
    textColor: "{colors.text}"
    rounded: "{rounded.card}"
    padding: "14px"
  card-tile:
    backgroundColor: "{colors.tile}"
    textColor: "{colors.text}"
    rounded: "{rounded.tile}"
    padding: "9px 12px"
  row:
    textColor: "{colors.text}"
    padding: "10px 14px"
    height: "64px"
  row-selected:
    backgroundColor: "rgba(96,160,248,.16)"
    textColor: "{colors.text}"
  sheet:
    textColor: "{colors.text}"
    rounded: "{rounded.sheet}"
    padding: "16px"
  control-round:
    textColor: "{colors.text}"
    rounded: "{rounded.round}"
    size: "48px"
  tabbar-item:
    textColor: "rgba(255,255,255,.8)"
    rounded: "{rounded.sheet-bottom}"
    width: "104px"
    height: "56px"
---

# Design System: Runner Safety Base Station

## Overview

**Creative North Star: "Glass on the Mountain"**

The terrain is the screen. A 3D map of the race course fills the viewport at every size, and everything the operator reads or presses is dark tinted glass resting on it: two sheets that hug their content, a column of round controls, a tab bar on tablets. The glass is "Liquid Glass" built in CSS alone: a tinted charcoal gradient, a backdrop blur with boosted saturation and lowered brightness, a specular rim drawn with a masked gradient, and inner highlights. It is deliberately dense. This is an operating surface for one person deciding whether a detection is an emergency, so the material is tuned for text contrast over the lightest basemap first and for translucency second.

Inside the glass the system is quiet: neutral greys, one blue for anything the operator can act on or has selected, and three status colours that only ever mean a status. Values are large and tabular with small uppercase unit suffixes. Controls are round or pill-shaped and at least 44px. The vocabulary (dark sheets over a map, round floating controls, grouped rows, a blue accent) follows the Slopes app at the team's request; its name, logo, icons and artwork are not used.

The whole interface is one string (`PAGE`) inside `base_station.py`, served by a Python standard-library HTTP server. There is no build step, no framework, no separate stylesheet, and no asset besides MapLibre and the map tiles. The Python source stays ASCII-only: non-ASCII characters in the page are written as escapes (`\u00b7` for the middle dot, `\u00b0` for the degree sign). `map_fx.js` is the map's terrain shader and belongs to the map's look, not to this system.

**Key Characteristics:**
- Full-bleed map at every breakpoint; panels float over it and never box it.
- Two glass weights: dense panels for text, lighter controls for buttons. Cards inside a sheet are darker wells, not more glass.
- Neutral glass plus one blue action colour; yellow, red, green and grey carry status only.
- System font stack, tabular numerals, values with 11px bold uppercase unit suffixes.
- Round and pill geometry, 44px minimum targets, touch-first details for iPad.
- Opaque fallbacks when `backdrop-filter` is missing or the system asks for reduced transparency.
- The station never claims an action it did not take.

## Colors

Neutral charcoal glass, white text, one blue, and a small status palette whose colours are never used decoratively.

### Primary
- **Signal Blue** (`accent`): the only action and selection colour. Primary button fill (as a vertical gradient `#7ab2fa` to `#5797f6`), the 2px ring around a selected card, the ring around a selected marker, the drone number disc in the Fleet list and on the map, the focus outline.
- **Blue Ink** (`accent-ink`): text on Signal Blue, and the dark separation ring and kit-line casing on the map.
- **Blue Wash** (`wash`) with **Wash Text** (`wash-text`) and **Wash Sub** (`wash-sub`): the tinted surface of an intervention step that is waiting to be pressed, its title, and its helper line. `wash-text` is also the text-link colour (Undo, Start Over, Reopen) and the checkmark on a selected drone row.

### Secondary
- **Review Yellow** (`review`, ink `review-ink`): "To Review". Status pill, alert icon tile, map marker with an 8px halo at 35% and a ping ring, the unread badge on the collapsed Alerts button and the tab bar, the low-battery text, the icon of an informational map notice.
- **Alarm Red** (`alarm`): "Confirmed". Status pill, alert icon tile, map marker with an 8px halo at 40%. White text on it.
- **Done Green** (`done`, wash `done-wash`, sub-text `done-sub`): recorded or closed. A completed step, the Closed pill and icon (on a 16% green wash), the "nothing is waiting" check.
- **Soft Red** (`warn`): text-weight warning on glass where Alarm Red would be too dark to read: "No signal", a stale "last update" value, the icon of the "Station Not Responding" notice.

### Neutral
- **White** (`text`): titles, values, button labels.
- **Secondary Text** (`text2`): metadata lines, tile captions, legend, empty-state body.
- **Tertiary Text** (`text3`): notes under a card, notice body, code, attribution.
- **Pill Text** (`pill-text`) on **Fill** (`fill`): tags, the neutral pill (False Alarm), neutral icon tiles, secondary buttons, the round collapse button.
- **Well** (`card`): cards, grouped rows, empty states inside a sheet. A darker fill than the sheet and nothing else: no outline, no shadow.
- **Tile** (`tile`): the four value tiles inside a card; a disabled step.
- **Hairline** (`hair`): the divider under the stat strip, between rows (inset 60px from the left), between grouped control buttons.
- **Glass Rim** (`lg-rim`): the 1px border on every glass surface, under the specular rim.
- **Page** (`page`): body background and `theme-color`; shown if the map cannot start.
- **Opaque fallbacks** (`panel-opaque`, `control-opaque`, `card-opaque`, `tile-opaque`): what `--lg-panel`, `--lg-ctl`, `--card` and `--tile` become without glass.
- **Grey Pill** (`pill`): a drone marker that has lost signal (dashed white border) and the shrunken markers of dismissed and closed alerts.
- **Map Chip** (`map-chip`): marker labels, POI labels, the kit chip, the attribution and scale backing. Near-opaque, not glass, so labels stay legible on any terrain.
- **Route Orange** (`route`) and **Kit Line** (`kit-line`): map-only. The race route (orange on a `#1f2421` casing; the no-volunteer sector is a dark dashed line on `#fffaf0`), and the dotted line from the kit drone to the alert.

### Named Rules
**The One Blue Rule.** Blue means "you can act on this" or "you selected this". Nothing is blue for decoration, and no second accent exists.

**The Status-Only Rule.** Yellow = to review, red = confirmed, green = recorded or closed, grey = dismissed. A status colour never appears on an element that does not carry that status.

**The 4.5 Floor Rule.** Every text colour holds at least 4.5:1 on the glass it sits on, measured over the lightest basemap ("Map"). The glass densities exist to guarantee this; do not thin a panel to show more terrain.

**The Say-So Rule.** Simulated data wears a `SIM` tag; the record-only kit dispatch wears a `DEMO` tag, everywhere it appears (card step, drone row, map chip).

## Typography

**Display Font:** none; the UI uses one family.
**Body Font:** system stack: -apple-system, BlinkMacSystemFont, "SF Pro Text", Inter, "Segoe UI", Roboto, sans-serif. No web fonts are loaded.
**Label/Mono Font:** ui-monospace, "SF Mono", Menlo, Consolas, monospace, for the `--video` hint and the raw radio packets only.

**Character:** native and unshowy. On the iPad and Mac the station is meant for, this resolves to San Francisco, which is what makes the glass read as part of the device. Hierarchy comes from weight (400 / 600 / 700) and a tight size ladder, never from a second face. `font-variant-numeric: tabular-nums` is set on `body`, so every number lines up and no value jitters as it updates each second.

### Hierarchy
- **Headline** (700, 22px, -0.01em): sheet titles, "Fleet" and "Alerts".
- **Section** (700, 19px): the "Earlier" heading inside the Alerts sheet. Stat values in the header use 19px at 600.
- **Value** (600, 17px): alert name on a card, tile values, empty-state heading. Rows step down to 16px.
- **Title** (600, 15px): button labels, step titles, notice titles, video messages. The primary button and the "3D" toggle use 700; menu items use 500.
- **Body** (400, 14px, line-height 1.35): default text; small buttons and text links are 14px at 600.
- **Meta** (400, 13px): metadata lines, notes, stat captions, legend, notice body. Tile captions and step helper lines are 12.5px.
- **Label** (700, 12px): status pills and badges; tab labels are 12px at 600.
- **Unit** (700, 11px, +0.04em, written in capitals): unit suffixes after a value (`%`, `M`, `MIN`, `S`, `ALERTS`, `DRONES`) with a 2px left margin, and the `SIM` / `DEMO` tags. Map marker labels are 11px at 600.
- **Mono** (12px; 11px/1.5 in the packet log): code and raw packets.

### Named Rules
**The Unit Suffix Rule.** A measured value is a number at value weight followed immediately by its unit in the 11px bold uppercase style. Units are typed in capitals in the markup; there is no `text-transform` and no real small-caps feature.

**The No Web Font Rule.** The station must work on a field laptop with a poor connection. Nothing in the type system may require a download.

## Layout

The map (`#map`) is `position: fixed; inset: 0` at every size. The interface (`#ui`) is a second fixed layer with `pointer-events: none`; only the sheets, controls and tiles on it take input, so the terrain between them stays draggable.

**Wide (>= 960px).** `#ui` is a flex row with 16px padding and 16px gaps: the Fleet sheet on the left (`flex: 0 0 clamp(248px, 22vw, 300px)`), the free map zone (`#stage`) in the middle, the Alerts sheet on the right (392px). Both sheets are `align-self: flex-start` with `max-height: 100%`: they hug their content and only scroll when it overflows. Each sheet collapses to a 48px round glass button (Fleet top-left of the stage, Alerts at the top of the right-hand control column, carrying a yellow count badge).

**960 to 1199px.** Fleet starts collapsed so the map has room beside Alerts. The rule follows the width (rotation, resize) until the operator opens or collapses Fleet once; after that their choice stands. This is a script `matchMedia` rule, not a CSS breakpoint.

**Narrow (< 960px).** One bottom sheet, `--sheet-h` tall (56vh, 56dvh where supported), inset 8px left and right, with 30px top corners and no bottom border. A floating glass tab bar (Alerts / Fleet / Map) sits centred 16px above the bottom edge and picks which sheet shows; "Map" hides both. The stage occupies the area above the sheet with 12px insets (bottom inset 104px on the Map tab). The video tile moves to the top-left of the stage, notices drop below it, and `--pip` shrinks to `clamp(170px, 30vw, 260px)`. The sheet's scroll area gets 108px of bottom padding so content clears the tab bar. Collapse buttons and reopen buttons are hidden.

**The stage.** A grid with columns `minmax(0,1fr) auto`, rows `auto minmax(0,1fr) auto`, 12px gap: notices top-left; a centred column top-right holding the map style / 3D group, the whole-route button and the compass, 10px apart; scale and attribution bottom-left; the video tile bottom-right (`--pip: clamp(200px, 24vw, 300px)`, 4:3, enlargeable to `min(100%, 640px)`). MapLibre's own controls are re-parented into these slots so none hides under a sheet. Route fitting and the camera's bottom padding are computed against the stage rectangle, so "centre" always means the visible terrain.

**Container queries.** Every `.sheet` is an inline-size container. At >= 560px of sheet width (which only happens on the narrow layout) the stat strip moves into the header row and loses its divider, the four value tiles go from 2x2 to one row, and the two intervention steps sit side by side. `#stage` is a named container: below 520px of stage width the scale and attribution move up a row and take the full width.

**Rhythm.** 16px sheet padding and layer gap; 14px between cards and inside them; 12px between an icon and its text and between stage items; 8px between sibling buttons, tiles and steps; 10px between stacked map controls; 4px between tabs.

**Touch.** `touch-action: manipulation` and a transparent tap highlight on `html`; `user-select` and the iOS callout are off on buttons, summaries and the tab bar. Enforced target sizes: 44px round buttons, small buttons, text links, menu items and the disclosure summary; 46px buttons; 48px map controls; 56px steps and tabs; 64px rows; the attribution toggle gets a 10px invisible hit margin. The page declares `apple-mobile-web-app-capable`, `mobile-web-app-capable`, `apple-mobile-web-app-status-bar-style: black`, `apple-mobile-web-app-title: Base Station`, `theme-color` and `color-scheme: dark`, so it runs full-screen from the iPad home screen.

## Elevation & Depth

Depth is material, not a shadow ladder. There are three levels: the terrain; glass floating on it; wells sunk into the glass.

**Panel glass** (sheets, the map style menu, notices, the "No Video Feed" tile): `--lg-panel`, a vertical gradient from `rgba(46,47,53,.7)` to `rgba(30,31,36,.76)`, over `--lg-panel-fx`, `blur(28px) saturate(1.8) brightness(.6)`.

**Control glass** (round buttons, the grouped map control, the compass, the tab bar): `--lg-ctl`, from `rgba(70,72,80,.58)` to `rgba(44,45,52,.64)`, over `--lg-ctl-fx`, `blur(14px) saturate(1.9) brightness(.5)`. Lighter tint, tighter blur, so controls read as lenses and panels as slabs.

Both are declared with `-webkit-backdrop-filter` and `backdrop-filter`. Both carry a 1px `--lg-rim` border, the `--lg-shine` inner highlights (a bright top edge, a faint bottom edge, a soft inner glow), and a specular rim: an `::after` pseudo-element, inset -1px, with a 145-degree white gradient (55% at the top-left, fading to nothing in the middle, 30% at the bottom-right) masked to a 1px ring with `mask-composite`.

**Wells** (cards, grouped rows, empty states): `--card`, a dark translucent fill with no ring, no shadow and no backdrop filter of their own. Value tiles inside a card step back up with `--tile`.

**Fallbacks.** `@supports not (backdrop-filter)` and `@media (prefers-reduced-transparency: reduce)` both swap panels to `#222327`, controls to `#3c3d43`, wells to `#2c2c2e` and tiles to `#343338`; the reduced-transparency branch also sets both filters to `none` and makes the video chip opaque (`#18191d`). Rim and highlights stay.

**Known limit.** There is no refraction. An SVG displacement filter cannot be applied through `backdrop-filter` in Safari, the station's main browser, so the glass blurs and tints the terrain but does not bend it.

**Native variant.** The tablet app in `tablet/` (Expo Go) draws the same two levels with the system material instead of CSS: `GlassView` from `expo-glass-effect`, style `regular`, forced dark, tinted `rgba(22,23,27,.5)` for panels and `rgba(40,41,47,.28)` for controls, with controls marked interactive. There the glass does refract, and the rim and highlights are the system's, so none of the CSS rim work is repeated. Where Liquid Glass is unavailable (before iPadOS 26) it falls back to the same opaque `#222327` and `#3c3d43`. Wells, tiles, type, color and copy are identical to the page; the map, its notices, the scale, the attribution and the video tile stay in the page, shown map-only (`?embed=1`).

### Shadow Vocabulary
- **Sheet** (`0 20px 56px rgba(0,0,0,.42), 0 2px 6px rgba(0,0,0,.25)` + shine): floating sheets. The bottom sheet uses `0 -12px 40px rgba(0,0,0,.35)`.
- **Control** (`0 10px 28px rgba(0,0,0,.34), 0 1px 3px rgba(0,0,0,.28)` + shine): round controls, tab bar; notices use the first layer.
- **Popover** (`0 16px 40px rgba(0,0,0,.45)`): the map style menu and the live video tile.
- **Marker** (`0 4px 12px rgba(0,0,0,.45)`): drone and alert markers; status halos and the selection ring are added as spread rings in the same declaration.
- **Primary lift** (`0 5px 14px rgba(0,0,0,.3)` under a bright inset top edge and a dark inset bottom edge): the primary button only. Neutral, not a coloured glow.

### Named Rules
**The Two Weights Rule.** Anything that holds text is panel glass. Anything that is only a button over the map is control glass. Do not invent a third density.

**The Wells Rule.** Inside a sheet, grouping is done by sinking (a darker fill), never by stacking another glass layer, drawing a ring, or adding a drop shadow.

**The Opaque Exit Rule.** Any new glass surface must take its fill and filter from the `--lg-*` tokens so both fallbacks cover it automatically.

## Shapes

Everything is rounded, and the radius tracks the size of the thing. Sheets are 28px (30px top corners on the bottom sheet); the tab bar is 36px with a 30px lens; the grouped map control is 24px; cards, grouped rows, empty states and the video tile are 20px; the menu and notices 18px; intervention steps 16px; value tiles, menu items and the attribution 12px; icon tiles 11px (10px in a row); text links 8px. Buttons, tags and status pills are full pills. Standalone controls, drone discs, markers and badges are circles.

Borders are hairlines only: the 1px glass rim and 1px dividers. Wells have no outline. The one heavy stroke in the system is the white 3px ring on a map marker (2px when dismissed or closed, dashed when a drone is lost), which separates the marker from any terrain colour. Icons are 24-unit inline SVGs drawn with a 2px round-capped stroke in `currentColor`, shown at 18 to 22px.

## Components

### Buttons
- **Shape:** full pill, 46px minimum height (44px for the small variant), 15px/600 label.
- **Primary** ("Confirm"): blue gradient with a bright top edge and a neutral dark drop shadow, Blue Ink label at 700. One per card at most.
- **Secondary** ("False Alarm", "Close Alert"): Fill surface with a faint top highlight, white label.
- **Link** ("Undo", "Start Over", "Reopen"): text only in Wash Text, 44px tall hit area, left-aligned.
- **Round** (collapse a sheet): 44px Fill circle with a chevron.
- **States:** hover brightens by 14%; press scales to 0.97; both ease over 0.18s on `cubic-bezier(.16,1,.3,1)`. Focus is a 2px Signal Blue outline offset 2px (inset on rows and grouped controls). Disabled controls dim their ink to grey and show `not-allowed`.

### Status Pills and Tags
- **Pill:** 12px/700, padding 4px 10px. To Review = yellow with dark ink; Confirmed = red with white; Closed = green on a 16% green wash; False Alarm = neutral Fill.
- **Tag:** 11px/700, +0.04em, padding 2px 7px, neutral Fill. Only two exist: `SIM` and `DEMO`.
- **Badge:** 20px yellow count on the collapsed Alerts button and the Alerts tab; hidden at zero.

### Alert Card
A well (20px radius, 14px padding, 12px gaps). Top to bottom: a full-width header button (38px status icon tile, name + `#id` + optional `SIM` tag, status pill, a metadata line with drone, person and time); four value tiles (confidence, distance from the drone, bearing, position source with coordinates); one sentence saying what the position is and is not; then the actions for the current state.
- **To Review:** Confirm (primary) and False Alarm, side by side.
- **Confirmed:** two intervention steps, "Mark Help Called" and "Send Kit Drone", each a 56px blue-wash button with an icon, a title and a helper line (the kit step names the proposed drone and its estimated time). A pressed step turns into a green "done" block with a check ("Help Called, marked at ..."; "Kit Drone Sent" with `DEMO` and "Recorded here only. The drone is not commanded yet."). When no live drone has a position, or the alert has none, the kit step is a grey non-interactive block that says why. Footer: a link (Undo, or Start Over once something is recorded) and "Close Alert".
- **Closed:** the recorded steps, or "Closed without a recorded intervention.", and a Reopen link.
- **False Alarm:** an Undo link.
- **Selected:** a 2px Signal Blue ring; pressing the header flies the map to the alert. An alert with no position stays in the list and says it has no pin.

### Earlier Rows
Closed and dismissed alerts that are not selected collapse into one grouped well under an "Earlier" heading: 64px rows with a 34px icon tile (green check for closed, grey kind icon for a false alarm), name, a one-line summary of what was recorded, and a chevron. Selecting a row expands it back into a card.

### Drone Row
Rows in one grouped well in the Fleet sheet: a 34px blue number disc, "Drone N" with optional `SIM`, and a segmented metadata line (battery icon and percent, then one state). States: **Live**; **Low battery** in yellow under 25%; **No position**; **Kit for #N** with `DEMO` while it is recorded on a confirmed alert; **No signal** in Soft Red with "last heard ... ago" and a grey disc after 6 seconds of silence. Selected rows get a 16% blue fill and a blue check. Segments wrap as whole units and their divider hides at the start of a line.

### Stat Header
Three figures in the Alerts header separated by 1px rules: alerts to review, drones live out of known, time of last update. Value 19px/600 with a unit suffix, caption 13px in Secondary Text. If the station stops answering, the time turns Soft Red.

### Empty States
A centred well with a 44px neutral icon disc, a 17px heading and one 14px sentence (max 34ch). "No Alerts" when drones are live; "No Drones Live" when none are, because the station will not imply the course is clear when it cannot hear anything. When alerts exist but none is open, a single row with a green check says "Nothing is waiting for a decision." The Fleet sheet's empty state is left-aligned: "Waiting for the First Drone".

### Notices
Panel-glass banners at the top-left of the stage (18px radius, max 440px): an icon, a 15px/600 title, a 13px line. Used for "Station Not Responding", "Loading the Map", "Showing the Flat Map" and "Map Unavailable". They state what still works.

### Alert Notice
A new alert announces itself only while the Alerts sheet is collapsed (wide) or another tab is open (narrow), and only for alerts that arrive after the page or app has loaded. A panel-glass card (26px radius, 12px padding, up to 344px wide) sits to the left of the bell and grows out of it: a header button (38px yellow icon tile, name + `#id` + optional `SIM`, a metadata line with drone, person and time, a chevron) that opens the Alerts sheet on that alert and flies the map to it; one 13px facts line (confidence, distance, "no position" when it has none); then Confirm (primary) and False Alarm, the same two decisions as the Alert Card. Several new alerts show one at a time, oldest first, with "N more new alerts" under the buttons. After 12 seconds it folds back into the bell; the alert stays To Review and the bell keeps its yellow count. Narrow layouts have no bell at the top, so there the card grows from its own top-right corner.

### Video Tile
One feed only. **Live:** a 4:3 tile on a near-black backing with a 1px light edge, a small blurred "DRONE CAMERA" chip top-left and a 44px glass resize button bottom-right; width animates over 0.32s. **None:** a panel-glass note, "No Video Feed", with the `--video` hint in mono. **Unreachable:** the tile keeps its shape, hides the image and controls, and shows "Video Feed Not Reachable" with a retry every 5 seconds.

### Map Markers and Chips
- **Drone:** 34px blue disc with its number, white 3px ring; grey with a dashed ring when lost. Label chip below: `SIM`, "No signal".
- **Alert:** same disc with a `!` or `x` icon. To review: yellow, yellow halo, a ping ring every 1.9s. Confirmed: red with a red halo. Closed or dismissed: 28px grey. Chip: `#id`, plus `SIM`.
- **Selected:** scales to 1.1 with a dark ring and a blue ring.
- **POI labels:** a small white dot (square with a green edge for an access point) and a dark pill label that flips side or hides rather than cover a marker.
- **Kit line and chip:** a dotted light-blue line on a dark casing that draws from the drone to the alert over 0.9s, with a chip ("Kit drone, 1 MIN away", `DEMO`) placed on a free point of the line or hidden if there is none.
- Labels never sit on top of another marker; the selected marker keeps its label.

### Map Controls and Style Menu
A centred column of 48px control-glass circles: a two-button group (map style on top, "3D" below, divided by a hairline), "Show the whole route", and MapLibre's compass restyled to match. The 3D label is light grey when off and pale blue when on. The style button opens a panel-glass menu to its left (Terrain / Satellite / Map), 44px items, the checked one filled blue at 32% with a check; it closes on outside click or Escape and returns focus.

### Scale and Attribution
Bottom-left of the stage, on near-opaque dark backings rather than glass. The attribution opens expanded and collapses to its "i" button 8 seconds after the map loads (or on the first drag), unless hovered or focused. Map sources keep their attribution.

### Tab Bar (narrow only)
A control-glass capsule, three 104 x 56px tabs with an icon over a 12px label. The selected tab sits under a brighter glass lens that slides between positions over 0.42s on the standard ease, with no overshoot. Labels go from 80% to full white. The Alerts tab carries the yellow badge.

### Motion
Short and functional. Every interface transition uses one curve, `cubic-bezier(.16,1,.3,1)` (`--ease`), at 0.18 to 0.42s; the tab lens is the longest. Nothing bounces or overshoots. The alert notice is the one shape that grows from a point: it scales out of the bell on a critically damped spring (about 0.45s, soft start, no overshoot; written as `linear()` in CSS and as the same spring natively), its text fades in once the shape is half open, and it folds back in 0.24s on an ease-in; the bell pulses once to 1.16. When one alert replaces another in the notice, only the text cross-fades. Camera moves take 600ms (800ms to fit the route, 450ms after a sheet opens or collapses) and happen only on an operator action or while the operator has not yet moved the map; data updates never move the camera. Sheets collapse and reopen without animation. Under `prefers-reduced-motion: reduce` a global rule removes every CSS animation and transition (the review ping included), the kit line appears fully drawn, list scrolling is instant, and camera moves jump to their target instead of easing. The script follows the setting live, not only at load.

## Do's and Don'ts

### Do:
- **Do** keep the map full-bleed and let panels float on it; fit and centre against the free stage area.
- **Do** build new surfaces from the two glass weights and the `--lg-*` tokens, with the 1px rim and the specular `::after` ring.
- **Do** group content inside a sheet as darker wells (`card`), with value tiles one step lighter (`tile`).
- **Do** keep every text colour at or above 4.5:1 on its glass over the "Map" basemap.
- **Do** write values as number + 11px bold uppercase unit, with tabular numerals.
- **Do** make every target at least 44px and keep `touch-action: manipulation`.
- **Do** label buttons in Title Case with the operator's action ("Mark Help Called", "Send Kit Drone", "Close Alert") and say plainly what was only recorded ("Recorded here only. The drone is not commanded yet.").
- **Do** tag simulated data `SIM` and the kit dispatch `DEMO` wherever they appear.
- **Do** keep the Python source ASCII-only (escape non-ASCII characters) and everything inline in the one `PAGE` string.

### Don't:
- **Don't** use blue for anything that is neither an action nor a selection, and don't add a second accent.
- **Don't** use yellow, red or green for decoration, emphasis or branding.
- **Don't** thin the glass, lighten the tint or drop the brightness filter to show more terrain.
- **Don't** stack glass on glass inside a sheet, or give wells a ring or a drop shadow.
- **Don't** put the map in a box, add a header bar, or split the screen into dashboard columns.
- **Don't** load web fonts, icon fonts, images or any asset beyond MapLibre and the map tiles.
- **Don't** use bounce, spring or overshoot easing, or a coloured glow under a button.
- **Don't** attempt SVG refraction on the backdrop; it does not work in Safari.
- **Don't** word a control as if the station acted ("Help Called" before the operator marks it, "Drone Dispatched" for a record).
- **Don't** show a pin, a value or an "all clear" the station has no data for.
- **Don't** move the camera when data updates.
