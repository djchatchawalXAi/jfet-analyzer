# jfet-analyzer — Step 1–2 Ideas

> **Status:** AI Review decisions recorded; Step 3–4 design drafted in `docs/design.md` for student approval. No Python code has been approved yet.
>
> **Authorship note:** The `Before AI` section below was drafted by AI from the project brief as a starting point, not copied from the student's own pre-AI notes. Rewrite it in your own words and check it against the Lab 05 sheet before treating it as your own problem statement.

![JFET Analyzer — Idea & Scope Flow](ideas_diagram.png)

*Figure 1. Idea and scope flow from the student draft through AI review and the decision gate to the approved scope.*

## Before AI

> Note: Items marked tentative were resolved by the accepted `AI Review` decisions below and the current `docs/design.md`. This section still needs the student's own wording before submission.

### Users

- **Primary user:** a second-year Electrical Engineering student doing Lab 05 calculations for an N-channel JFET.
- **Secondary user:** an instructor or lab checker who wants to see the calculated values and whether the Shockley model assumptions were satisfied.

### Problem statement

In Lab 05, the student needs to calculate the transfer characteristic of an N-channel JFET and the DC operating point of a self-bias circuit using the Shockley model. Doing every point by hand is repetitive, and it is easy to use inconsistent units, accept a biased point outside saturation, or forget that the square-law equation only applies over part of the characteristic. A small Python tool should calculate the values consistently and warn when the model or inputs are outside their valid range.

### Tentative scope

- A simple command-line Python program using only the standard library, suitable for one 3-hour lab session.
- Calculate transfer-characteristic points from `IDSS` and `VP`.
- Calculate the DC self-bias operating point using `RS` (and, tentatively, `RD` and `VDD`).
- Show the regime or warning for each point instead of silently extrapolating the Shockley equation.
- Print clearly labelled results.

### Tentative inputs and units

All inputs use fixed, labelled units. Voltage drops use `mA × kOhm = V`.

| Quantity | Meaning | Unit | Draft constraint / note |
|---|---|---|---|
| `IDSS` | Drain current at `VGS = 0 V` in saturation | mA | Must be positive; treated as a constant device parameter |
| `VP` | Pinch-off voltage | V | Must be negative (`VP < 0`) |
| `VGS` | Gate-to-source voltage(s) for the transfer table | V | List of values, or start/stop/step; exact input style to be decided |
| `RS` | Source resistor in the self-bias circuit | kOhm | Must be non-negative (`RS >= 0`) |
| `RD` | Drain resistor | kOhm | Tentatively required for the drain-source voltage calculation; confirm |
| `VDD` | Drain supply voltage | V | Tentatively required for saturation check; confirm |

`RG` is not an input because the ideal JFET gate current is zero, so there is no DC drop across `RG` and `VG = 0 V`.

### Model rules

- **Shockley equation (saturation):** `ID = IDSS * (1 - VGS / VP)^2`, with `VP < 0`.
- **Model-valid gate range:** `VP <= VGS <= 0 V`. At `VGS = 0 V`, `ID = IDSS`.
- **Cutoff:** for `VGS <= VP`, `ID = 0 mA`.
- **Forward gate bias:** `VGS > 0 V` is outside the Shockley model used here; report it as invalid/out-of-model rather than calculating a value.
- **Self-bias line:** with the gate at `0 V`, `VGS = -ID * RS` (with `ID` in mA and `RS` in kOhm).
- **Drain-to-source voltage:** `VDS = VDD - ID * (RD + RS)` when `VDD`, `RD`, and `RS` are supplied.
- **Saturation check:** a conducting JFET operating point is in saturation only when `VDS >= VGS - VP`. Because `VP < 0`, the right-hand side is positive for `VGS <= 0 V`.
- **Cutoff is a separate regime:** an off device has `ID = 0 mA` and should be reported as cutoff, not as a normal saturated operating point.

### Tentative outputs

