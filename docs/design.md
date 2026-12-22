# jfet-analyzer — Design (ENG29 2121 Lab 05)

> **Status:** APPROVED BY STUDENT — Step 6 **DC self-bias Q-point solver** implemented in `src/self_bias.py` and wired into the transfer CLI and themed matplotlib plot.
>
> **Project:** `jfet-analyzer` — N-channel JFET transfer characteristic and DC self-bias analysis using the Shockley model.
>
> **Lab constraints:** one 3-hour session, Python standard library plus `matplotlib` for the graphical plot, no web frameworks, ngspice, Playwright, or separate GUI application.

![JFET Analyzer — Design & Data Contract](design_diagram.png)

*Figure 2. Design and data contract showing the entry/CLI boundary, inline validation guardrails, transfer and self-bias models, and themed plotting outputs.*

## Problem Statement

Students analysing an N-channel JFET in Lab 05 must calculate drain current from the Shockley equation, plot the transfer characteristic, and check whether the assumed saturation region is valid. Manual calculation is error-prone: units can be mixed (`mA`, `A`, `kOhm`, `Ohm`), and invalid inputs such as `VP >= 0`, `IDSS <= 0`, or `VGS > 0` can produce misleading numbers if the model limits are not enforced.

`jfet-analyzer` is a small command-line Python tool for an EE student and lab checker. For Lab 05 it prompts for `IDSS` (mA), `VP` (V), an optional single `VGS` (V) test point, and the self-bias circuit values `VDD` (V), `RD` (kOhm), and `RS` (kOhm). It automatically sweeps the transfer curve from `VP` to `0 V`, solves the DC self-bias Q-point with a saturation check, prints the results, and opens/saves the themed matplotlib plot at `outputs/transfer_curve.png`.

## Goals and Non-Goals

**Goals**

- Compute the N-channel JFET transfer characteristic over an automatic `VGS` sweep from `VP` to `0 V`.
- Optionally evaluate one user-entered `VGS` test point and highlight it on the plot.
- Solve the ideal DC self-bias circuit for the physically valid root and check saturation.
- Overlay the self-bias line and Q-point marker/callout on the themed transfer plot, clearly warning when saturation is not met.
- Keep units consistent and visible throughout.
- Reject invalid inputs outside the N-channel JFET Lab 05 model scope with clear errors.
- Show the plot in a separate matplotlib graphical window (`plt.show()`) and save it as a PNG file.
- Stay small enough to build and verify within one 3-hour lab session.

**Non-goals**

- Do not model the triode/ohmic region when saturation fails.
- Do not fit device parameters from measured data or simulate circuits.

## Functional Requirements

### FR-1 — Automatic transfer sweep and optional single test point

The system shall prompt for `IDSS` (mA), `VP` (V), and an optional single test point `VGS` (V). Pressing Enter at the `VGS` prompt shall skip the single-point query and run only the full sweep.

- The system shall **not** ask for `VGS_start`, `VGS_stop`, or `VGS_step`. It shall automatically sweep `VGS` from `VP` to `0 V` inclusive with a fixed default step of `DEFAULT_VGS_STEP = 0.1 V`.
- The sweep shall include both endpoints and produce between 2 and 1000 points; otherwise report a clear error.
- For every sweep point and any single test point, apply the Lab 05 rules in this order:
  - `VGS <= VP` (within numerical tolerance): `ID = 0 mA`, status `CUTOFF`.
  - `VP < VGS <= 0 V`: `ID = IDSS * (1 - VGS / VP)^2`, status `SHOCKLEY`.
  - `VGS > 0 V` (outside tolerance): reject with a clear message that the input is outside the N-channel JFET Lab 05 model scope.
- `IDSS <= 0` or `VP >= 0` shall be rejected with a clear message that the input is outside the N-channel JFET Lab 05 model scope.
- The transfer table shall state that `SHOCKLEY` values assume saturation and that `VDS` is not checked by this transfer-only run.

### FR-2 — DC self-bias Q-point solver (`src/self_bias.py`)

The system shall calculate the ideal DC self-bias operating point from `IDSS` (mA), `VP` (V), `VDD` (V), `RD` (kOhm), and `RS` (kOhm).

- With zero DC gate current and a grounded gate, `VG = 0 V`, `VS = ID * RS`, and `VGS = -ID * RS`.
- For `RS > 0`, solve the coupled Shockley/self-bias equations by bisection on `VGS` over `[VP, 0]`, which brackets the unique physical root; the final root is checked strictly against `VP <= VGS <= 0 V` and `0 <= ID <= IDSS`. The larger mathematical root outside the model range is not selected.
- For `RS = 0`, set `VGSQ = 0 V` and `IDQ = IDSS`.
- Calculate `VDSQ = VDD - IDQ * (RD + RS)` and the saturation limit `VGSQ - VP`.
- Check saturation with boundary tolerance: `VDSQ + EPS >= VGSQ - VP` (and `VDSQ >= -EPS`).
- Report `IDQ (mA)`, `VGSQ (V)`, `VDSQ (V)`, and either `SATURATED` or `SATURATION_WARNING`.
- If saturation fails (low `VDD`, excessive `IDQ * (RD + RS)`, or non-physical `VDSQ`), print a clear `WARNING`/model-not-verified notice and label the values as trial values, not a valid saturated Q-point.

### FR-3 — Input validation and model-scope enforcement

The system shall validate all inputs before producing any table, test-point result, or plot.

