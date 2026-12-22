# jfet-analyzer — ENG29 2121 Lab 05 & Lab 06

N-channel JFET transfer-characteristic and DC self-bias analyzer using the Shockley model, extended with the **Lab 06 FET Bias & Q-Point Analyzer** covering EE01–EE09 (JFET, d-MOSFET, e-MOSFET; fixed, self, voltage-divider, and drain-to-gate feedback bias). The project includes a Python command-line tool, a standard-library Lab 05/Lab 06 web interface, fixed units, model-validity checks, inline SVG plots/schematics, optional ngspice comparison, and unit/web tests.

## Overview

`jfet-analyzer` performs two linked calculations:

1. **Transfer characteristic**
   - Prompts for `IDSS (mA)`, `VP (V)`, and an optional single test point `VGS (V)`.
   - Pressing Enter at the `VGS` prompt skips the single test point and runs the full sweep.
   - Automatically sweeps `VGS` from `VP` to `0 V` inclusive in `0.1 V` steps.
   - Applies the Lab 05 rules:
     - `VGS <= VP`: `ID = 0 mA` (`CUTOFF`)
     - `VP < VGS <= 0 V`: `ID = IDSS * (1 - VGS / VP)^2` (`SHOCKLEY`)
     - `VGS > 0 V`: rejected as outside the N-channel JFET Lab 05 model scope
2. **DC self-bias Q-point** (`src/self_bias.py`)
   - Prompts for `VDD (V)`, `RD (kOhm)`, and `RS (kOhm)`.
   - Uses `VG = 0 V` and `IG = 0`, so `VGS = -ID * RS`.
   - Solves the coupled Shockley/self-bias equation for the physical root inside `VP <= VGS <= 0 V`.
   - Computes `IDQ (mA)`, `VGSQ (V)`, and `VDSQ = VDD - IDQ * (RD + RS)`.
   - Checks saturation: `VDSQ >= VGSQ - VP` (with `EPS = 1e-9` boundary tolerance).
   - Reports `SATURATED` or `SATURATION_WARNING`; a failed saturation check is clearly labelled as a trial result and **not** a valid saturated Q-point.

All valid CLI runs save a high-DPI PNG to `outputs/transfer_curve.png` and open a separate matplotlib window via `plt.show()`. The Lab 05 web interface exposes the same transfer model and DC self-bias solver with an HTML form and JSON API.

## Quick Start — Local Web App

From the project root (`jfet-analyzer`):

```powershell
python -m jfet_analyzer.web --host 127.0.0.1 --port 8000
```

Then open these exact URLs:

- Lab 5 default (`/`): `http://127.0.0.1:8000/`
- Lab 6 FET Bias & Q-Point (`/?mode=lab6`): `http://127.0.0.1:8000/?mode=lab6`
- Lab 6 path alias: `http://127.0.0.1:8000/lab6`

Lab 06 exposes **EE01–EE09** presets across N-channel **JFET, d-MOSFET, and e-MOSFET** devices (fixed, self-bias, voltage-divider, and drain-to-gate feedback bias). The ngspice comparison is optional: if `ngspice` is not on `PATH` (or `NGSPICE_PATH` is not set), the analytical solver remains authoritative and the UI shows the `Analytical fallback · ngspice unavailable` badge.

Run the automated tests from the project root:

```powershell
python -m unittest discover -s tests
```

## Lab 5 Web App

The web baseline uses only the Python standard library (`wsgiref`/`http.server`) and calls the existing `jfet_analyzer.transfer` and `src.self_bias` modules directly. It does not modify or depend on the matplotlib CLI, and it does not cache or persist results.

Start the local server from the project root with `python -m jfet_analyzer.web --host 127.0.0.1 --port 8000`, then open `http://127.0.0.1:8000/` in a browser and enter fixed-unit values:

- `IDSS (mA)`, `VP = VGS(off) (V)`, optional `VGS (V)` test point
- `VDD (V)`, `RD (kΩ)`, `RS (kΩ)`

Each analysis returns the Shockley transfer curve, optional single-point result, DC self-bias Q-point (`IDQ (mA)`, `VGSQ (V)`, `VDSQ (V)`), saturation status (`SATURATED` or `SATURATION_WARNING`), an inline SVG plot drawn from the solver output, and a Q-point/load-line summary. Invalid inputs such as `VGS > 0`, `VP >= 0`, `IDSS <= 0`, negative `VDD`, `RD`, or `RS` return HTTP `400` with a clear error and no result.

### Lab 06 Web App — FET Bias & Q-Point Analyzer (EE01–EE09)

Use the mode switcher in the header, or open `http://127.0.0.1:8000/?mode=lab6` (alias `/lab6`). The Lab 05 baseline remains the default at `/`, and its existing `/analyze` and `/api/analyze` behavior is unchanged.

Lab 06 features:

- **Nine cases with reference presets:** EE01 JFET Fixed, EE02 JFET Self-Bias, EE03 JFET Voltage-Divider, EE04 d-MOSFET Fixed, EE05 d-MOSFET Self-Bias, EE06 d-MOSFET Voltage-Divider, EE07 e-MOSFET Fixed, EE08 e-MOSFET Voltage-Divider, EE09 e-MOSFET Drain-to-Gate Feedback. EE01 and EE05 have sensible documented defaults; the other cases use the Lab 06 reference inputs.
- **Live solver (ER-01):** each submit recomputes `IDQ`, `VGSQ`, `VDSQ`, node voltages `VG`, `VS`, `VD`, and the operating region from the current topology-relevant inputs. Non-applicable fields are not shown or used; nothing is cached.
- **Physical roots and model guard (ER-02):** nonlinear self-bias/divider/feedback equations use bracketed bisection over the valid VGS range. `MODEL_VALID` is reported only for a conducting physical root that passes saturation (`VDS >= VGS - VP` for JFET/d-MOSFET, `VDS >= VGS - VT` for e-MOSFET). Cutoff, missing physical roots, and low-`VDD` saturation failures report `CUTOFF`, `NO_PHYSICAL_ROOT`, or `SATURATION_WARNING` with `model_valid = false`.
- **Topology-specific forms:** JFET requires `VGS <= 0 V`; d-MOSFET accepts negative, zero, or positive gate bias; e-MOSFET reports `CUTOFF` when `VGS <= VT`. EE09 accepts and reports `RG`, using the ideal-gate result `VG ≈ VD`.
- **Two separate plots:** Plot A shows the device transfer characteristic intersecting the circuit bias line at Q `(VGSQ, IDQ)`. Plot B shows the DC drain load line on explicitly separate `VDS (V)`–`ID (mA)` axes at Q `(VDSQ, IDQ)`.
- **Device-accurate inline SVG schematics:** distinct JFET, d-MOSFET (solid channel), and e-MOSFET (broken channel) symbols, insulated gates and body arrows for MOSFETs, and correct fixed/self/divider/feedback wiring.
- **Equations, node checks, and learning Q&A:** numeric equation breakdown, unit badges, physical-root/region checks, and a collapsible Section 10 Q&A panel in Thai and English.
- **Optional ngspice bridge:** generates a DC operating-point netlist and compares it when `ngspice` is on `PATH` (or `NGSPICE_PATH` points to it). If unavailable, fails, or times out, the analytical solver remains authoritative and the UI shows an `Analytical fallback · ngspice unavailable` badge without crashing.

Lab 06 API example (`POST /api/lab6/analyze`; `POST /api/analyze` also dispatches here when `mode=lab6` or a Lab 06 case key such as `case_id`/`topology` is present):

```json
{
  "mode": "lab6",
  "case_id": "EE02",
  "idss_ma": 8,
  "vp_v": -4,
  "vdd_v": 15,
  "rd_kohm": 2,
  "rs_kohm": 1
}
```

