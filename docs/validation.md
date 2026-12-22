# jfet-analyzer — Lab 05 Validation (Step 7)

![JFET Analyzer — Verification & Evidence Flow](validation_diagram.png)

*Figure 3. Verification and evidence flow across cases J1–J6, manual reference checks, actual CLI/unittest runs, and the PASS/FAIL gate.*

![Validation Summary Table](validation_table.png)

*Table Figure. J1–J6 validation summary with inputs/units, expected rules, observed outputs, region/warnings, and pending sign-off status.*

- **Date:** 2026-12-18 (re-verified; initial validation 2026-12-15)
- **Environment:** Windows, Python 3.15.2, matplotlib 3.11.2
- **Normal interactive command:** `python -m jfet_analyzer`
- **Verification command form (non-interactive capture):**

```powershell
$env:MPLBACKEND = "Agg"; $labInput = "<inputs separated by newlines>"; $labInput | python -W ignore -m jfet_analyzer
```

`MPLBACKEND=Agg` was used for automated capture because the agent shell has no interactive GUI window to close; the program still calls `plt.show()` on normal runs. Piped output is plain; normal terminal runs use the SUT ANSI theme.

**Prompt order:** `IDSS (mA)`, `VP (V)`, optional single `VGS (V)` (blank skips), `VDD (V)`, `RD (kOhm)`, `RS (kOhm)`.

For transfer cases J1–J3, valid circuit inputs `VDD = 15 V, RD = 2 kOhm, RS = 1 kOhm` were supplied so the CLI could complete a full run; the transfer result is reported by the highlighted single `VGS` test point and the matching sweep table row. For J4–J5, the optional `VGS` field was left blank.

> **Audit note (2026-12-18):** J1–J6 were re-run against the current CLI and solver (`src/self_bias.py`). All observed values, warnings, errors, and exit codes matched the recorded evidence below; no mismatched numbers or missing rows were found. The audit covers 7 checks (J1–J5 plus J6a/J6b), manual reference calculations for J3 and J4, physical-root selection, and saturation checking. The CLI prints `kOhm`; `kΩ` is used interchangeably in this document (`1 kΩ = 1 kOhm`).

## Results Summary

| Case | Inputs | Expected | Observed | PASS/FAIL (Pending Sign-off) |
|---|---|---|---|---|
| **J1** | `IDSS = 8 mA, VP = -4 V, VGS = 0 V` (with `VDD = 15 V, RD = 2 kOhm, RS = 1 kOhm`) | `ID = 8.000 mA` at `VGS = 0 V` (Shockley boundary) | Exit `0`; `VGS = 0.000 V`, `ID = 8.000 mA`, `Status: SHOCKLEY` | **PASS** (pending sign-off) |
| **J2** | `IDSS = 8 mA, VP = -4 V, VGS = -4 V` (with `VDD = 15 V, RD = 2 kOhm, RS = 1 kOhm`) | `ID = 0.000 mA` (Cutoff) | Exit `0`; `VGS = -4.000 V`, `ID = 0.000 mA`, `Status: CUTOFF` | **PASS** (pending sign-off) |
| **J3** | `IDSS = 8 mA, VP = -4 V, VGS = -2 V` (with `VDD = 15 V, RD = 2 kOhm, RS = 1 kOhm`) | `ID = 2.000 mA` | Exit `0`; `VGS = -2.000 V`, `ID = 2.000 mA`, `Status: SHOCKLEY` | **PASS** (pending sign-off) |
| **J4** | Self-bias `VDD = 15 V, RD = 2 kOhm, RS = 1 kOhm, IDSS = 8 mA, VP = -4 V` (blank `VGS`) | `IDQ = 2.000 mA, VGSQ = -2.000 V, VDSQ = 9.000 V`, `SATURATED` | Exit `0`; `IDQ = 2.000 mA`, `VGSQ = -2.000 V`, `VDSQ = 9.000 V`; `VDSQ = 9.000 V >= VGSQ - VP = 2.000 V`; `Status: SATURATED` | **PASS** (pending sign-off) |
| **J5** | Self-bias `VDD = 6 V, RD = 2 kOhm, RS = 1 kOhm, IDSS = 8 mA, VP = -4 V` (blank `VGS`) | `SATURATION_WARNING` since `VDSQ = 0.000 V < VGSQ - VP = 2.000 V` | Exit `0`; `IDQ = 2.000 mA`, `VGSQ = -2.000 V`, `VDSQ = 0.000 V`; `VDSQ = 0.000 V < VGSQ - VP = 2.000 V`; `Status: SATURATION_WARNING` with model-not-verified `WARNING` | **PASS** (pending sign-off) |
| **J6a** | Invalid `VP = +4 V` (`IDSS = 8 mA`, blank `VGS`, `VDD = 15 V, RD = 2 kOhm, RS = 1 kOhm`) | Validation rejection / clear error message | Exit `2`; stderr: `Error: VP (V) must be less than 0; this input is outside the N-channel JFET Lab 05 model scope.` No table or plot saved | **PASS** (pending sign-off) |
| **J6b** | Invalid `VGS = +1 V` (`IDSS = 8 mA, VP = -4 V`, `VDD = 15 V, RD = 2 kOhm, RS = 1 kOhm`) | Validation rejection / clear error message | Exit `2`; stderr: `Error: VGS (V) = 1.000 V is outside the N-channel JFET Lab 05 model scope; VGS must be <= 0 V.` No table or plot saved | **PASS** (pending sign-off) |