- Reject non-numeric/non-finite input and invalid inputs (`IDSS <= 0`, `VP >= 0`, `VGS > 0`, `VDD < 0`, `RD < 0`, `RS < 0`) with a specific message.
- For `IDSS <= 0`, `VP >= 0`, and `VGS > 0`, the message shall explicitly state that the input is outside the **N-channel JFET Lab 05 model scope**. `VDD < 0`, `RD < 0`, and `RS < 0` state their non-negative unit range.
- On a validation error, print the error to stderr, exit with status 2, and produce no table, single-point result, self-bias result, plot window, or PNG file.
- Apply the regime order: input validation -> cutoff (`VGS <= VP`) -> Shockley saturation range (`VP < VGS <= 0 V`) -> self-bias root/saturation check.

### FR-4 — Command-line results and themed matplotlib plot window

The system shall print the inputs, transfer table, optional single-test-point result, and self-bias Q-point result to the command line, and separately show and save a real matplotlib plot.

- The command line shall show echoed inputs with units (`IDSS`, `VP`, `VDD`, `RD`, `RS`), sweep details, the transfer table, optional single-test-point result, and the self-bias section with `IDQ (mA)`, `VGSQ (V)`, `VDSQ (V)`, saturation limit/check, status, and any warning.
- The plot shall be built with `matplotlib.pyplot` and displayed in its own graphical window via `plt.show()`.
- The plot shall have the x-axis label `VGS (V)`, the y-axis label `ID (mA)`, and a clear title naming the N-channel JFET transfer characteristic.
- The curve shall show the Shockley transfer characteristic over `VP` to `0 V`, including the cutoff point at `VGS = VP`.
- If a single `VGS` test point was entered, it shall be marked distinctly on the curve and annotated with its `VGS` and `ID` values (and units).
- When a self-bias result is present, the plot shall overlay the dashed SUT Gold self-bias line `VGS = -ID * RS` (when `RS > 0`) and a themed Q-point diamond beacon/callout with `VGSQ`, `IDQ`, `VDSQ` and status; a saturation warning uses an orange-bordered warning callout.
- The plot shall be saved as `outputs/transfer_curve.png` (creating the `outputs` directory if needed). Saving shall happen before `plt.show()` so the file exists even while the window is open.

## Non-Functional Requirements

### NFR-1 — Consistent units across the system

All inputs and outputs use fixed, explicitly labelled units: `IDSS`, `ID`, and `IDQ` in **mA**; `VP`, `VGS`, `VGSQ`, `VDD`, `VDSQ`, and the saturation limit in **V**; `RD` and `RS` in **kOhm**; the automatic sweep step is **0.1 V**. Voltage drops use `mA * kOhm = V`. The system shall not accept unit-suffixed text (for example `"10k"`), shall round only for display, not during intermediate calculations, and shall display values to 3 decimal places with units in labels/axes.

### NFR-2 — Clear errors instead of false results

Invalid or out-of-scope input shall cause a clear, specific error message and exit status 2, with no table, test-point result, self-bias result, plot window, or PNG file. In particular, `IDSS <= 0`, `VP >= 0`, and `VGS > 0` shall state that they are outside the N-channel JFET Lab 05 model scope, while `VDD < 0`, `RD < 0`, and `RS < 0` state their non-negative unit range.

### NFR-3 — Clear saturation warnings

Any failed saturation condition or failed physical Q-point assumption (`VDSQ < VGSQ - VP` or negative `VDSQ`) shall produce a visible `SATURATION_WARNING`, the actual and required voltage values with units, and a clear `WARNING` statement that the Shockley saturation model is not verified and the values are not a valid saturated Q-point. Triode modelling remains out of scope.

### NFR-4 — Simple, reproducible implementation with minimal dependencies

The implementation shall use the Python standard library plus `matplotlib` only, perform deterministic single-run calculations, keep the EE model independently testable, and stay within one 3-hour lab session. Automated tests may use a non-interactive matplotlib backend and patch `plt.show`; normal use shall open the interactive plot window.

## Input/Output Contract

### Units and numerical conventions

- **Inputs:** `IDSS` (mA), `VP` (V), optional single `VGS` (V), `VDD` (V), `RD` (kOhm), `RS` (kOhm), automatic sweep step `0.1 V`.
- **Outputs:** `ID`/`IDQ` (mA), `VGS`/`VGSQ`/`VDSQ` (V), saturation limit `VGSQ - VP` (V).
- **Internal precision:** double-precision floating point; no intermediate rounding.
- **Numerical tolerance:** `EPS = 1e-9` in the relevant native unit for boundary comparisons; it avoids floating-point flip-flop at exact boundaries and is not a model relaxation.
- **Display:** 3 decimal places with units in column headers, prompts, and plot axes. Saved plot path: `outputs/transfer_curve.png`.

### Inputs

The program is a single-run, prompt-based command-line tool. It prompts in this fixed order; each prompt shows the unit. On invalid input it prints an error and exits without re-prompting.

| Input | Unit | Valid range / rule |
|---|---|---|
| `IDSS` | mA | Finite number, `IDSS > 0`; otherwise reject as outside the N-channel JFET Lab 05 model scope |
| `VP` | V | Finite number, `VP < 0`; otherwise reject as outside the N-channel JFET Lab 05 model scope |
| `VGS` (single test point) | V | **Optional:** blank input (pressing Enter) skips it and runs the full sweep only. If entered: finite number, `VGS <= 0`; `VGS > 0` is rejected as outside the N-channel JFET Lab 05 model scope |
| `VDD` | V | Finite number, `VDD >= 0`; `VDD = 0` is allowed as a parameter but will fail saturation and trigger a warning |
| `RD` | kOhm | Finite number, `RD >= 0` |
| `RS` | kOhm | Finite number, `RS >= 0`; `RS = 0` uses the special case `IDQ = IDSS`, `VGSQ = 0 V` |