### Web Routes

| Method | Route | Purpose |
|---|---|---|
| `GET` | `/` | Lab 05 HTML input form (default); `?mode=lab6` opens Lab 06 |
| `GET` | `/lab6` | Lab 06 index alias (`?case=EE01`…`EE09` selects a preset) |
| `POST` | `/analyze` | HTML results page from form-encoded (or JSON) inputs; `mode=lab6` or Lab 06 keys select Lab 06 |
| `POST` | `/lab6/analyze` | Lab 06 HTML results alias |
| `POST` | `/api/analyze` | JSON analysis result or JSON error; dispatches to Lab 06 by mode/case keys |
| `POST` | `/api/lab6/analyze` | Lab 06 JSON result (Q-point, nodes, equations, physical-root/status, ngspice comparison) |
| `GET` | `/api/lab6/presets` | JSON metadata and presets for EE01–EE09 |
| `GET` | `/api/health` | JSON health check (Lab 05 fields plus Lab 06 mode list and ngspice status) |

JSON example (`POST /api/analyze`):

```json
{
  "idss_ma": 8,
  "vp_v": -4,
  "vgs_v": -2,
  "vdd_v": 15,
  "rd_kohm": 2,
  "rs_kohm": 1
}
```

The JSON response includes `inputs`, `transfer` (all 41 sweep points), `test_point`, `self_bias`, and `load_line`. Responses include `Cache-Control: no-store` so repeated analyses always reflect the current inputs.

## Units

| Quantity | Unit |
|---|---|
| `IDSS`, `ID`, `IDQ` | mA |
| `VP`, `VT`, `VGS`, `VGSQ`, `VG`, `VS`, `VD`, `VDD`, `VDSQ`, saturation limit | V |
| `RD`, `RS`, `R1`, `R2`, `RG` | kΩ (kOhm) |
| e-MOSFET `K` | mA/V² |
| Automatic sweep step | 0.1 V |

Voltage drops use the consistent identity `mA * kOhm = V`.

## SUT Fantasy / Arcane Theme

The plot uses a Fantasy/Arcane-inspired theme based on Suranaree University of Technology (SUT) colors, while keeping all engineering labels and units readable:

- Deep midnight-arcane backgrounds: figure `#120F1D`, axes `#1B162B`.
- Main Shockley curve in **SUT Orange `#F26522`** with layered translucent SUT Orange and SUT Gold glow lines.
- Translucent **SUT Gold `#FDB913` / `#FFE082`** fill under the curve.
- Data markers in `#FFD166` with `#F26522` edges.
- Optional single `VGS` point as a glowing beacon (`#FFF3B0` core, SUT Orange/Gold halo) with a styled callout box.
- Self-bias overlay: dashed SUT Gold line `VGS = -ID * RS` and a Q-point diamond beacon/callout (orange-bordered warning callout when saturation fails).
- Axes remain clearly labelled `VGS (V)` and `ID (mA)`; title, ticks, spines, dotted gridlines, and legend use warm gold/cream with SUT Orange accents.
- CLI output uses matching ANSI truecolor styling when attached to a terminal and stays plain when piped or redirected.

## Requirements and Installation

- Python 3.10+ (tested with Python 3.15.2 on Windows)
- `matplotlib` (tested with 3.11.2); no other third-party packages are required

```powershell
python -m pip install matplotlib
```

## Run

From the project root (`jfet-analyzer`):

```powershell
python -m jfet_analyzer
```

### Prompt Order and Sample Inputs

```text
IDSS (mA): 8
VP (V): -4
VGS (V) [optional single test point; press Enter to skip]: -2
VDD (V): 15
RD (kOhm): 2
RS (kOhm): 1
```

Press Enter at the optional `VGS` prompt to skip the single test point. A graphical matplotlib window opens; close it to finish. The PNG is saved before the window opens.