## Actual Observed Outputs

The excerpts below are copied from the captured CLI runs. Each successful transfer run also printed the 41-row sweep table and self-bias section; those repeated rows are summarized above.

### J1 — `VGS = 0 V` (Shockley boundary)

```text
Single VGS test point:
  VGS = 0.000 V
  ID = 8.000 mA
  Status: SHOCKLEY
  Highlighted on the transfer curve.

Plot saved to: outputs\transfer_curve.png
EXIT_CODE=0
```

### J2 — `VGS = -4 V` (Cutoff)

```text
Single VGS test point:
  VGS = -4.000 V
  ID = 0.000 mA
  Status: CUTOFF
  Highlighted on the transfer curve.

Plot saved to: outputs\transfer_curve.png
EXIT_CODE=0
```

### J3 — `VGS = -2 V` (Midrange Shockley point)

```text
Single VGS test point:
  VGS = -2.000 V
  ID = 2.000 mA
  Status: SHOCKLEY
  Highlighted on the transfer curve.

Plot saved to: outputs\transfer_curve.png
EXIT_CODE=0
```

### J4 — `VDD = 15 V` (Valid saturated self-bias Q-point)

```text
Self-Bias Q-Point (Gate grounded: VG = 0 V, IG = 0):
  IDQ = 2.000 mA
  VGSQ = -2.000 V
  VDSQ = 9.000 V
  Saturation limit VGSQ - VP = 2.000 V
  Saturation check: VDSQ = 9.000 V >= VGSQ - VP = 2.000 V
  Status: SATURATED

Plot saved to: outputs\transfer_curve.png
EXIT_CODE=0
```

### J5 — `VDD = 6 V` (Saturation warning)

```text
Self-Bias Q-Point (Gate grounded: VG = 0 V, IG = 0):
  IDQ = 2.000 mA
  VGSQ = -2.000 V
  VDSQ = 0.000 V
  Saturation limit VGSQ - VP = 2.000 V
  Saturation check: VDSQ = 0.000 V < VGSQ - VP = 2.000 V
  Status: SATURATION_WARNING
  WARNING: Saturation condition not met: VDSQ = 0.000 V < VGSQ - VP = 2.000 V. The Shockley saturation model is not verified at this operating point; these trial values are not a valid saturated Q-point.

Plot saved to: outputs\transfer_curve.png
EXIT_CODE=0
```

### J6a — Invalid `VP = +4 V`

```text
EXIT_CODE=2
STDERR: Error: VP (V) must be less than 0; this input is outside the N-channel JFET Lab 05 model scope.
```

### J6b — Invalid `VGS = +1 V`

```text
EXIT_CODE=2
STDERR: Error: VGS (V) = 1.000 V is outside the N-channel JFET Lab 05 model scope; VGS must be <= 0 V.
```

### Direct solver confirmation (`src/self_bias.py`)

Command run during the 2026-12-18 re-verification:

```powershell
python -c "from src.self_bias import solve_self_bias; r4=solve_self_bias(8,-4,15,2,1); r5=solve_self_bias(8,-4,6,2,1); print('J4:', r4.status, 'IDQ=', round(r4.idq_ma,3), 'VGSQ=', round(r4.vgsq_v,3), 'VDSQ=', round(r4.vdsq_v,3), 'limit=', round(r4.saturation_limit_v,3), 'margin=', round(r4.saturation_margin_v,3), 'warning=', r4.warning); print('J5:', r5.status, 'IDQ=', round(r5.idq_ma,3), 'VGSQ=', round(r5.vgsq_v,3), 'VDSQ=', round(r5.vdsq_v,3), 'limit=', round(r5.saturation_limit_v,3), 'margin=', round(r5.saturation_margin_v,3), 'warning=', r5.warning)"
```

Observed output (numeric fields are `IDQ` in mA and voltage fields in V):

```text
J4: SATURATED IDQ= 2.0 VGSQ= -2.0 VDSQ= 9.0 limit= 2.0 margin= 7.0 warning= None
J5: SATURATION_WARNING IDQ= 2.0 VGSQ= -2.0 VDSQ= 0.0 limit= 2.0 margin= -2.0 warning= Saturation condition not met: VDSQ = 0.000 V < VGSQ - VP = 2.000 V. The Shockley saturation model is not verified at this operating point; these trial values are not a valid saturated Q-point.
```

All valid cases saved `outputs/transfer_curve.png`; the final validation run (J5) left the default file in the warning style. Snapshots `outputs/transfer_curve_vdd15.png` and `outputs/transfer_curve_vdd6_warning.png` are also present.

## Manual Reference Calculations

### J3 — Transfer characteristic at `IDSS = 8 mA`, `VP = -4 V`, `VGS = -2 V`

1. **Check the operating range.** For an N-channel JFET, the Shockley saturation range is `VP <= VGS <= 0 V`:
   - `VP = -4 V`, `VGS = -2 V`
   - `-4 V <= -2 V <= 0 V` → true, so use the Shockley square law.
2. **Apply the Shockley equation:**
   - `ID = IDSS * (1 - VGS / VP)^2`
   - `VGS / VP = (-2 V) / (-4 V) = 0.5`
   - `ID = 8 mA * (1 - 0.5)^2`
   - `ID = 8 mA * (0.5)^2 = 8 mA * 0.25 = 2.000 mA`
3. **Compare with the program:** the observed single-point result is `VGS = -2.000 V`, `ID = 2.000 mA`, `Status: SHOCKLEY`, matching the manual value.

**Transfer boundary notes:**

- J1: `VGS = 0 V` is the upper boundary of the Shockley range: `ID = 8 * (1 - 0)^2 = 8.000 mA`.
- J2: `VGS = VP = -4 V` falls in the cutoff rule `VGS <= VP`, so `ID = 0.000 mA`; the Shockley expression happens to be zero at the same boundary, and the program reports `CUTOFF`.

### J4 — Self-bias Q-point at `IDSS = 8 mA`, `VP = -4 V`, `VDD = 15 V`, `RD = 2 kOhm`, `RS = 1 kOhm`

1. **Gate-source bias equation.** With the gate grounded and ideal gate current zero:
   - `VG = 0 V`, `IG = 0`
   - `VS = ID * RS` and `VGS = VG - VS = -ID * RS`
   - With `ID` in mA and `RS` in kOhm, `ID * RS` is in volts (`mA * kOhm = V`).
   - With `RS = 1 kOhm`: `VGS = -ID * 1 = -ID` (numerically, with `VGS` in V and `ID` in mA).
2. **Substitute into the Shockley saturation equation:**
   - `ID = IDSS * (1 - VGS / VP)^2`
   - `ID = 8 * (1 - (-ID) / (-4))^2 = 8 * (1 - ID / 4)^2`
   - Expand: `ID = 8 * (1 - ID/2 + ID^2/16) = 8 - 4*ID + 0.5*ID^2`
   - Rearrange: `0.5*ID^2 - 5*ID + 8 = 0`
   - Multiply by 2: `ID^2 - 10*ID + 16 = 0`
   - Factor: `(ID - 2)(ID - 8) = 0`
   - Mathematical roots: `ID = 2 mA` or `ID = 8 mA`.
3. **Select the physical root (`VP <= VGS <= 0`):**
   - For `ID = 2 mA`: `VGS = -2 mA * 1 kOhm = -2.000 V`; `-4 <= -2 <= 0` → valid.
   - For `ID = 8 mA`: `VGS = -8 mA * 1 kOhm = -8.000 V`; `-8 < -4` → outside the Shockley range, so reject this root.
   - Therefore `IDQ = 2.000 mA` and `VGSQ = -2.000 V`.