**Prompt order:** `IDSS (mA)`, `VP (V)`, optional `VGS (V)`, `VDD (V)`, `RD (kOhm)`, `RS (kOhm)`.

**Automatic sweep rule:** sweep from `VP` to `0 V` inclusive in increments of `0.1 V`, starting at `VP` and ending at `0 V`; append `0 V` if the step does not land exactly on it. A valid sweep produces **2 to 1000 points inclusive**. Example: `VP = -4 V` produces 41 points from `-4.0 V` to `0.0 V`.

`RG` is not an input because ideal DC gate current is zero, so `VG = 0 V`.

### Transfer-characteristic output contract

| Condition | `ID` value | Status | Plot behaviour |
|---|---|---|---|
| `VGS <= VP + EPS` | `0.000 mA` | `CUTOFF` | Cutoff point at `(VGS, 0)`; sweep starts at `VGS = VP` |
| `VP + EPS < VGS <= EPS` | `IDSS * (1 - VGS / VP)^2` | `SHOCKLEY` (saturation assumed; `VDS` not checked) | Plotted as the transfer curve |
| `VGS > EPS` | No value; rejected before calculation | Error: outside the N-channel JFET Lab 05 model scope | No table, test-point result, plot window, or PNG |
| `IDSS <= 0` or `VP >= 0` | No value; rejected before calculation | Error: outside the N-channel JFET Lab 05 model scope | No table, test-point result, plot window, or PNG |

Command-line output order for a successful run:
1. Echoed inputs with units (`IDSS`, `VP`, `VDD`, `RD`, `RS`) and automatic sweep details (`VP` to `0 V`, step `0.1 V`, point count).
2. Transfer-characteristic table with columns `VGS (V)`, `ID (mA)`, `Status`.
3. Optional "Single VGS test point" section when the user entered one, showing `VGS (V)`, `ID (mA)`, and status. If skipped, state that the single test point was skipped.
4. "Self-Bias Q-Point" section showing `IDQ = ... mA`, `VGSQ = ... V`, `VDSQ = ... V`, saturation limit `VGSQ - VP = ... V`, saturation comparison, `Status: SATURATED` or `Status: SATURATION_WARNING`, and, when failed, a `WARNING:` model-not-verified notice.
5. Plot save message with the output path, followed by opening the matplotlib window (`plt.show()`).

### Plot output contract

- **Library:** `matplotlib.pyplot`; no ASCII-only replacement chart.
- **Window:** a separate graphical window opened with `plt.show()`. In a normal desktop run this call blocks until the window is closed.
- **Axes:** x-axis `VGS (V)`, y-axis `ID (mA)`; visible grid and legend.
- **Title:** N-channel JFET transfer characteristic with the device values, e.g. `N-Channel JFET Transfer Characteristic (IDSS = 8.000 mA, VP = -4.000 V)`.
- **Curve:** the automatic sweep data, including cutoff at `VGS = VP` and Shockley values through `VGS = 0 V`.
- **Single test point (if entered):** a distinct highlighted marker on the curve with an annotation/legend entry showing `VGS` in V and `ID` in mA. A cutoff test point (`VGS <= VP`) is highlighted at `ID = 0 mA`.
- **Saved file:** `outputs/transfer_curve.png` (PNG, 200 dpi, `bbox_inches="tight"`); parent directory created automatically; saved before `plt.show()`.
- **SUT Fantasy / Arcane visual theme:** figure background `#120F1D`; plot background `#1B162B`; main curve in SUT Orange `#F26522` with layered translucent SUT Orange/SUT Gold glow lines; translucent SUT Gold `#FDB913` / `#FFE082` `fill_between` under the curve; markers in `#FFD166` with `#F26522` edges; optional single point as a `#FFF3B0` core with SUT Orange/Gold halo and a styled gold-bordered callout box; dashed SUT Gold self-bias line and SUT Gold/Orange Q-point diamond beacon/callout (orange-bordered warning callout when saturation fails); title, axis labels, ticks, spines, dotted gridlines, and legend in warm gold/cream with SUT Orange accents. CLI text uses matching ANSI truecolour styling when attached to a terminal and remains plain when redirected.

### Self-bias output contract (`src/self_bias.py`)

- Gate is grounded (`VG = 0 V`, `IG = 0`), so `VGS = -ID * RS` and `VS = ID * RS`.
- For `RS > 0`, solve `IDSS * (1 - VGS / VP)^2 + VGS / RS = 0` on `[VP, 0]` by bisection; the unique root is verified against `VP <= VGS <= 0 V` and `0 <= ID <= IDSS`. The non-physical larger quadratic root (`VGS < VP`) is excluded.
- For `RS = 0`: `IDQ = IDSS`, `VGSQ = 0 V`.
- Compute `VDSQ = VDD - IDQ * (RD + RS)` and saturation limit `VGSQ - VP`.
- Saturation condition: `VDSQ + EPS >= VGSQ - VP` and `VDSQ >= -EPS`.
- If saturation fails (`VDD = 6 V` example gives `VDSQ = 0.000 V < 2.000 V`): report `SATURATION_WARNING`, print the actual and required voltages, label the values as Shockley trial values that are **not a valid saturated Q-point**, state the saturation model is not verified, and do not model triode operation.
- `solve_self_bias(...)` returns a `SelfBiasResult` dataclass with inputs, `idq_ma`, `vgsq_v`, `vdsq_v`, `saturation_limit_v`, `saturation_margin_v`, `saturated`, `status`, and `warning`.

