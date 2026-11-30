# F450 model estimate — 2026-11-30

This is a manual physics learning model. The user confirmed 2212 920KV motors, 1045 props, a Gens Ace G-Tech Soaring 3S 2200mAh battery, and a MicoAir H743 V2 + 55A AM32 stack. Four printed arms use the supplied `F450 F550 Arm v2 - A1 Mini.3mf`; other frame parts are standard F450 parts. GPS/Wi-Fi modules, spares, charger and other bench equipment are not included in the installed mass estimate.

## Mass estimate

Use **0.80 kg** as a rounded initial simulation mass. The present plausible working interval is approximately **0.70–0.90 kg**, not a measured confidence interval. The component central estimates sum to about 0.77 kg. Actual centre plates, motor brand, wiring and print settings are still uncertain. Weighing the assembled aircraft with its battery will replace this estimate.

| Installed component | Central estimate | Basis |
|---|---:|---|
| Four printed arms | 172 g | About 43.0 g each from re-slicing the supplied project and excluding supports/priming |
| Centre plates / power board | 80 g | Estimate; exact plate set not weighed |
| Four motors | 220 g | 55 g each assumed; comparable manufacturer's motor is 52 g, actual brand unspecified |
| Four installed propellers | 36 g | 9 g each assumed; do not count the spare pairs in the purchase sheet |
| Battery | 174 g | Exact product's manufacturer specification [1] |
| Flight controller + ESC | 30 g | FC specified as 10 g [2]; 20 g ESC allowance is an estimate |
| Screws, wiring, connectors, strap, mounts | 60 g | Estimate, without double-counting motor/battery attached wires |
| Total before rounding | 772 g | Component estimate, not a scale measurement |

### Printed arms

The supplied project has one arm, a PLA profile with density 1.26 g/cm³, six walls, 50% sparse infill and 0.2 mm layers. Bambu Studio 2.9.2.62 re-sliced a **copy**, retaining the supplied profile. Total filament was 48.75 g including supports. Positive deposition moves grouped by G-code feature give approximately 43.02 g for the object and 5.65 g for support/interface, plus 0.07 g custom priming. This is a slicer estimate; the actual print's settings/material may differ.

The mesh's solid enclosed volume is about 36.87 cm³ (46.46 g if filled completely with this PLA). A 50% infill setting does not make the entire part half its solid weight: the six walls and solid skins dominate this thin, ribbed arm.

Re-slice output, per-feature calculation and mesh inspection live in ignored `artifacts/hardware/`. `Models/PrintedArm.obj` is derived from the user-supplied mesh. Its motor-mount anchor was inferred from the geometry. The 3MF has no populated designer/license fields; preserve its provenance when deciding how to distribute that mesh. No original 3MF or private spreadsheet has been copied into the repository.

## Geometry and thrust

**1045 = 10-inch diameter × 4.5-inch pitch**, or 254 mm diameter and 114.3 mm nominal pitch. Pitch is an idealized advance per revolution, not blade width or an actual climb rate. Blade visuals are simple envelopes; the force model uses a motor/propeller reference table.

The model assumes a **450 mm opposite-motor centre distance**, consistent with the standard F450 [3]. Each motor lies 225 mm from the body centre. In an X layout, its X/Z offsets are ±159.1 mm. Adjacent motor separation is about 318.2 mm, leaving about 64.2 mm between non-overlapping 254 mm propeller discs. The actual assembled dimension is still worth measuring.

The HAWK'S WORK A2212 manual [4] publishes this **comparable** 920KV motor / 1045 prop / 11.1 V table. The user's exact motor brand is not identified; matching size and KV does not establish matching performance.

| Published throttle | Thrust per motor | Converted force |
|---:|---:|---:|
| 50% | 210 gram-force | 2.059 N |
| 75% | 420 gram-force | 4.119 N |
| 100% | 680 gram-force | 6.669 N |

Conversion: 1 gram-force = 0.00980665 N. The simulation interpolates linearly between these three points; below 50%, it uses an explicitly assumed quadratic curve through zero. It models a nominal 11.1 V supply, not battery sag, voltage-dependent RPM, ground effect or prop wash.