- A transfer-characteristic table with columns such as `VGS (V)`, `ID (mA)`, and status (`cutoff`, `Shockley range`, `out-of-model`).
- A DC self-bias result with `VGS (V)`, `ID (mA)`, `VDS (V)` when available, and a saturation status or warning.
- Clear error/warning messages for invalid inputs or model violations.

### Tentative out-of-scope items

- Web interface, desktop GUI, or browser app.
- Circuit simulation with ngspice or any external simulator.
- MOSFETs, P-channel JFETs, BJTs, or other device models.
- AC analysis, small-signal models, gain, frequency response, or impedance calculations.
- Non-ideal effects such as channel-length modulation, temperature dependence, gate leakage, device tolerances, or parasitic capacitances.
- Curve fitting or extracting `IDSS` and `VP` from measured lab data.
- Plotting or image export (tentative; confirm whether the Lab 05 deliverable requires a graph).

### Lab constraints

- One 3-hour session.
- No web frameworks, ngspice, or extra dependencies.
- Must be easy to check against hand calculations.

## AI Review

> These are review proposals for the student to accept, reject, or modify. They are not settled requirements until the decision and rationale are filled in below.

### R1 — Saturation check is under-specified without `VDD`, `RD`, and `RS`

The brief asks for the saturation check `VDS >= VGS - VP`, but `VGS` and `ID` alone do not determine `VDS`. In the self-bias circuit, `VDS = VDD - ID * (RD + RS)`, so `VDD` and `RD` are missing from the basic parameter list. A transfer-characteristic sweep also needs to say whether `VDS` is held constant and known, or whether saturation is simply "not verified" for that sweep.

Options:
- **(A) Require `VDD`, `RD`, and `RS` for the self-bias analysis; for a transfer sweep, report only cutoff/model-range status unless a fixed `VDS` is provided.** This keeps the saturation check meaningful without pretending it can be done from `VGS` alone.
- **(B) Require a fixed `VDS` for every transfer-table point as well as `VDD`, `RD`, and `RS` for self-bias.** More complete, but adds an extra input that may not match how the lab is worded.
- **(C) Leave `VDD`/`RD` out.** Simplest, but then the required saturation check cannot actually be performed.

**Recommendation:** A, unless the Lab 05 sheet specifies a fixed `VDS` for the transfer characteristic.

**Student decision:** Accept (Option A)
**Rationale:** Without `VDD`, `RD`, and `RS`, `VDS` is unknown, so the required saturation check cannot be verified. Requiring those three inputs for self-bias keeps the check meaningful, while marking saturation as "not verified" on the transfer sweep avoids inventing a `VDS` value.

### R2 — The self-bias equation can produce two positive mathematical roots

Substituting `VGS = -ID * RS` into Shockley's equation gives a quadratic in `ID`. For positive `IDSS`, `RS`, and `|VP|`, it can have two positive roots. The larger root usually gives `VGS < VP` (and may give `ID > IDSS`), so it is outside the valid Shockley range and must be rejected; the smaller root is the valid self-bias point when it lies in `VP < VGS <= 0 V`. The special case `RS = 0` should give `VGS = 0 V` and `ID = IDSS`, not a division by zero.

**Review proposal:** Explicitly select the root that satisfies the model-valid range and reject the other with a check, rather than assuming the first or larger quadratic root is physical.

**Student decision:** Accept
**Rationale:** A quadratic can have two positive roots, and the larger root gives `VGS < VP`, outside the Shockley range. Selecting only the root in `VP < VGS <= 0 V` and handling `RS = 0` separately prevents a wrong Q-point and avoids division by zero.

### R3 — Boundary and out-of-range rules need to be explicit

The brief gives the core inequalities, but edge cases can change the output:
- `VGS = VP` is **cutoff** (`ID = 0 mA`), not a conducting saturation point.
- `VGS = 0 V` is valid and gives `ID = IDSS`.
- `VGS > 0 V` is outside the model because the gate-channel junction becomes forward-biased.
- `VDS = VGS - VP` is usually counted as the **edge of saturation** (`>=` includes equality). Floating-point calculations can land just below the boundary, so the tool needs a documented tolerance or clear boundary message instead of an accidental flip between "saturated" and "not saturated".
- Invalid inputs such as `VP >= 0`, `IDSS <= 0`, negative resistance, or a non-positive/missing supply for a required voltage calculation should be rejected with a clear message.