### Error, warning, and exit contract

- **Validation errors (stderr, exit status 2, no stdout table/test result/self-bias result/plot, no PNG):** non-numeric or non-finite value; `IDSS <= 0`; `VP >= 0`; single `VGS > 0`; `VDD < 0`; `RD < 0`; `RS < 0`; sweep point count outside 2–1000. Messages name the bad input, its unit, and the allowed range; `IDSS <= 0`, `VP >= 0`, and `VGS > 0` explicitly say **outside the N-channel JFET Lab 05 model scope**.
- **Saturation warning (stdout, exit status 0):** self-bias calculations complete with trial values and a clear `WARNING`; the plot uses a `SATURATION_WARNING` label and orange-bordered callout. Low `VDD` is not an input-format error.
- **Success (exit status 0):** calculation completes, transfer table + optional single-point result + self-bias Q-point are printed, plot is saved to `outputs/transfer_curve.png`, and the matplotlib window is opened/shown.
- **Unexpected error:** non-zero exit status with a concise message, no false numerical result.

## Acceptance Criteria

Transfer + self-bias examples use `IDSS = 8 mA`, `VP = -4 V`, `RD = 2 kOhm`, `RS = 1 kOhm`, and the automatic step `0.1 V` unless stated otherwise.

| ID | Given | Expected result |
|---|---|---|
| **AC-1** | Enter `IDSS = 8`, `VP = -4`, leave single `VGS` blank, then `VDD = 15 V`, `RD = 2 kOhm`, `RS = 1 kOhm` | No `VGS_start`/`VGS_stop`/`VGS_step` prompts; automatic sweep has 41 points from `-4.000 V` to `0.000 V` in `0.100 V` steps; `VGS = 0 V` gives `ID = 8.000 mA` (`SHOCKLEY`); `VGS = -4 V` gives `ID = 0.000 mA` (`CUTOFF`); `VGS = -2 V` gives `ID = 2.000 mA` (`SHOCKLEY`) |
| **AC-2** | Single `VGS = -2 V` with `IDSS = 8`, `VP = -4` | Single-point section reports `VGS = -2.000 V`, `ID = 2.000 mA`, `SHOCKLEY`; the plot highlights and annotates `(-2.000 V, 2.000 mA)` |
| **AC-3** | Single `VGS = -4 V` or `-5 V` (at or below `VP`) | Single point is allowed and reports `ID = 0.000 mA`, `CUTOFF`; highlighted at `ID = 0 mA` on the plot |
| **AC-4** | Blank single `VGS` (Enter) | Single-point section says it was skipped; transfer sweep, self-bias Q-point, and plot still run; no single-point highlight/annotation |
| **AC-5** | Invalid model-scope inputs: `IDSS = 0`, `VP = +4`, or single `VGS = +1`; invalid circuit inputs `VDD < 0`, `RD < 0`, `RS < 0` | Clear stderr error with unit/range (and outside-model-scope wording for `IDSS`/`VP`/`VGS`); exit status 2; no table, single-point result, self-bias result, plot window, or `outputs/transfer_curve.png` |
| **AC-6** | Any successful plot run | Matplotlib figure has x-axis `VGS (V)`, y-axis `ID (mA)`, N-channel JFET title, transfer curve, self-bias line/Q-point overlay, SUT theme, and a visible legend/grid; `plt.show()` is called once to open the window; `outputs/transfer_curve.png` exists and is a valid non-empty PNG |
| **AC-7** | Verification run: `IDSS = 8`, `VP = -4`, blank `VGS`, `VDD = 15 V`, `RD = 2 kOhm`, `RS = 1 kOhm` | Command exits 0; `IDQ = 2.000 mA`, `VGSQ = -2.000 V`, `VDSQ = 9.000 V`, saturation limit `2.000 V`, `Status: SATURATED`; plot saved and window opened |
| **AC-8** | Non-numeric or non-finite input | Clear error naming the input and unit, exit status 2, and no table/plot/PNG |
| **SB-1** | `IDSS = 8 mA`, `VP = -4 V`, `VDD = 15 V`, `RD = 2 kOhm`, `RS = 1 kOhm` | Quadratic roots `2 mA` and `8 mA`; physical root selected: `IDQ = 2.000 mA`, `VGSQ = -2.000 V`, `VDSQ = 9.000 V`; `VP <= VGSQ <= 0`, `VDSQ >= VGSQ - VP` (`9 >= 2`); `SATURATED` |
| **SB-2** | Same as SB-1 with `VDD = 6 V` | Trial values `IDQ = 2.000 mA`, `VGSQ = -2.000 V`, `VDSQ = 0.000 V`; `VDSQ < VGSQ - VP` (`0 < 2`); `SATURATION_WARNING`, clear `WARNING`/model-not-verified notice, values not a valid saturated Q-point, no triode result |
| **SB-3** | `VDD = 8 V` boundary (`VDSQ = 2 V = VGSQ - VP`); separately `RS = 0 kOhm`, `RD = 2 kOhm`, `VDD = 30 V`, `IDSS = 10 mA` | Boundary within `EPS` counts as `SATURATED`; `RS = 0` gives `IDQ = 10.000 mA`, `VGSQ = 0.000 V`, `VDSQ = 10.000 V`, `SATURATED`, no division by zero |