### Sample Observed Output — Valid Saturated Q-Point

Using `IDSS = 8 mA`, `VP = -4 V`, optional `VGS` blank, `VDD = 15 V`, `RD = 2 kOhm`, `RS = 1 kOhm`:

```text
================================================================================
  SUT ARCANE JFET ANALYZER  |  N-Channel JFET Transfer + Self-Bias - Lab 05
================================================================================
Transfer Characteristic + DC Self-Bias Q-Point (Shockley model)

Inputs:
  IDSS = 8.000 mA
  VP = -4.000 V
  VGS sweep: -4.000 V to 0.000 V (auto, step = 0.100 V, 41 points)
  Single VGS test point: skipped (full sweep only)
  VDD = 15.000 V
  RD = 2.000 kOhm
  RS = 1.000 kOhm

Self-Bias Q-Point (Gate grounded: VG = 0 V, IG = 0):
  IDQ = 2.000 mA
  VGSQ = -2.000 V
  VDSQ = 9.000 V
  Saturation limit VGSQ - VP = 2.000 V
  Saturation check: VDSQ = 9.000 V >= VGSQ - VP = 2.000 V
  Status: SATURATED

Plot saved to: outputs\transfer_curve.png
Opening matplotlib plot window (close the window to finish)...
```

The CLI also prints the full 41-row transfer table before the self-bias section; for `IDSS = 8 mA`, `VP = -4 V` the key rows are:

```text
    -4.000       0.000  CUTOFF
    -2.000       2.000  SHOCKLEY
     0.000       8.000  SHOCKLEY
```

### Sample Observed Output — Low `VDD` Saturation Warning

Using the same values but `VDD = 6 V`:

```text
Self-Bias Q-Point (Gate grounded: VG = 0 V, IG = 0):
  IDQ = 2.000 mA
  VGSQ = -2.000 V
  VDSQ = 0.000 V
  Saturation limit VGSQ - VP = 2.000 V
  Saturation check: VDSQ = 0.000 V < VGSQ - VP = 2.000 V
  Status: SATURATION_WARNING
  WARNING: Saturation condition not met: VDSQ = 0.000 V < VGSQ - VP = 2.000 V. The Shockley saturation model is not verified at this operating point; these trial values are not a valid saturated Q-point.
```

Invalid inputs such as `VP = +4 V`, `IDSS <= 0`, `VGS = +1 V`, `VDD < 0`, `RD < 0`, or `RS < 0` exit with status `2`, print a clear error to stderr, and do not save a plot.

## Tests

```powershell
python -m unittest discover -s tests
```

Current result: **128 tests passed, OK**. Tests cover the transfer model, sweep rules, optional single test point, self-bias solver, physical root selection, saturation tolerance, validation errors, CLI output, TTY ANSI styling, matplotlib theme/overlay, PNG saving, the Lab 05 web backend/routes (HTML form, JSON API, error handling, SVG rendering, no-cache/no-stale-result behavior, and a live local server request), all Lab 06 EE01–EE09 solvers and guardrails (ER-01/ER-02, cutoff, no-physical-root, low-`VDD` saturation warnings, feedback bias), the Lab 06 web UI/API (mode switching, presets, forms, SVG plots/schematics, bilingual Q&A, error handling), and the ngspice bridge (netlist generation, parsing, comparison, fallback/error paths).

## Repository Structure