**Review proposal:** Define a single regime order (invalid input -> cutoff -> out-of-model -> saturation/triode check) and document boundary handling before implementation.

**Student decision:** Accept
**Rationale:** Cutoff and the edge of saturation are part of the model definition. A fixed regime order and a small documented tolerance make boundary points such as `VGS = VP`, `VGS = 0 V`, and `VDS = VGS - VP` deterministic, while invalid device parameters are rejected before any results are calculated.

### R4 — Input and output format is still ambiguous

It is not yet decided whether the transfer sweep is entered as a list of `VGS` values or as start/stop/step, whether the program is interactive or accepts command-line arguments, and whether units are fixed or typed as text. Parsing unit strings such as `"10k"` adds work and failure modes that do not help the core EE calculation.

Options:
- **(A) Fixed units with unit-labelled prompts/columns; choose one sweep input style.**
- **(B) Accept unit suffixes on every input for convenience.** More flexible, but more parsing and validation for a 3-hour lab.

**Recommendation:** A, with fixed units (`mA`, `kOhm`, `V`) and one clearly documented input style. Round only at display, not during intermediate calculations.

**Student decision:** Accept (Option A)
**Rationale:** Fixed units (`mA`, `kOhm`, `V`) with labelled prompts and columns match hand calculations and keep the tool simple. Parsing unit suffixes would add unnecessary complexity. Using one sweep input style and rounding only for display keeps intermediate values consistent.

### R5 — A failed saturation check must not be reported as a valid Shockley operating point

If the calculated self-bias point has `VDS < VGS - VP` (or `VDS < 0`), the JFET is not in the saturation region assumed by the Shockley equation. The tool should not print that `ID` as an ordinary valid Q-point. Solving the triode/ohmic region or adding a new device model would expand the scope beyond Lab 05.

**Review proposal:** Report a clear "not in saturation / out of model" warning and do not claim a valid saturated Q-point; keep triode modelling out of scope unless the lab sheet requires it. Confirm this matches the Lab 05 expectations.

**Student decision:** Accept
**Rationale:** If `VDS < VGS - VP` or `VDS < 0`, the Shockley saturation equation is outside its valid region. Presenting that result as a valid Q-point would be misleading. A clear warning keeps triode modelling out of scope while making the limitation visible.

### R6 — Shockley assumptions, missing acceptance examples, and lab-sheet deliverables need confirmation

The draft assumes `IDSS` and `VP` are fixed, known, saturation-region parameters and that the JFET is ideal (zero gate current, no channel-length modulation, no temperature or device-tolerance effects). These should be stated as limitations. It is also unclear whether Lab 05 requires a graph, a specific table format, a sample calculation, or particular test values.

**Review proposal:** Add at least three hand-checkable acceptance cases before design: cutoff at `VGS = VP` (`ID = 0`), `VGS = 0` (`ID = IDSS`), and a midrange saturated point such as `VGS = VP / 2` (`ID = IDSS / 4`). Use the self-bias result and a deliberately failing saturation check as extra checks. Confirm the required deliverable from the Lab 05 sheet.

**Student decision:** Accept
**Rationale:** Hand-checkable cases (`VGS = VP`, `VGS = 0 V`, a midrange point, the self-bias Q-point, and a failing saturation case) make the results easy to verify. Stating the ideal-device assumptions and checking the Lab 05 deliverables keeps the scope realistic and the limitations explicit.

## Next gate

- [x] Student accepted the `AI Review` proposals and authorised drafting `docs/design.md`.
- [x] Decision and rationale are recorded for every `AI Review` point above.
- [ ] Student has personalized the `Before AI` section in their own words before submission.
- [x] Student has reviewed and approved `docs/design.md` (`Design reviewed and approved by me`).

Implementation, validation, and README preparation are complete. Only the student's personalization of the `Before AI` section remains before submission.