## Out of Scope

- Web frameworks, web UI, standalone desktop GUI applications, or browser automation (including Playwright).
- ngspice or any external circuit simulator.
- MOSFETs, P-channel JFETs, BJTs, or other semiconductor device models.
- AC analysis, small-signal models, gain, frequency response, impedance, or transient analysis.
- Triode/ohmic-region modelling when saturation fails.
- Plotting libraries/frameworks other than `matplotlib`; interactive plot editors; image export formats other than PNG.
- Curve fitting or extraction of `IDSS`/`VP` from measured data.
- Non-ideal effects: channel-length modulation, temperature dependence, gate leakage, device tolerances, and parasitic capacitances.
- Unit-suffix parsing (for example `"10k"`), persistence, or multi-run batch modes.

## Architecture & Data Flow

The diagram below matches the **actual modules** in this repository. `diagram-design` is not available in this environment, so the diagram uses Mermaid `flowchart LR`; the clean Mermaid source is also saved at [`docs/architecture.mmd`](architecture.mmd).

**Real module paths:** `jfet_analyzer/__main__.py`, `jfet_analyzer/cli.py`, `jfet_analyzer/transfer.py`, `jfet_analyzer/plot.py`, and `src/self_bias.py`. Validation is inline in those modules; there is no `jfet_analyzer/validation.py`, `jfet_analyzer/self_bias.py`, or `jfet_analyzer/plotting.py` in this repository. No web framework, ngspice, or Playwright is imported or used; the only third-party dependency is `matplotlib`.

