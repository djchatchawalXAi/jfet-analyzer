# jfet-analyzer — ENG29 2121 Lab 05

N-channel JFET transfer-characteristic and DC self-bias analyzer using the Shockley model. The project is a small Python command-line tool built for Lab 05, with fixed units, model-validity checks, unit tests, and a themed matplotlib plot.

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

All valid runs save a high-DPI PNG to `outputs/transfer_curve.png` and open a separate matplotlib window via `plt.show()`.

## Units

| Quantity | Unit |
|---|---|
| `IDSS`, `ID`, `IDQ` | mA |
| `VP`, `VGS`, `VGSQ`, `VDD`, `VDSQ`, saturation limit | V |
| `RD`, `RS` | kOhm |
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
python -m unittest discover -s tests -v
```

Current result: **51 tests passed, OK**. Tests cover the transfer model, sweep rules, optional single test point, self-bias solver, physical root selection, saturation tolerance, validation errors, CLI output, TTY ANSI styling, matplotlib theme/overlay, and PNG saving.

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
│   └── transfer.py       # Shockley transfer model + automatic VP-to-0 V sweep
├── src/
│   ├── __init__.py
│   └── self_bias.py      # DC self-bias Q-point solver, root bounds, saturation check
├── tests/
│   ├── test_transfer.py
│   ├── test_plot.py
│   ├── test_self_bias.py
│   └── test_cli.py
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

- Assumes the ideal Shockley saturation model; does not model the triode/ohmic region when saturation fails.
- Ignores channel-length modulation, temperature effects, gate leakage, device tolerances, and parasitic capacitances.
- No web UI, ngspice, Playwright, separate GUI application, MOSFET/P-channel/BJT models, AC/small-signal analysis, curve fitting, or unit-suffix parsing.
- Only `matplotlib` is used for plotting; the PNG is saved before `plt.show()`.

## Submission Note

Before submission, review `docs/ideas.md`: the `Before AI` section is a draft starting point and should be personalized in your own words. No commit or push has been made yet.