At 0.80 kg and gravity 9.81 m/s², weight is **7.848 N**, requiring **1.962 N per motor** to balance while level. That corresponds to about 48.8% command in this provisional model. This number is not a calibrated hardware throttle or a prediction of real flight performance.

## Implemented and assumed physics

- One Rigidbody, four separate forces at motor positions, and alternating yaw reaction torques.
- Body axes: +X right, +Y up, +Z forward. Motor order: FL, FR, BR, BL; these are simulation labels, not flight-controller wiring instructions.
- Local centre of mass `(0, -0.005, 0)` m and principal inertia `(0.010, 0.019, 0.010)` kg·m² are provisional symmetric estimates. Visual mesh complexity is not a measured mass distribution.
- First-order thrust response: 0.08 s time constant, unmeasured.
- Reaction-torque/thrust ratio: 0.01 m, unmeasured. Alternating signs cancel at equal thrust.
- Linear drag 0.08 N/(m/s), angular drag 0.002 Nm/(rad/s), unmeasured. Built-in Rigidbody damping is zero to avoid double application.
- Quadratic air resistance [6] applied at the centre of mass, using air-relative velocity and the body-axis approximation `F_i = -0.5 * rho * CdA_i * v_i * abs(v_i)`. Nominal density is 1.225 kg/m³; effective `CdA` values are `(0.035, 0.080, 0.035)` m² for body X/Y/Z. These are provisional tuning estimates, not measured coefficients or the propeller swept-disc area. The small linear term remains in addition to this quadratic term. Both use wind-relative velocity; wind defaults to zero.
- Simple compound collision shapes. Propeller rotation is illustrative, not calibrated RPM. The printed structure is treated as rigid.
- The MicoAir stack is represented as mass/geometry only; no ArduPilot/PX4 inner control loop or sensor estimator is simulated.

These uncertainties must be addressed before sim-to-real claims. A successful physics sanity check establishes implementation consistency, not agreement with the real aircraft.

### Air-resistance correction after the manual experiment

The user reported reaching 100 m/s. The previous linear-only model allowed a theoretical level full-thrust climb near 235 m/s, exposing a missing aerodynamic term. With the new default estimates, the level full-thrust equilibrium solves `0.5 * rho * CdA_y * v^2 + linearDrag * v = totalThrust - weight`, giving approximately 18.8 m/s. Motors-off level free fall gives about 11.9 m/s downward. These are predictions of this simplified model, not real-aircraft maximum speeds. No velocity cap is used.

Changing attitude rotates the assumed directional drag areas. The three-axis approximation does not model blade-element aerodynamics, rotor inflow, high-speed thrust loss, ground effect, or air-density variation with altitude. The motor reference curve is static-thrust data, so this remains a near-hover learning model even though runaway acceleration is now reduced.

The Inspector exposes air density, drag areas and world-space wind on `F450Physics`; the Game panel displays airspeed. Stop Play, allow Unity to compile, then restart Play to test the update.

## Sources

1. [Gens ace manufacturer product page](https://gensace.de/collections/soaring/products/gens-ace-g-tech-soaring-2200mah-11-1v-30c-3s1p-lipo-battery-pack-with-xt60-plug): approximately 174 g and 106.5 × 35 × 21.5 mm.
2. [MicoAir743v2 manufacturer specifications](https://micoair.com/flightcontroller_micoair743v2/): 10 g for the flight controller alone; not the complete stack or packaged shipping weight.
3. [DJI Flame Wheel specifications](https://www-v1.dji.com/flame-wheel-arf/spec.html): standard F450 diagonal 450 mm. The standard frame's 282 g is not substituted for this printed-arm build.
4. [HAWK'S WORK A2212 manufacturer manual, page 1](https://m.media-amazon.com/images/I/71nvwCWKsIL.pdf): reference motor mass and thrust table, visually checked against the PDF.
5. [Bambu Studio command-line documentation](https://github.com/bambulab/BambuStudio/wiki/Command-Line-Usage): local slicing only; no printer connection or print job was started.
6. [NASA Glenn drag equation](https://www1.grc.nasa.gov/beginners-guide-to-aeronautics/drag-equation/): quadratic drag relation. This supports the equation, not the assumed F450 coefficients.