```mermaid
flowchart LR
    classDef cli fill:#241B3A,stroke:#FDB913,color:#FFF8E7,stroke-width:1.5px;
    classDef model fill:#1B162B,stroke:#F26522,color:#FFF8E7,stroke-width:1.5px;
    classDef result fill:#241B3A,stroke:#FDB913,color:#FFF8E7,stroke-width:1.5px;
    classDef warning fill:#3A2419,stroke:#F26522,color:#FFF8E7,stroke-width:2px;
    classDef error fill:#3A1D1A,stroke:#F26522,color:#FFF8E7,stroke-width:2px;
    classDef output fill:#1B162B,stroke:#FFD166,color:#FFF8E7,stroke-width:2px;

    subgraph ENTRY["Entry and CLI boundary"]
        MAIN["jfet_analyzer/__main__.py<br/>python -m jfet_analyzer<br/>from .cli import main; main()"]
        CLI_IN["jfet_analyzer/cli.py: _read_number / _read_optional_number<br/>prompts: IDSS (mA), VP (V), optional VGS (V),<br/>VDD (V), RD (kOhm), RS (kOhm)"]
        CLI_FMT["jfet_analyzer/cli.py: run_transfer_cli orchestration and formatting<br/>_format_table / _format_test_point / _format_self_bias<br/>SUT ANSI truecolour only when stdout/stderr isatty()"]
    end

    subgraph INLINE["Inline validation boundaries (no validation.py in this repo)"]
        VAL_CLI["jfet_analyzer/cli.py numeric parsing<br/>missing or non-numeric -> ValueError"]
        VAL_DEV["jfet_analyzer/transfer.py: validate_device_parameters + evaluate_transfer_point guards<br/>IDSS > 0 mA; VP < 0 V; finite values<br/>VGS > 0 V -> ValueError outside model scope"]
        VAL_SB["src/self_bias.py: validate_self_bias_parameters + root checks<br/>IDSS > 0 mA; VP < 0 V; VDD >= 0 V; RD/RS >= 0 kOhm<br/>VP <= VGS <= 0 V; 0 <= ID <= IDSS"]
    end

    subgraph MODELS["Domain model modules"]
        SWEEP["jfet_analyzer/transfer.py: build_auto_vgs_sweep(vp_v)<br/>VGS (V): VP to 0 V, default step 0.1 V, 2..1000 points"]
        TMOD["jfet_analyzer/transfer.py: evaluate_transfer_point(vgs_v, idss_ma, vp_v)<br/>VGS <= VP: ID = 0 mA (CUTOFF)<br/>VP < VGS <= 0 V: ID = IDSS*(1 - VGS/VP)^2 (mA) (SHOCKLEY)<br/>VGS > 0 V: ValueError (outside N-channel JFET Lab 05 scope)"]
        SINGLE["jfet_analyzer/transfer.py: optional single test point<br/>evaluate_transfer_point(vgs_v, idss_ma, vp_v) when VGS entered"]
        SB["src/self_bias.py: solve_self_bias(idss_ma, vp_v, vdd_v, rd_kohm, rs_kohm)<br/>gate grounded: VG = 0 V, IG = 0; VGS = -ID * RS (V = mA * kOhm)<br/>RS > 0: bisection VGS in [VP, 0]; RS = 0: IDQ = IDSS, VGSQ = 0 V<br/>VDSQ = VDD - IDQ*(RD + RS) (V)<br/>SATURATED if VDSQ + EPS >= VGSQ - VP and VDSQ >= -EPS"]
    end

    subgraph OUTPUTS["Structured results, CLI output, and plotting"]
        TR["Structured transfer result<br/>list[TransferPoint]: VGS (V), ID (mA), status CUTOFF/SHOCKLEY"]
        SR["Structured self-bias result: SelfBiasResult<br/>IDQ (mA), VGSQ (V), VDSQ (V),<br/>saturation_limit_v = VGSQ - VP (V),<br/>saturation_margin_v (V), saturated, status, warning"]
        WARN["Saturation warning path<br/>VDSQ < VGSQ - VP (or VDSQ < 0)<br/>status = SATURATION_WARNING<br/>trial values, not a valid saturated Q-point<br/>no triode model"]
        PLOT["jfet_analyzer/plot.py: build_transfer_figure()<br/>requires >= 2 plottable points<br/>axes: VGS (V) x, ID (mA) y; SUT theme<br/>Shockley curve + optional test beacon +<br/>dashed self-bias line VGS = -ID*RS + Q-point beacon/callout"]
        SAVE["jfet_analyzer/plot.py: save_transfer_figure()<br/>PLOT_DPI = 200; bbox_inches='tight'; pad_inches=0.25"]
        PNG["PNG file<br/>outputs/transfer_curve.png"]
        SHOW["jfet_analyzer/plot.py: show_transfer_figure()<br/>plt.show() separate GUI window"]
        OUT["CLI stdout + exit status 0<br/>inputs with units, transfer table VGS (V)/ID (mA),<br/>optional single test point, self-bias Q-point/check/status,<br/>WARNING line when failed, plot saved path"]
        ERR["Error boundary<br/>cli.py catches ValueError from parsing/guards/solver<br/>stderr: Error: ...; return exit code 2<br/>no table, test point, Q-point, or PNG"]
    end

    MAIN --> CLI_IN
    CLI_IN -->|"raw text: IDSS (mA), VP (V), optional VGS (V),<br/>VDD (V), RD (kOhm), RS (kOhm)"| VAL_CLI
    VAL_CLI -->|"non-numeric or missing -> ValueError"| ERR
    VAL_CLI -->|"fixed-unit floats: IDSS (mA), VP (V), optional VGS (V)"| VAL_DEV
    VAL_CLI -->|"fixed-unit floats: IDSS (mA), VP (V), VDD (V), RD (kOhm), RS (kOhm)"| VAL_SB
    VAL_DEV -->|"invalid IDSS <= 0 mA, VP >= 0 V, or VGS > 0 V<br/>-> ValueError outside Lab 05 scope"| ERR
    VAL_DEV -->|"valid IDSS (mA), VP (V)"| SWEEP
    SWEEP -->|"VGS (V) sweep list: VP to 0 V, step 0.1 V"| TMOD
    VAL_DEV -->|"optional VGS (V) if entered"| SINGLE
    TMOD -->|"TransferPoint list: VGS (V), ID (mA), status"| TR
    TMOD -->|"VGS > 0 V -> ValueError outside Lab 05 scope"| ERR
    SINGLE -->|"TransferPoint: VGS (V), ID (mA), status"| TR
    SINGLE -->|"VGS > 0 V -> ValueError outside Lab 05 scope"| ERR
    VAL_SB -->|"invalid IDSS <= 0 mA, VP >= 0 V, VDD < 0 V,<br/>RD/RS < 0 kOhm, or root outside bounds -> ValueError"| ERR
    VAL_SB -->|"valid parameters in fixed units"| SB
    SB -->|"VDSQ + EPS >= VGSQ - VP and VDSQ >= -EPS -> SATURATED<br/>IDQ (mA), VGSQ (V), VDSQ (V), saturation_limit_v (V), margin (V), status"| SR
    SB -->|"VDSQ + EPS < VGSQ - VP or VDSQ < -EPS<br/>-> SATURATION_WARNING (EPS = 1e-9 V)"| WARN
    SB -->|"no physical root in VP <= VGS <= 0 V -> ValueError"| ERR
    WARN -->|"trial values + warning string"| SR
    TR -->|"VGS (V), ID (mA), status"| CLI_FMT
    SINGLE -->|"optional VGS (V), ID (mA), status"| CLI_FMT
    SR -->|"IDQ (mA), VGSQ (V), VDSQ (V), warning"| CLI_FMT
    CLI_FMT -->|"formatted text lines with units"| OUT
    TR -->|"VGS (V), ID (mA) curve points"| PLOT
    SINGLE -->|"optional VGS (V), ID (mA), status"| PLOT
    SR -->|"VP (V), RS (kOhm), VGSQ (V), IDQ (mA), VDSQ (V),<br/>saturation_limit_v (V), status"| PLOT
    CLI_FMT -.->|"calls build_transfer_figure / save / show"| PLOT
    PLOT -->|"matplotlib Figure and Axes"| SAVE
    SAVE -->|"outputs/transfer_curve.png (PNG, 200 dpi, tight bbox)<br/>saved before plt.show()"| PNG
    SAVE -->|"Path target for CLI message"| CLI_FMT
    PLOT -->|"Figure"| SHOW
    SAVE -->|"saved before show"| SHOW

    class MAIN,CLI_IN,CLI_FMT cli;
    class VAL_CLI,VAL_DEV,VAL_SB,SWEEP,TMOD,SINGLE,SB model;
    class TR,SR,PLOT,SAVE,PNG,SHOW,OUT result;
    class WARN warning;
    class ERR error;
```

**Diagram notes**