4. **Check the Shockley equation at the selected point:**
   - `ID = 8 * (1 - (-2)/(-4))^2 = 8 * (1 - 0.5)^2 = 2.000 mA` → consistent.
5. **Drain-source voltage:**
   - `VDSQ = VDD - IDQ * (RD + RS)`
   - `VDSQ = 15 V - 2.000 mA * (2 + 1) kOhm`
   - `VDSQ = 15 V - 6.000 V = 9.000 V`
6. **Saturation check:**
   - General N-channel JFET rule: `VDS >= VGS - VP`.
   - Evaluated at the Q-point: `VDSQ + EPS >= VGSQ - VP` (and `VDSQ >= -EPS`), with `EPS = 1e-9 V`.
   - Required limit: `VGSQ - VP = -2.000 V - (-4.000 V) = 2.000 V`
   - Check: `VDSQ >= VGSQ - VP` → `9.000 V >= 2.000 V` → true.
   - Margin: `9.000 V - 2.000 V = 7.000 V`; status is `SATURATED`.
7. **Compare with the program:** observed `IDQ = 2.000 mA`, `VGSQ = -2.000 V`, `VDSQ = 9.000 V`, `Status: SATURATED`.

For J5 (`VDD = 6 V`), steps 1–4 are unchanged because `IDSS`, `VP`, `RD`, and `RS` are unchanged: `IDQ = 2.000 mA`, `VGSQ = -2.000 V`, required limit `2.000 V`. Then:

- `VDSQ = 6 V - 2.000 mA * (2 + 1) kOhm = 6 V - 6 V = 0.000 V`
- `0.000 V < 2.000 V` → saturation fails
- Observed: `SATURATION_WARNING` with a clear model-not-verified warning; the values are labelled trial values, not a valid saturated Q-point. Triode-region operation is not modelled.

## How the Physically Valid Quadratic Root Is Selected

For `RS > 0`, substituting `VGS = -ID * RS` into the Shockley equation gives a quadratic in `ID`:

`K = RS / |VP|`, then `K^2 * IDSS * ID^2 - (2*K*IDSS + 1) * ID + IDSS = 0`

This quadratic can have two positive mathematical roots. A root is physically valid for this Lab 05 model only if all of the following hold:

1. `VP <= VGS <= 0 V` (with `VGS = -ID * RS`; equivalently the root lies on the Shockley transfer branch inside the model-valid gate range),
2. `0 <= ID <= IDSS`,
3. the final bias point satisfies the saturation check `VDS >= VGS - VP`, evaluated at the Q-point as `VDSQ + EPS >= VGSQ - VP` (with `EPS = 1e-9 V`; boundary equality counts as saturated).

Checking the gate-voltage range is essential: in J4 the larger root `ID = 8 mA` gives `VGS = -8 V < VP = -4 V`, so it is non-physical for this model even though the current alone is positive.

**Solver method (`src/self_bias.py`):** for `RS > 0`, the program solves the equivalent equation

`f(VGS) = IDSS * (1 - VGS / VP)^2 + VGS / RS = 0`

by bisection on the bracket `[VP, 0]`. On this bracket `f(VP) = VP / RS < 0` and `f(0) = IDSS > 0`, and `f` is strictly increasing (`f'(VGS) = -2*IDSS/VP * (1 - VGS/VP) + 1/RS > 0`), so the bracket contains exactly one valid root in `(VP, 0)`. After solving, the result is checked against `VP <= VGS <= 0` and `0 <= ID <= IDSS`; the saturation check uses tolerance `EPS = 1e-9`. For the special case `RS = 0`, the program uses `VGSQ = 0 V` and `IDQ = IDSS` directly to avoid division by zero.

## Automated Test Evidence

```powershell
python -m unittest discover -s tests -v
```

Observed result: **51 tests passed, OK**.

## Final Sign-Off

All seven checks currently show **PASS** and are marked **(pending sign-off)** in the summary table and `validation_table.png`. No FAIL rows remain.

- [ ] I have reviewed the J1–J6 observed outputs, manual reference calculations, physical-root selection, saturation checks, and PASS/FAIL statuses above.
- **Student name / date:** ____________________