```text
jfet-analyzer/
├── README.md
├── .gitignore
├── docs/
│   ├── ideas.md          # Step 1–2 problem framing + AI review decisions
│   ├── design.md         # Step 3–4 design, requirements, architecture, approval
│   └── validation.md     # Step 7 J1–J6 validation results + manual calculations
├── jfet_analyzer/
│   ├── __init__.py
│   ├── __main__.py       # python -m jfet_analyzer entry point
│   ├── cli.py            # 6 prompts, themed terminal output, workflow orchestration
│   ├── plot.py           # SUT-themed matplotlib transfer + self-bias overlay
│   ├── transfer.py       # Shockley transfer model + automatic VP-to-0 V sweep
│   ├── lab06_solver.py   # Lab 06 EE01–EE09 solver: JFET/d-MOSFET/e-MOSFET, physical roots, statuses
│   ├── lab06_web.py      # Lab 06 views: forms, results, SVG plots/schematics, Thai/English Q&A
│   ├── spice_bridge.py   # Optional ngspice availability, netlist, comparison, safe fallback
│   └── web.py            # Lab 05/Lab 06 WSGI app: mode switcher, routes, HTML/SVG, JSON API
├── src/
│   ├── __init__.py
│   └── self_bias.py      # DC self-bias Q-point solver, root bounds, saturation check
├── tests/
│   ├── test_transfer.py
│   ├── test_plot.py
│   ├── test_self_bias.py
│   ├── test_cli.py
│   ├── test_web.py       # Lab 05 web backend/route tests
│   ├── test_lab06_solver.py
│   ├── test_lab06_web.py
│   └── test_spice_bridge.py
└── outputs/
    ├── transfer_curve.png              # latest saved plot (J5 warning styling)
    ├── transfer_curve_vdd15.png        # saved saturated Q-point snapshot
    └── transfer_curve_vdd6_warning.png # saved saturation-warning snapshot
```

## Validation

See [`docs/validation.md`](docs/validation.md) for the recorded J1–J6 runs, actual observed outputs, pass/fail table, full manual calculations for J3 and J4, and the quadratic-root selection explanation.

Summary:

| Case | Result |
|---|---|
| J1 `VGS = 0 V` | `ID = 8.000 mA`, `SHOCKLEY` — PASS |
| J2 `VGS = -4 V` | `ID = 0.000 mA`, `CUTOFF` — PASS |
| J3 `VGS = -2 V` | `ID = 2.000 mA`, `SHOCKLEY` — PASS |
| J4 `VDD = 15 V` | `IDQ = 2.000 mA`, `VGSQ = -2.000 V`, `VDSQ = 9.000 V`, `SATURATED` — PASS |
| J5 `VDD = 6 V` | `VDSQ = 0.000 V < 2.000 V`, `SATURATION_WARNING` — PASS |
| J6 invalid `VP = +4 V` / `VGS = +1 V` | Exit `2`, clear model-scope errors — PASS |

## Limitations / Out of Scope

- Assumes ideal Shockley/square-law saturation models; when saturation fails, Lab 06 reports `SATURATION_WARNING` rather than solving a triode/ohmic model.
- Ignores channel-length modulation, temperature effects, gate leakage, body effect, device tolerances, and parasitic capacitances.
- Lab 06 covers N-channel JFET, d-MOSFET, and e-MOSFET DC bias only (EE01–EE09). No P-channel/BJT models, AC/small-signal analysis, curve fitting, Playwright, or separate GUI application.
- ngspice comparison is optional and read-only; the standard-library analytical solver remains the source of truth. Without ngspice installed, the netlist is still generated and an explicit analytical-fallback badge is shown.
- Only `matplotlib` is required for the CLI plot; the PNG is saved before `plt.show()`. Both web labs use inline SVG rendered from solver output and the standard-library WSGI server.

## Submission Commit

- Remote: `origin` — `https://github.com/djchatchawalXAi/jfet-analyzer.git`
- Branch: `main`
- Pushed Commit SHA: `PUSHED_COMMIT_SHA`

## Submission Note

Before submission, review `docs/ideas.md`: the `Before AI` section is a draft starting point and should be personalized in your own words. The Lab 06 implementation has been committed and pushed to `origin main`; replace the `PUSHED_COMMIT_SHA` placeholder above with the final `git rev-parse HEAD` value.