- `VGS` and `VDS` at the Q-point are reported as `VGSQ` and `VDSQ`; the saturation check is `VDSQ + EPS >= VGSQ - VP` and `VDSQ >= -EPS`, the Q-point form of `VDS >= VGS - VP`.
- Structured results are in-memory dataclasses (`TransferPoint`, `SelfBiasResult`); the CLI writes formatted text to stdout/stderr, not JSON or another structured file. The only persisted output is `outputs/transfer_curve.png`.
- All numeric data stays in fixed native units (`IDSS`, `ID`, `IDQ` in mA; `VP`, `VGS`, `VGSQ`, `VDD`, `VDSQ`, saturation limit/margin in V; `RD`, `RS` in kOhm); voltage drops use `mA * kOhm = V` with no hidden SI conversion.
- Saturation failure is a warning path, not a validation exception: `solve_self_bias` returns `SelfBiasResult` with `status = SATURATION_WARNING` and a warning string; the CLI prints `WARNING: ...` and returns `0`; the plot uses an orange-bordered warning callout. Invalid parameters/out-of-scope inputs raise `ValueError`, print `Error: ...` to stderr, return `2`, and produce no table, test point, Q-point, plot window, or PNG.

### Module-to-Contract Table

| Actual module / boundary | Real responsibility and functions | Data contract (fixed units) | Guards, errors, warnings |
|---|---|---|---|
| **`jfet_analyzer/__main__.py`** | Entry point for `python -m jfet_analyzer`; imports `.cli.main` and calls it under the `__main__` guard. | No numeric data; delegates stdin/stdout/stderr to `cli.main()` -> `run_transfer_cli`; process exit status comes from `SystemExit`. | No validation logic in this file. |
| **`jfet_analyzer/cli.py`** | Prompt input, orchestration, SUT terminal formatting: `_read_number`, `_read_optional_number`, `_format_table`, `_format_test_point`, `_format_self_bias`, `run_transfer_cli(stdin, stdout, stderr, plot_path=..., show_plot=True) -> int`, `main`. | Prompts in order `IDSS (mA)`, `VP (V)`, optional `VGS (V)`, `VDD (V)`, `RD (kOhm)`, `RS (kOhm)`; parses to floats without unit conversion. Calls `calculate_transfer_curve`, optional `evaluate_transfer_point`, and `solve_self_bias`. Displays `VGS (V)`, `ID (mA)`, `IDQ (mA)`, `VGSQ (V)`, `VDSQ (V)`, `VGSQ - VP (V)`; default PNG path `outputs/transfer_curve.png`. | Catches `ValueError` from parsing/guards/solver -> stderr `Error: ...`, return `2`, no table/test point/Q-point/plot/PNG. Saturation warning prints `WARNING:` and returns `0`. ANSI SUT truecolour only when `stdout`/`stderr.isatty()`; plain text when piped. No separate JSON/structured output file. |
| **Validation boundary (inline; no `jfet_analyzer/validation.py`)** | `cli.py`: `_read_number` / `_read_optional_number`; `transfer.py`: `validate_device_parameters`, `evaluate_transfer_point`; `src/self_bias.py`: `validate_self_bias_parameters`, physical-root bounds in `solve_self_bias`. | Checks finite numbers and fixed-unit inputs: `IDSS (mA)`, `VP (V)`, optional `VGS (V)`, `VDD (V)`, `RD (kOhm)`, `RS (kOhm)`. | `IDSS <= 0`, `VP >= 0`, `VGS > 0` -> `ValueError` stating outside the N-channel JFET Lab 05 model scope; `VDD < 0`, `RD < 0`, `RS < 0` -> `ValueError` for non-negative range; missing/non-numeric -> `ValueError`. All propagate to CLI exit `2`. |
| **`jfet_analyzer/transfer.py`** | `TransferPoint` dataclass; `validate_device_parameters`; `evaluate_transfer_point`; `build_vgs_sweep`; `build_auto_vgs_sweep`; `calculate_transfer_curve`; `calculate_transfer_characteristic`. Constants `EPS = 1e-9`, `CUTOFF`, `SHOCKLEY`, `DEFAULT_VGS_STEP = 0.1`. | Inputs `IDSS (mA)`, `VP (V)`, `VGS (V)`; automatic sweep `VGS (V)` from `VP` to `0 V` in `0.1 V` steps, 2–1000 points. Outputs `list[TransferPoint]`: `vgs_v` (V), `id_ma` (mA or `None` in the type), `status` (`CUTOFF` or `SHOCKLEY`). | Finite values; `IDSS > 0 mA`, `VP < 0 V`; `VGS > EPS` (out-of-scope `VGS > 0 V`) -> `ValueError` outside model scope; `VGS <= VP + EPS` -> `ID = 0 mA`, `CUTOFF`; otherwise `VP < VGS <= 0 V` -> `ID = IDSS * (1 - VGS / VP)^2` mA, `SHOCKLEY`. Invalid sweep parameters or point count outside 2–1000 -> `ValueError`. |
| **`src/self_bias.py`** | Actual self-bias module is `src/self_bias.py` (not `jfet_analyzer/self_bias.py`). `SelfBiasResult` dataclass; `validate_self_bias_parameters`; `shockley_id_ma`; internal `_solve_vgs_bisection`; `solve_self_bias`. Constants `EPS = 1e-9`, `SATURATED`, `SATURATION_WARNING`. | Inputs `IDSS (mA)`, `VP (V)`, `VDD (V)`, `RD (kOhm)`, `RS (kOhm)`. Gate grounded: `VG = 0 V`, `IG = 0`, `VGS = -ID * RS` (`V = mA * kOhm`). Returns `SelfBiasResult`: `idss_ma`, `vp_v`, `vdd_v`, `rd_kohm`, `rs_kohm`, `idq_ma` (mA), `vgsq_v` (V), `vdsq_v` (V), `saturation_limit_v = vgsq_v - vp_v` (V), `saturation_margin_v` (V), `saturated`, `status`, `warning`. | Finite values; `IDSS > 0`, `VP < 0`, `VDD >= 0`, `RD >= 0`, `RS >= 0`. `RS > 0`: bisection on `VGS` over `[VP, 0]`, root checked against `VP <= VGS <= 0` and `0 <= ID <= IDSS`; `RS = 0`: `IDQ = IDSS`, `VGSQ = 0 V`. `VDSQ = VDD - IDQ * (RD + RS)`. `SATURATED` iff `VDSQ + EPS >= VGSQ - VP` and `VDSQ >= -EPS`; otherwise `SATURATION_WARNING` with trial-values warning (not a valid saturated Q-point, no triode model). Invalid/no-root cases -> `ValueError`. |
| **`jfet_analyzer/plot.py`** | Actual plotting module is `jfet_analyzer/plot.py` (not `jfet_analyzer/plotting.py`). `build_transfer_figure(points, test_point=None, title=None, self_bias_result=None)`, `save_transfer_figure(fig, output_path=...)`, `show_transfer_figure(fig)`, `close_transfer_figure(fig)`, `plot_transfer_curve(...)`; SUT palette constants; `DEFAULT_TRANSFER_PLOT_PATH = Path("outputs") / "transfer_curve.png"`, `PLOT_DPI = 200`. | Inputs `list[TransferPoint]` (`VGS (V)`, `ID (mA)`), optional `TransferPoint` test point, optional `SelfBiasResult` (`VP (V)`, `RS (kOhm)`, `VGSQ (V)`, `IDQ (mA)`, `VDSQ (V)`, `saturation_limit_v (V)`, `status`). Figure axes: `VGS (V)` x, `ID (mA)` y. Draws SUT glow curve/Gold fill, optional test beacon/callout, self-bias line `VGS = -ID * RS` when `RS > 0`, Q-point diamond beacon/callout. Saves PNG `outputs/transfer_curve.png` at 200 dpi, `bbox_inches='tight'`, `pad_inches=0.25`; opens separate window via `plt.show()`. | Requires at least 2 plottable points and a numeric test-point ID, else `ValueError`; `SATURATION_WARNING` gets orange-bordered callout; PNG saved before `plt.show()`; `close_transfer_figure` runs in `finally`. |
| **`jfet_analyzer/__init__.py`, `src/__init__.py`** | Package markers/docstrings only; no runtime logic. | No data contract. | No guards. |
| **Requested names not present in this repo** | `jfet_analyzer/validation.py`, `jfet_analyzer/self_bias.py`, and `jfet_analyzer/plotting.py` do not exist. Their actual equivalents are inline validation, `src/self_bias.py`, and `jfet_analyzer/plot.py`. | No such modules or contracts exist. | Do not represent these paths as real modules in the diagram. |

### Key design choices

- **Six prompts:** `IDSS`, `VP`, optional `VGS`, `VDD`, `RD`, `RS`; the sweep endpoints/step are automatic Lab 05 defaults (`VP` to `0 V`, `0.1 V` step).
- **Blank means skip:** an empty optional `VGS` prompt runs the full sweep with no single-point marker.
- **Fixed regime order:** validate inputs/model scope -> cutoff (`VGS <= VP`) -> Shockley (`VP < VGS <= 0 V`) -> self-bias root/saturation check.
- **Physical root selection:** bisection on `VGS` over `[VP, 0]` brackets the unique valid root and avoids selecting the non-physical larger quadratic root (`VGS < VP`). Final values are checked against model/current bounds.
- **Tolerance only at boundaries:** `EPS = 1e-9` handles floating-point equality at `VGS = VP`, `VGS = 0 V`, and `VDSQ = VGSQ - VP` without changing the model elsewhere.
- **Warning, not false validity:** low `VDD` or excessive `RD + RS` drop yields `SATURATION_WARNING` with trial values and a clear model-not-verified notice; triode operation is not modelled.
- **Matplotlib in scope:** real graphical window via `plt.show()` plus PNG saved to `outputs/transfer_curve.png` before showing; tests may run with a non-interactive backend and patch `plt.show`.

## Approval

- [x] **Design reviewed and approved by me**
- **Original approval rationale:** Approved because the design keeps the simple prompt-based CLI, uses fixed `mA` / `kOhm` / `V` units, enforces `VP < 0` and `VP <= VGS <= 0 V` for Shockley operation, treats `VGS <= VP` as cutoff, and reports a saturation warning when `VDS < VGS - VP` instead of presenting an invalid Q-point.
- **Revision approved by student (2026-12-15):** updated for the Lab 05 transfer CLI to prompt only `IDSS (mA)`, `VP (V)`, and optional single `VGS (V)`; automatically sweep `VP` to `0 V` (0.1 V step); replace ASCII plotting with a matplotlib window (`plt.show()`) and saved `outputs/transfer_curve.png`; highlight the optional test point.
- **Step 6 implementation (2026-12-15):** `src/self_bias.py` solves the DC self-bias Q-point (bisection on `[VP, 0]`, physical root bounds, `VDSQ`, saturation check with tolerance), validates `VDD`/`RD`/`RS`, and emits a clear `SATURATION_WARNING` when saturation is not met. CLI prompts for `VDD (V)`, `RD (kOhm)`, and `RS (kOhm)` and overlays the SUT-themed self-bias line and Q-point beacon/callout on `outputs/transfer_curve.png`.
- **Date:** 2026-12-15
