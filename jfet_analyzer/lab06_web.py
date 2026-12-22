"""Lab 06 web view: FET Bias & Q-Point Analyzer (EE01-EE09).

Reuses the Lab 05 WSGI server in :mod:`jfet_analyzer.web` while keeping all
Lab 05 routes and rendering untouched. Every request recomputes from the live
inputs; nothing is cached or persisted. Graphs, schematic, equations, and the
ngspice comparison card are rendered directly from the solver result.
"""

from __future__ import annotations

import html
import math
from typing import Any, Mapping

from .lab06_solver import (
    CASES,
    CASE_ORDER,
    CUTOFF,
    D_MOSFET,
    E_MOSFET,
    FEEDBACK_BIAS,
    FIELD_META,
    FIXED_BIAS,
    JFET,
    MODEL_VALID,
    NO_PHYSICAL_ROOT,
    SATURATION_WARNING,
    SELF_BIAS,
    VOLTAGE_DIVIDER,
    device_current_ma,
    get_case_metadata,
    get_preset,
    list_cases,
    normalize_case_id,
    solve_lab06,
)
from .spice_bridge import compare_with_ngspice, ngspice_status

DEFAULT_CASE = "EE02"
CASE_FIELD_ALIASES = ("case_id", "case", "topology", "preset", "ee_case")
_FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "idss_ma": ("idss_ma", "idss"),
    "vp_v": ("vp_v", "vp"),
    "vt_v": ("vt_v", "vt"),
    "k_ma_v2": ("k_ma_v2", "k"),
    "vdd_v": ("vdd_v", "vdd"),
    "rd_kohm": ("rd_kohm", "rd"),
    "rs_kohm": ("rs_kohm", "rs"),
    "vg_v": ("vg_v", "vg", "vgs_v", "vgs", "gate_bias_v"),
    "r1_kohm": ("r1_kohm", "r1"),
    "r2_kohm": ("r2_kohm", "r2"),
    "rg_kohm": ("rg_kohm", "rg"),
}


def _esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def _fmt_tick(value: float) -> str:
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def _fmt_input(value: Any) -> str:
    if value is None:
        return ""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if not math.isfinite(number):
        return str(value)
    text = format(number, ".12g")
    return "0" if text == "-0" else text


def _lookup(payload: Mapping[str, Any], names: tuple[str, ...]) -> Any:
    for name in names:
        if name in payload:
            return payload[name]
    return None


def _parse_number(raw: Any, field_name: str) -> float:
    label, unit, _hint = FIELD_META[field_name]
    if raw is None or (isinstance(raw, str) and raw.strip() == ""):
        raise ValueError(f"{label} ({unit}) is required; enter a numeric value.")
    if isinstance(raw, bool):
        raise ValueError(f"{label} ({unit}) must be a number without unit text.")
    if isinstance(raw, (int, float)):
        value = float(raw)
    elif isinstance(raw, str):
        try:
            value = float(raw.strip())
        except ValueError:
            raise ValueError(
                f"{label} ({unit}) must be a number without unit text."
            ) from None
    else:
        raise ValueError(f"{label} ({unit}) must be a number without unit text.")
    if not math.isfinite(value):
        raise ValueError(f"{label} ({unit}) must be a finite number.")
    return value


def resolve_case_id(payload: Mapping[str, Any], fallback: str | None = None) -> str:
    """Resolve a payload/query case id, defaulting to EE02 when absent."""

    raw = _lookup(payload, CASE_FIELD_ALIASES)
    if raw is None or (isinstance(raw, str) and raw.strip() == ""):
        raw = fallback if fallback else DEFAULT_CASE
    return normalize_case_id(raw)


def parse_lab06_inputs(case_id: str, payload: Mapping[str, Any]) -> dict[str, float]:
    """Parse only topology-relevant fixed-unit inputs for one Lab 06 case."""

    normalized = normalize_case_id(case_id)
    inputs: dict[str, float] = {}
    for field_name in CASES[normalized]["inputs"]:
        raw = _lookup(payload, _FIELD_ALIASES[field_name])
        inputs[field_name] = _parse_number(raw, field_name)
    return inputs


def _raw_values(case_id: str, payload: Mapping[str, Any]) -> dict[str, str]:
    values: dict[str, str] = {}
    for field_name in CASES[normalize_case_id(case_id)]["inputs"]:
        raw = _lookup(payload, _FIELD_ALIASES[field_name])
        values[field_name] = "" if raw is None else str(raw)
    return values


def _preset_strings(case_id: str) -> dict[str, str]:
    preset = get_preset(case_id)
    return {field: _fmt_input(preset[field]) for field in CASES[case_id]["inputs"]}


def analyze_lab06(
    payload: Mapping[str, Any],
    fallback_case: str | None = None,
) -> dict[str, Any]:
    """Parse payload, run the real solver, and attach an ngspice comparison."""

    case_id = resolve_case_id(payload, fallback_case)
    inputs = parse_lab06_inputs(case_id, payload)
    result = solve_lab06(case_id, inputs).to_dict()
    result["spice"] = compare_with_ngspice(result)
    return result


def _status_class(status: str) -> str:
    if status == MODEL_VALID:
        return "status-ok"
    if status == CUTOFF:
        return "status-cutoff"
    if status == SATURATION_WARNING:
        return "status-warn"
    return "status-danger"


def _spice_badge_html(available: bool, label: str | None = None) -> str:
    if available:
        text = label or "ngspice available"
        cls = "badge badge-ok"
    else:
        text = label or "Analytical fallback · ngspice unavailable"
        cls = "badge badge-muted"
    return f'<span class="badge {cls}" data-ngspice-badge="{"available" if available else "fallback"}">{_esc(text)}</span>'


LAB06_PAGE_CSS = """
/* Lab 05 SUT Arcane theme shared by the Lab 06 view. */
:root {
  --bg: #0d0a16;
  --bg-2: #171026;
  --card: #1b162b;
  --card-2: #241b3a;
  --line: rgba(253, 185, 19, 0.24);
  --line-strong: rgba(253, 185, 19, 0.55);
  --orange: #f26522;
  --gold: #fdb913;
  --gold-light: #ffe082;
  --cream: #fff8e7;
  --muted: #cbbfa9;
  --muted-2: #a99db7;
  --ok: #8ce99a;
  --warn: #ffb86b;
  --danger: #ff8a7a;
  --cutoff: #8ab4ff;
  --mono: "Cascadia Code", "Consolas", "SFMono-Regular", monospace;
  --math: "Cambria Math", "STIX Two Math", Cambria, Georgia, "Times New Roman", serif;
  --sans: "Segoe UI", "Inter", system-ui, -apple-system, sans-serif;
}
* { box-sizing: border-box; }
html { color-scheme: dark; scroll-behavior: smooth; }
body {
  margin: 0;
  min-height: 100vh;
  font-family: var(--sans);
  color: var(--cream);
  background:
    radial-gradient(circle at 12% 0%, rgba(242, 101, 34, 0.20), transparent 34rem),
    radial-gradient(circle at 92% 12%, rgba(253, 185, 19, 0.12), transparent 30rem),
    linear-gradient(160deg, var(--bg), var(--bg-2) 55%, #0d0a16);
  line-height: 1.45;
  -webkit-font-smoothing: antialiased;
}
.shell { width: min(1160px, calc(100% - 2rem)); margin: 0 auto; padding: 1.2rem 0 3rem; }
.topline, .topbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  padding: 0.35rem 0 0.85rem;
  border-bottom: 1px solid var(--line);
}
.brand { display: flex; flex-wrap: wrap; align-items: center; gap: 0.55rem; }
.brand-mark {
  display: inline-block;
  padding: 0.2rem 0.55rem;
  border: 1px solid var(--line-strong);
  border-radius: 999px;
  background: rgba(27, 22, 43, 0.82);
  color: var(--gold-light);
  font: 800 0.67rem var(--sans);
  letter-spacing: 0.09em;
  text-transform: uppercase;
}
.brand-title { color: var(--cream); font-size: 0.88rem; font-weight: 700; }
.mode-nav { display: flex; flex-wrap: wrap; gap: 0.4rem; }
.mode-link {
  display: inline-block;
  text-decoration: none;
  border: 1px solid var(--line);
  border-radius: 999px;
  padding: 0.38rem 0.75rem;
  color: var(--gold-light);
  background: rgba(27, 22, 43, 0.82);
  font-size: 0.76rem;
  font-weight: 700;
  line-height: 1.25;
}
.mode-link:hover { border-color: var(--gold); }
.mode-link.active, .mode-link[aria-current="page"] {
  color: #1a0d08;
  background: linear-gradient(135deg, var(--gold), var(--orange));
  border-color: transparent;
}
.hero { padding: 0.85rem 0 1.2rem; }
.eyebrow {
  color: var(--gold-light);
  font-size: 0.76rem;
  font-weight: 700;
  letter-spacing: 0.16em;
  text-transform: uppercase;
}
h1 {
  margin: 0.35rem 0 0.4rem;
  color: var(--gold);
  font-family: var(--math);
  font-size: clamp(1.85rem, 4vw, 2.75rem);
  font-weight: 700;
  line-height: 1.08;
  text-shadow: 0 0 24px rgba(242, 101, 34, 0.35);
}
.lede { margin: 0; max-width: 62rem; color: var(--muted); font-size: 0.98rem; line-height: 1.55; }
.chips { display: flex; flex-wrap: wrap; gap: 0.4rem; margin-top: 0.85rem; }
.chips span, .unit-badge {
  display: inline-block;
  border: 1px solid var(--line);
  border-radius: 999px;
  padding: 0.25rem 0.6rem;
  color: var(--gold-light);
  background: rgba(27, 22, 43, 0.74);
  font: 600 0.7rem var(--mono);
  font-variant-numeric: tabular-nums;
}
.chips span:first-child { color: var(--gold); border-color: var(--line-strong); }
.layout {
  display: grid;
  grid-template-columns: minmax(0, 1.06fr) minmax(0, 0.94fr);
  gap: 1rem;
  align-items: start;
}
.card {
  background: linear-gradient(180deg, rgba(36, 27, 58, 0.94), rgba(27, 22, 43, 0.96));
  border: 1px solid var(--line);
  border-radius: 16px;
  padding: 1.1rem 1.15rem;
  margin-bottom: 1rem;
  box-shadow: 0 18px 48px rgba(0, 0, 0, 0.28);
}
.card h2 { margin: 0 0 0.3rem; color: var(--gold); font-family: var(--math); font-size: 1.1rem; font-weight: 700; }
.card h3 { margin: 0.9rem 0 0.3rem; color: var(--gold-light); font-size: 0.9rem; font-weight: 700; }
.card .sub { margin: 0 0 0.85rem; color: var(--muted); font-size: 0.82rem; line-height: 1.5; }
.preset-card { padding: 0.8rem 1rem; }
.preset-card .sub { margin-bottom: 0.55rem; }
.preset-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
  overflow-x: auto;
  padding: 0.1rem 0.05rem 0.2rem;
  scrollbar-width: thin;
}
.preset-btn {
  flex: 0 0 auto;
  display: inline-flex;
  align-items: center;
  gap: 0.34rem;
  text-decoration: none;
  border: 1px solid var(--line);
  border-radius: 999px;
  padding: 0.36rem 0.66rem;
  color: var(--gold-light);
  background: rgba(27, 22, 43, 0.82);
  font: 700 0.73rem var(--sans);
  white-space: nowrap;
  transition: border-color 120ms ease, background 120ms ease, color 120ms ease;
}
.preset-btn:hover { border-color: var(--gold); color: var(--cream); }
.preset-btn.active, .preset-btn[aria-current="page"] {
  color: #1a0d08;
  background: linear-gradient(135deg, var(--gold), var(--orange));
  border-color: transparent;
}
.active-case-line { margin: 0.55rem 0 0; color: var(--muted); font-size: 0.77rem; }
.active-case-line strong { color: var(--gold-light); }
form { margin: 0; }
fieldset { border: 0; margin: 0 0 0.95rem; padding: 0; }
legend {
  margin-bottom: 0.45rem;
  color: var(--gold-light);
  font-size: 0.68rem;
  font-weight: 800;
  letter-spacing: 0.1em;
  text-transform: uppercase;
}
.field-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.7rem; }
.field { display: flex; flex-direction: column; gap: 0.28rem; min-width: 0; }
.label-text { color: var(--cream); font-size: 0.82rem; font-weight: 650; }
.field input, .case-picker select {
  width: 100%;
  border: 1px solid var(--line-strong);
  border-radius: 10px;
  background: #120f1d;
  color: var(--cream);
  padding: 0.55rem 0.62rem;
  font: 600 0.9rem var(--mono);
  font-variant-numeric: tabular-nums;
  outline: none;
}
.field input::placeholder { color: #756b86; font-weight: 400; }
.field input:hover, .case-picker select:hover { border-color: var(--gold); }
.field input:focus, .case-picker select:focus {
  border-color: var(--gold);
  box-shadow: 0 0 0 3px rgba(253, 185, 19, 0.16);
}
.hint { color: var(--muted-2); font-size: 0.69rem; line-height: 1.35; }
.case-picker {
  display: flex;
  flex-wrap: wrap;
  gap: 0.55rem;
  align-items: end;
  margin-bottom: 0.9rem;
  padding-bottom: 0.9rem;
  border-bottom: 1px solid var(--line);
}
.case-picker .field { flex: 1 1 240px; }
.form-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 0.75rem; margin-top: 0.2rem; }
button {
  border: 0;
  border-radius: 11px;
  padding: 0.68rem 1rem;
  color: #1a0d08;
  background: linear-gradient(135deg, var(--gold), var(--orange));
  font: 800 0.85rem var(--sans);
  cursor: pointer;
  box-shadow: 0 10px 26px rgba(242, 101, 34, 0.26);
}
button:hover { filter: brightness(1.06); }
button.secondary { color: var(--gold-light); background: rgba(27, 22, 43, 0.82); border: 1px solid var(--line-strong); box-shadow: none; }
button.secondary:hover { border-color: var(--gold); filter: none; }
.form-note { color: var(--muted); font-size: 0.76rem; line-height: 1.45; }
.live-note {
  margin-top: 0.85rem;
  padding: 0.62rem 0.72rem;
  border: 1px solid var(--line-strong);
  border-radius: 9px;
  background: rgba(27, 22, 43, 0.74);
  color: var(--gold-light);
  font-size: 0.76rem;
  line-height: 1.45;
}
.check-list { margin: 0.55rem 0 0; padding: 0; list-style: none; display: grid; gap: 0.55rem; }
.check-list li { position: relative; padding-left: 1rem; color: var(--muted); font-size: 0.79rem; line-height: 1.5; }
.check-list li::before { content: "?"; position: absolute; left: 0; top: 0; color: var(--orange); font-size: 0.68rem; }
.check-list strong { color: var(--gold-light); }
.alert {
  border-radius: 16px;
  padding: 0.9rem 1rem;
  margin-bottom: 1rem;
  border: 1px solid var(--line-strong);
  background: rgba(27, 22, 43, 0.96);
}
.alert-error, .status-danger { border-color: rgba(255, 138, 122, 0.62); background: rgba(74, 24, 28, 0.58); }
.alert-error strong { color: var(--danger); }
.alert-error .error-text { color: var(--cream); }
.status-ok { border-color: rgba(140, 233, 154, 0.52); background: linear-gradient(135deg, rgba(23, 62, 43, 0.72), rgba(27, 22, 43, 0.96)); }
.status-warn { border-color: rgba(255, 184, 107, 0.62); background: linear-gradient(135deg, rgba(86, 42, 18, 0.76), rgba(27, 22, 43, 0.96)); }
.status-cutoff { border-color: rgba(138, 180, 255, 0.55); background: linear-gradient(135deg, rgba(24, 42, 82, 0.76), rgba(27, 22, 43, 0.96)); }
.status-row { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; }
.status-pill {
  display: inline-block;
  border-radius: 999px;
  padding: 0.24rem 0.62rem;
  font: 800 0.69rem var(--mono);
  font-variant-numeric: tabular-nums;
  letter-spacing: 0.04em;
  color: #10160f;
  background: var(--ok);
}
.status-warn .status-pill { background: var(--warn); color: #241304; }
.status-cutoff .status-pill { background: var(--cutoff); color: #0d1b3a; }
.status-danger .status-pill { background: var(--danger); color: #2b0b08; }
.badge {
  display: inline-block;
  border-radius: 999px;
  padding: 0.22rem 0.58rem;
  font: 700 0.68rem var(--mono);
  font-variant-numeric: tabular-nums;
  border: 1px solid var(--line);
  color: var(--gold-light);
  background: rgba(27, 22, 43, 0.74);
}
.badge-ok { color: var(--ok); border-color: rgba(140, 233, 154, 0.52); }
.badge-warn { color: var(--warn); border-color: rgba(255, 184, 107, 0.62); }
.badge-muted { color: var(--muted); }
.warning-text { margin: 0.55rem 0 0; color: var(--gold-light); line-height: 1.48; font-size: 0.82rem; }
.region-check { margin: 0.45rem 0 0; color: var(--muted); font: 0.75rem/1.5 var(--mono); font-variant-numeric: tabular-nums; }
.metric-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 0.55rem; margin-top: 0.75rem; }
.summary-card .metric-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.metric {
  border: 1px solid var(--line);
  border-radius: 11px;
  padding: 0.62rem 0.68rem;
  background: rgba(18, 15, 29, 0.62);
  min-width: 0;
}
.metric span { display: block; color: var(--muted-2); font-size: 0.66rem; font-weight: 650; letter-spacing: 0.02em; margin-bottom: 0.22rem; }
.metric strong { color: var(--cream); font: 750 0.84rem var(--mono); font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
.metric:first-child { border-color: var(--line-strong); }
.metric:first-child strong { color: var(--gold-light); }
.plot-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1rem; margin-bottom: 1rem; }
.plot-card { padding: 0.95rem; margin-bottom: 0; }
.plot-card h2 { font-size: 1rem; }
.svg-plot, .schematic-svg {
  display: block;
  width: 100%;
  height: auto;
  border-radius: 14px;
  border: 1px solid var(--line);
  margin-top: 0.3rem;
  background: var(--card);
}
.svg-wrap { overflow-x: auto; border-radius: 14px; }
.two-col { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1rem; align-items: start; }
.two-col .card { margin-bottom: 0; }
.formula-chips { display: flex; flex-wrap: wrap; gap: 0.4rem; margin: 0.15rem 0 0.85rem; }
.formula-chip {
  display: inline-flex;
  align-items: baseline;
  gap: 0.36rem;
  padding: 0.3rem 0.55rem;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: rgba(27, 22, 43, 0.74);
  color: var(--gold-light);
  font: 0.73rem/1.35 var(--mono);
  font-variant-numeric: tabular-nums;
}
.formula-chip .chip-label { color: var(--gold); font: 800 0.58rem var(--sans); letter-spacing: 0.07em; text-transform: uppercase; }
.equation-box, .math-block {
  border: 1px solid var(--line);
  border-left: 3px solid var(--orange);
  border-radius: 10px;
  padding: 0.7rem 0.85rem;
  background: rgba(18, 15, 29, 0.72);
  color: var(--cream);
  font: 0.92rem/1.7 var(--math);
  font-variant-numeric: tabular-nums;
  overflow-x: auto;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.equation-box sub, .math-block sub { font-size: 0.7em; line-height: 0; }
.equation-label {
  color: var(--gold-light);
  font: 800 0.65rem var(--sans);
  text-transform: uppercase;
  letter-spacing: 0.08em;
  margin: 0.8rem 0 0.28rem;
}
.equation-list {
  margin: 0;
  padding: 0.55rem 0.75rem 0.55rem 1.35rem;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: rgba(18, 15, 29, 0.62);
  color: var(--cream);
  font: 0.79rem/1.7 var(--mono);
  font-variant-numeric: tabular-nums;
}
.equation-list li { margin-bottom: 0.28rem; }
.equation-list li:last-child { margin-bottom: 0; }
.summary-list { margin: 0.55rem 0 0; display: grid; gap: 0.38rem; }
.summary-list div { display: flex; justify-content: space-between; gap: 0.9rem; border-bottom: 1px solid rgba(253, 185, 19, 0.12); padding-bottom: 0.34rem; }
.summary-list div:last-child { border-bottom: 0; padding-bottom: 0; }
.summary-list dt { color: var(--muted-2); font-size: 0.74rem; }
.summary-list dd { margin: 0; color: var(--cream); font: 650 0.75rem var(--mono); font-variant-numeric: tabular-nums; text-align: right; overflow-wrap: anywhere; }
.delta-table { width: 100%; border-collapse: collapse; margin-top: 0.5rem; font-size: 0.74rem; }
.delta-table th {
  text-align: left;
  padding: 0.32rem 0.4rem;
  color: var(--gold);
  font-size: 0.64rem;
  font-weight: 800;
  letter-spacing: 0.05em;
  text-transform: uppercase;
  border-bottom: 1px solid var(--line);
}
.delta-table td { padding: 0.34rem 0.4rem; border-bottom: 1px solid rgba(253, 185, 19, 0.10); color: var(--cream); font-family: var(--mono); font-variant-numeric: tabular-nums; }
.delta-table th:not(:first-child), .delta-table td:not(:first-child) { text-align: right; }
.delta-table tr:last-child td { border-bottom: 0; }
.spice-summary { border-top: 1px dashed var(--line); margin-top: 0.85rem; padding-top: 0.75rem; }
.spice-summary h3 { margin-top: 0; }
details { margin-top: 0.15rem; }
details summary { cursor: pointer; color: var(--gold-light); font-weight: 700; font-size: 0.84rem; }
details summary:hover { color: var(--gold); }
details[open] summary { margin-bottom: 0.4rem; }
.qa-item { border-top: 1px solid rgba(253, 185, 19, 0.12); padding: 0.72rem 0 0.12rem; margin-top: 0.68rem; }
.qa-item:first-of-type { border-top: 0; }
.qa-item h3 { margin: 0 0 0.22rem; color: var(--cream); font-size: 0.86rem; }
.qa-th { color: var(--gold-light); font-weight: 700; }
.qa-en { color: var(--muted-2); font-size: 0.78rem; font-style: italic; margin: 0.1rem 0 0.3rem; }
.qa-answer { color: var(--muted); font-size: 0.8rem; line-height: 1.58; margin: 0; }
.qa-answer strong { color: var(--gold-light); }
.footer { margin-top: 1.3rem; color: #9a8ea9; font-size: 0.74rem; text-align: center; line-height: 1.55; }
.svg-plot text, .schematic-svg text { font-variant-numeric: tabular-nums; }
@media (max-width: 980px) {
  .layout, .plot-grid, .two-col { grid-template-columns: 1fr; }
  .field-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .metric-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 600px) {
  .shell { width: min(calc(100% - 1rem), 1160px); padding-top: 0.65rem; }
  .field-grid, .metric-grid { grid-template-columns: 1fr; }
  .card { padding: 0.9rem; border-radius: 14px; }
  .topline, .topbar { align-items: flex-start; }
  .brand { gap: 0.4rem; }
}
"""

def _ground_parts(x: int, y: int) -> list[str]:
    return [
        f'<line x1="{x - 16}" y1="{y}" x2="{x + 16}" y2="{y}" stroke="#FFE082" stroke-width="2.5"/>',
        f'<line x1="{x - 10}" y1="{y + 6}" x2="{x + 10}" y2="{y + 6}" stroke="#FFE082" stroke-width="2"/>',
        f'<line x1="{x - 5}" y1="{y + 12}" x2="{x + 5}" y2="{y + 12}" stroke="#FFE082" stroke-width="1.8"/>',
    ]


def _vertical_resistor(
    x: int,
    y_top: int,
    y_bottom: int,
    label: str,
    value: str,
    side: str = "right",
) -> list[str]:
    mid = (y_top + y_bottom) / 2
    x_label = x + 18 if side == "right" else x - 18
    anchor = "start" if side == "right" else "end"
    return [
        f'<rect data-component="{_esc(label)}" x="{x - 9}" y="{y_top}" width="18" '
        f'height="{y_bottom - y_top}" rx="2" fill="#1B162B" stroke="#FFE082" stroke-width="2"/>',
        f'<text x="{x_label}" y="{mid - 3:.1f}" fill="#FFF8E7" font-size="12" '
        f'font-weight="700" text-anchor="{anchor}" font-family="Consolas, monospace">{_esc(label)}</text>',
        f'<text x="{x_label}" y="{mid + 13:.1f}" fill="#FFE082" font-size="11" '
        f'text-anchor="{anchor}" font-family="Consolas, monospace">{_esc(value)}</text>',
    ]


def render_schematic_svg(result: Mapping[str, Any]) -> str:
    """Render a device-accurate DC schematic SVG for the active EE case."""

    case_id = str(result["case_id"])
    device = str(result["device_type"])
    bias = str(result["bias_type"])
    inputs = result["inputs"]
    nodes = result["nodes"]
    status = str(result["status"])
    vdd = float(inputs["vdd_v"])
    rd = float(inputs["rd_kohm"])
    rs = float(inputs["rs_kohm"]) if "rs_kohm" in inputs else 0.0

    parts: list[str] = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 760 420" width="760" height="420" '
        'role="img" aria-labelledby="lab06-schematic-title lab06-schematic-desc" '
        'class="schematic-svg" data-schematic="true" '
        f'data-case="{_esc(case_id)}" data-device="{_esc(device)}" '
        f'data-topology="{_esc(bias)}" data-status="{_esc(status)}">',
        '<title id="lab06-schematic-title">DC bias schematic for '
        f'{_esc(case_id)} · N-channel {_esc(device)} · {_esc(bias)}</title>',
        '<desc id="lab06-schematic-desc">'
        f'N-channel {_esc(device)} biased with {_esc(bias)}. '
        f'Drain resistor RD = {rd:.3f} kΩ; '
        + (
            f'source resistor RS = {rs:.3f} kΩ; '
            if bias in (SELF_BIAS, VOLTAGE_DIVIDER)
            else "source grounded; "
        )
        + f'gate connection matches the {_esc(bias)} equations.'
        '</desc>',
        '<rect x="0" y="0" width="760" height="420" rx="16" fill="#1B162B"/>',
        '<text x="26" y="30" fill="#F26522" font-size="17" font-weight="700" '
        f'font-family="Segoe UI, sans-serif">Circuit Schematic · {_esc(case_id)} · '
        f'N-channel {_esc(device)} · {_esc(bias)}</text>',
        '<text x="26" y="49" fill="#CBBFA9" font-size="11.5" '
        f'font-family="Segoe UI, sans-serif">Terminal reference: bottom rail = 0 V ground; '
        f'device labels G / D / S match the equations. Status: {_esc(status)}</text>',
    ]

    # VDD top rail and terminal.
    rail_left = 180 if bias == VOLTAGE_DIVIDER else 360
    parts.append(
        f'<line x1="{rail_left}" y1="72" x2="560" y2="72" stroke="#FFE082" stroke-width="2.5"/>'
    )
    parts.append('<circle cx="560" cy="72" r="5" fill="#F26522" stroke="#F26522" stroke-width="1.5"/>')
    parts.append(
        '<text x="548" y="57" fill="#FFF8E7" font-size="12" font-weight="700" '
        f'text-anchor="end" font-family="Consolas, monospace">VDD = +{vdd:.3f} V</text>'
    )

    # Drain branch with RD.
    parts.append('<line x1="360" y1="72" x2="360" y2="88" stroke="#FFE082" stroke-width="2.5"/>')
    if rd > 0.0:
        parts.extend(_vertical_resistor(360, 88, 146, "RD", f"{rd:.3f} kΩ"))
        parts.append('<line x1="360" y1="146" x2="360" y2="190" stroke="#FFE082" stroke-width="2.5"/>')
    else:
        parts.append('<line x1="360" y1="88" x2="360" y2="190" stroke="#FFE082" stroke-width="2.5"/>')
        parts.append(
            '<text x="378" y="134" fill="#FFE082" font-size="11" '
            'font-family="Consolas, monospace">RD = 0.000 kΩ (wire)</text>'
        )

    # Gate branch and topology-specific wiring.
    gate_terminal = (322, 226)
    if bias == FIXED_BIAS:
        vg = float(inputs["vg_v"])
        parts.append(
            f'<line x1="{gate_terminal[0]}" y1="226" x2="200" y2="226" '
            'stroke="#FFE082" stroke-width="2.5"/>'
        )
        parts.append('<line x1="200" y1="226" x2="200" y2="268" stroke="#FFE082" stroke-width="2.5"/>')
        parts.append('<circle cx="200" cy="286" r="18" fill="#1B162B" stroke="#F26522" stroke-width="2.2"/>')
        top_sign, bottom_sign = ("+", "-") if vg >= 0 else ("-", "+")
        parts.append(
            f'<text x="200" y="281" fill="#FFF8E7" font-size="13" font-weight="700" '
            f'text-anchor="middle" font-family="Consolas, monospace">{top_sign}</text>'
        )
        parts.append(
            f'<text x="200" y="300" fill="#FFF8E7" font-size="13" font-weight="700" '
            f'text-anchor="middle" font-family="Consolas, monospace">{bottom_sign}</text>'
        )
        parts.append('<line x1="200" y1="304" x2="200" y2="338" stroke="#FFE082" stroke-width="2.5"/>')
        parts.extend(_ground_parts(200, 338))
        parts.append(
            '<text x="228" y="282" fill="#FFE082" font-size="12" font-weight="700" '
            f'font-family="Consolas, monospace">VG = {vg:+.3f} V</text>'
        )
        parts.append(
            '<text x="228" y="299" fill="#CBBFA9" font-size="10.5" '
            'font-family="Segoe UI, sans-serif">fixed gate bias, IG ≈ 0</text>'
        )
    elif bias == SELF_BIAS:
        parts.append(
            f'<line x1="{gate_terminal[0]}" y1="226" x2="220" y2="226" '
            'stroke="#FFE082" stroke-width="2.5"/>'
        )
        parts.append('<line x1="220" y1="226" x2="220" y2="338" stroke="#FFE082" stroke-width="2.5"/>')
        parts.extend(_ground_parts(220, 338))
        parts.append(
            '<text x="236" y="212" fill="#FFE082" font-size="12" font-weight="700" '
            'font-family="Consolas, monospace">VG = 0 V · IG ≈ 0</text>'
        )
        parts.append(
            '<text x="236" y="229" fill="#CBBFA9" font-size="10.5" '
            'font-family="Segoe UI, sans-serif">gate grounded directly</text>'
        )
    elif bias == VOLTAGE_DIVIDER:
        parts.append(
            f'<line x1="{gate_terminal[0]}" y1="226" x2="180" y2="226" '
            'stroke="#FFE082" stroke-width="2.5"/>'
        )
        parts.append('<line x1="180" y1="72" x2="180" y2="92" stroke="#FFE082" stroke-width="2.5"/>')
        parts.extend(
            _vertical_resistor(
                180, 92, 158, "R1", f"{float(inputs['r1_kohm']):.3f} kΩ", side="left"
            )
        )
        parts.append('<line x1="180" y1="158" x2="180" y2="266" stroke="#FFE082" stroke-width="2.5"/>')
        parts.extend(
            _vertical_resistor(
                180, 266, 314, "R2", f"{float(inputs['r2_kohm']):.3f} kΩ", side="left"
            )
        )
        parts.append('<line x1="180" y1="314" x2="180" y2="338" stroke="#FFE082" stroke-width="2.5"/>')
        parts.extend(_ground_parts(180, 338))
        vg_node = nodes.get("vg_v")
        vg_text = "open" if vg_node is None else f"{float(vg_node):.3f} V"
        parts.append(
            '<text x="204" y="212" fill="#FFE082" font-size="11.5" font-weight="700" '
            f'font-family="Consolas, monospace">VG(divider) = {vg_text}</text>'
        )
        parts.append(
            '<text x="204" y="229" fill="#CBBFA9" font-size="10.5" '
            'font-family="Segoe UI, sans-serif">R1/R2 set VG; VGS = VG − ID·RS</text>'
        )
        parts.append(
            '<circle cx="180" cy="226" r="3.5" fill="#F26522" stroke="#F26522" stroke-width="1.2"/>'
        )
    else:  # Drain-to-gate feedback
        parts.append(
            f'<line x1="{gate_terminal[0]}" y1="226" x2="180" y2="226" '
            'stroke="#FFE082" stroke-width="2.5"/>'
        )
        parts.append(
            '<line x1="360" y1="166" x2="180" y2="166" stroke="#FFE082" stroke-width="2.5"/>'
        )
        parts.append('<line x1="180" y1="166" x2="180" y2="178" stroke="#FFE082" stroke-width="2.5"/>')
        parts.extend(
            _vertical_resistor(
                180, 178, 214, "RG", f"{float(inputs['rg_kohm']):.3f} kΩ", side="left"
            )
        )
        parts.append('<line x1="180" y1="214" x2="180" y2="226" stroke="#FFE082" stroke-width="2.5"/>')
        parts.append(
            '<circle cx="360" cy="166" r="3.5" fill="#F26522" stroke="#F26522" stroke-width="1.2"/>'
        )
        parts.append(
            '<text x="196" y="234" fill="#FFE082" font-size="11.5" font-weight="700" '
            'font-family="Consolas, monospace">RG = feedback, IG ≈ 0 → VG ≈ VD</text>'
        )

    # Transistor channel/source branch.
    parts.append('<line x1="360" y1="264" x2="360" y2="282" stroke="#FFE082" stroke-width="2.5"/>')
    if bias in (SELF_BIAS, VOLTAGE_DIVIDER) and rs > 0.0:
        parts.extend(_vertical_resistor(360, 282, 314, "RS", f"{rs:.3f} kΩ"))
        parts.append('<line x1="360" y1="314" x2="360" y2="338" stroke="#FFE082" stroke-width="2.5"/>')
    else:
        parts.append('<line x1="360" y1="282" x2="360" y2="338" stroke="#FFE082" stroke-width="2.5"/>')
        if bias in (SELF_BIAS, VOLTAGE_DIVIDER):
            parts.append(
                '<text x="378" y="310" fill="#FFE082" font-size="11" '
                'font-family="Consolas, monospace">RS = 0.000 kΩ (wire)</text>'
            )
    parts.extend(_ground_parts(360, 338))

    parts.append(
        f'<g data-device-symbol="{_esc(device)}" aria-label="{_esc(f"N-channel {device} symbol") }">'
    )
    if device == JFET:
        parts.append('<line x1="360" y1="192" x2="360" y2="264" stroke="#F26522" stroke-width="3.2"/>')
        parts.append('<line x1="322" y1="226" x2="344" y2="226" stroke="#F26522" stroke-width="2.4"/>')
        parts.append('<polygon points="358,226 342,219 342,233" fill="#F26522"/>')
        parts.append(
            '<text x="300" y="214" fill="#FFE082" font-size="12" font-weight="700" '
            'font-family="Consolas, monospace">G</text>'
        )
        parts.append(
            '<text x="372" y="184" fill="#FFE082" font-size="12" font-weight="700" '
            'font-family="Consolas, monospace">D</text>'
        )
        parts.append(
            '<text x="372" y="278" fill="#FFE082" font-size="12" font-weight="700" '
            'font-family="Consolas, monospace">S</text>'
        )
        parts.append(
            '<text x="400" y="204" fill="#FFF8E7" font-size="12.5" font-weight="700" '
            'font-family="Segoe UI, sans-serif">N-channel JFET</text>'
        )
        parts.append(
            '<text x="400" y="221" fill="#CBBFA9" font-size="10.5" '
            'font-family="Segoe UI, sans-serif">gate arrow points toward channel</text>'
        )
        symbol_note = (
            "JFET symbol: gate arrow points toward the channel (N-channel); "
            "no insulated gate plate. Gate-source junction is reverse-biased for VGS <= 0 V."
        )
    else:
        # Insulated gate plate, separated from the channel.
        parts.append('<line x1="342" y1="204" x2="342" y2="248" stroke="#F26522" stroke-width="3"/>')
        parts.append('<line x1="322" y1="226" x2="342" y2="226" stroke="#F26522" stroke-width="2.4"/>')
        if device == D_MOSFET:
            parts.append('<line x1="360" y1="192" x2="360" y2="264" stroke="#F26522" stroke-width="3.2"/>')
            symbol_note = (
                "d-MOSFET symbol: insulated gate, solid channel line (normally-on), "
                "N-channel substrate arrow pointing toward channel, body tied to source. "
                "The Shockley model accepts negative, zero, or positive VGS."
            )
            parts.append(
                '<text x="400" y="204" fill="#FFF8E7" font-size="12.5" font-weight="700" '
                'font-family="Segoe UI, sans-serif">N-channel d-MOSFET</text>'
            )
            parts.append(
                '<text x="400" y="221" fill="#CBBFA9" font-size="10.5" '
                'font-family="Segoe UI, sans-serif">depletion: solid channel, normally-on</text>'
            )
        else:
            for seg_top, seg_bottom in ((192, 210), (218, 239), (246, 264)):
                parts.append(
                    f'<line x1="360" y1="{seg_top}" x2="360" y2="{seg_bottom}" '
                    'stroke="#F26522" stroke-width="3.2"/>'
                )
            symbol_note = (
                "e-MOSFET symbol: insulated gate, broken channel line (normally-off), "
                "N-channel substrate arrow pointing toward channel, body tied to source. "
                "Conduction requires VGS > VT."
            )
            parts.append(
                '<text x="400" y="204" fill="#FFF8E7" font-size="12.5" font-weight="700" '
                'font-family="Segoe UI, sans-serif">N-channel e-MOSFET</text>'
            )
            parts.append(
                '<text x="400" y="221" fill="#CBBFA9" font-size="10.5" '
                'font-family="Segoe UI, sans-serif">enhancement: broken channel, normally-off</text>'
            )
        # Substrate/body arrow (N-channel arrow points toward the channel) tied to source.
        parts.append('<line x1="386" y1="242" x2="362" y2="242" stroke="#F26522" stroke-width="2.2"/>')
        parts.append('<polygon points="360,242 376,235 376,249" fill="#F26522"/>')
        parts.append('<line x1="386" y1="242" x2="386" y2="264" stroke="#FFE082" stroke-width="2"/>')
        parts.append('<line x1="386" y1="264" x2="360" y2="264" stroke="#FFE082" stroke-width="2"/>')
        parts.append(
            '<text x="300" y="214" fill="#FFE082" font-size="12" font-weight="700" '
            'font-family="Consolas, monospace">G</text>'
        )
        parts.append(
            '<text x="372" y="184" fill="#FFE082" font-size="12" font-weight="700" '
            'font-family="Consolas, monospace">D</text>'
        )
        parts.append(
            '<text x="372" y="278" fill="#FFE082" font-size="12" font-weight="700" '
            'font-family="Consolas, monospace">S</text>'
        )
    parts.append("</g>")
    parts.append(
        '<text x="26" y="398" fill="#CBBFA9" font-size="10.8" '
        f'font-family="Segoe UI, sans-serif">{_esc(symbol_note)}</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts)

def _clip_segment(
    p1: tuple[float, float],
    p2: tuple[float, float],
    x_min: float,
    x_max: float,
    y_min: float,
    y_max: float,
) -> tuple[tuple[float, float], tuple[float, float]] | None:
    """Liang-Barsky clip of a data-space segment to the plot rectangle."""

    x1, y1 = p1
    x2, y2 = p2
    dx = x2 - x1
    dy = y2 - y1
    checks = (
        (-dx, x1 - x_min),
        (dx, x_max - x1),
        (-dy, y1 - y_min),
        (dy, y_max - y1),
    )
    u1, u2 = 0.0, 1.0
    for p, q in checks:
        if abs(p) <= 1e-15:
            if q < 0.0:
                return None
            continue
        r = q / p
        if p < 0.0:
            if r > u2:
                return None
            if r > u1:
                u1 = r
        else:
            if r < u1:
                return None
            if r < u2:
                u2 = r
    return (
        (x1 + u1 * dx, y1 + u1 * dy),
        (x1 + u2 * dx, y1 + u2 * dy),
    )


def render_transfer_plot_svg(result: Mapping[str, Any]) -> str:
    """Plot A: device transfer characteristic × circuit bias line at Q."""

    case_id = str(result["case_id"])
    device = str(result["device_type"])
    bias = str(result["bias_type"])
    inputs = result["inputs"]
    nodes = result["nodes"]
    q = result["q_point"]
    status = str(result["status"])
    q_vgs = q["vgsq_v"]
    q_id = q["idq_ma"]
    q_vgs_f = None if q_vgs is None else float(q_vgs)
    q_id_f = None if q_id is None else float(q_id)

    if device == JFET:
        vp = float(inputs["vp_v"])
        low = vp
        if q_vgs_f is not None:
            low = min(low, q_vgs_f)
        span = max(abs(low), 1.0)
        x_min = low - 0.06 * span
        x_max = 0.0
    elif device == D_MOSFET:
        vp = float(inputs["vp_v"])
        low = vp
        if q_vgs_f is not None:
            low = min(low, q_vgs_f)
        high = max(0.0, q_vgs_f if q_vgs_f is not None else 0.0, 1.0)
        span = max(high - low, 1.0)
        x_min = low - 0.06 * span
        x_max = high + 0.06 * span
    else:
        vt = float(inputs["vt_v"])
        low_candidates = [0.0, vt - 1.0]
        high_candidates = [vt + 2.0, 1.0]
        if q_vgs_f is not None:
            low_candidates.append(q_vgs_f - 1.0)
            high_candidates.append(q_vgs_f + 1.25)
        x_min = min(low_candidates)
        x_max = max(high_candidates)
        span = max(x_max - x_min, 1.0)
        x_min -= 0.04 * span
        x_max += 0.04 * span

    sample_count = 161
    if device == JFET:
        sample_x = [x_min + (x_max - x_min) * i / (sample_count - 1) for i in range(sample_count)]
        sample_x[-1] = 0.0
    else:
        sample_x = [x_min + (x_max - x_min) * i / (sample_count - 1) for i in range(sample_count)]
    curve_points = [
        (vgs, device_current_ma(device, min(vgs, 0.0) if device == JFET else vgs, inputs))
        for vgs in sample_x
    ]
    max_curve_id = max((point[1] for point in curve_points), default=0.0)
    y_max = max(max_curve_id, q_id_f if q_id_f is not None else 0.0, 1.0) * 1.12
    y_min = 0.0

    width, height = 820, 470
    left, right, top, bottom = 78, 28, 68, 68
    plot_w = width - left - right
    plot_h = height - top - bottom

    def sx(value: float) -> float:
        return left + (value - x_min) / (x_max - x_min) * plot_w

    def sy(value: float) -> float:
        return top + plot_h - (value - y_min) / (y_max - y_min) * plot_h

    def xy(vgs: float, current: float) -> str:
        return f"{sx(vgs):.2f},{sy(current):.2f}"

    if q_vgs_f is None or q_id_f is None:
        desc = (
            f"Plot A for {case_id} ({device}, {bias}). Device transfer curve and "
            f"bias line; no Q-point is plotted because status is {status}."
        )
    else:
        desc = (
            f"Plot A for {case_id} ({device}, {bias}): {device} transfer curve and "
            f"circuit bias line intersect at Q-point VGSQ = {q_vgs_f:.3f} V, "
            f"IDQ = {q_id_f:.3f} mA; status {status}."
        )
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 820 470" width="820" height="470" '
        'role="img" aria-labelledby="lab06-plot-a-title lab06-plot-a-desc" '
        f'class="svg-plot" data-svg="plot-transfer" data-plot="transfer" data-case="{_esc(case_id)}">',
        f'<title id="lab06-plot-a-title">Plot A · Transfer Characteristic × Bias Line — '
        f'{_esc(case_id)} {_esc(device)} {_esc(bias)}</title>',
        f'<desc id="lab06-plot-a-desc">{_esc(desc)}</desc>',
        '<rect x="0" y="0" width="820" height="470" rx="16" fill="#1B162B"/>',
        '<text x="78" y="29" fill="#F26522" font-size="16.5" font-weight="700" '
        'font-family="Segoe UI, sans-serif">Plot A · Transfer Characteristic × Bias Line</text>',
        '<text x="78" y="48" fill="#CBBFA9" font-size="11.2" font-family="Segoe UI, sans-serif">'
        f'{_esc(case_id)} · {_esc(device)} · {_esc(bias)} · Q-point status: {_esc(status)}</text>',
    ]

    tick_count = 5
    for index in range(tick_count):
        fraction = index / (tick_count - 1)
        x_value = x_min + fraction * (x_max - x_min)
        y_value = y_min + fraction * (y_max - y_min)
        x_pos = sx(x_value)
        y_pos = sy(y_value)
        parts.append(
            f'<line x1="{x_pos:.2f}" y1="{top}" x2="{x_pos:.2f}" y2="{top + plot_h}" '
            'stroke="#F26522" stroke-opacity="0.16" stroke-width="1" stroke-dasharray="2 5"/>'
        )
        parts.append(
            f'<line x1="{left}" y1="{y_pos:.2f}" x2="{left + plot_w}" y2="{y_pos:.2f}" '
            'stroke="#F26522" stroke-opacity="0.16" stroke-width="1" stroke-dasharray="2 5"/>'
        )
        parts.append(
            f'<text x="{x_pos:.2f}" y="{top + plot_h + 19}" fill="#FFF8E7" font-size="10.5" '
            f'text-anchor="middle" font-family="Consolas, monospace">{_esc(_fmt_tick(x_value))}</text>'
        )
        parts.append(
            f'<text x="{left - 10}" y="{y_pos + 4:.2f}" fill="#FFF8E7" font-size="10.5" '
            f'text-anchor="end" font-family="Consolas, monospace">{_esc(_fmt_tick(y_value))}</text>'
        )

    parts.extend(
        [
            f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_h}" '
            'stroke="#F26522" stroke-width="1.5"/>',
            f'<line x1="{left}" y1="{top + plot_h}" x2="{left + plot_w}" y2="{top + plot_h}" '
            'stroke="#F26522" stroke-width="1.5"/>',
            f'<text x="{left + plot_w / 2:.2f}" y="{height - 18}" fill="#FFF8E7" '
            'font-size="13" font-weight="700" text-anchor="middle" '
            'font-family="Segoe UI, sans-serif">VGS (V)</text>',
            f'<text x="20" y="{top + plot_h / 2:.2f}" fill="#FFF8E7" font-size="13" '
            'font-weight="700" text-anchor="middle" '
            f'transform="rotate(-90 20 {top + plot_h / 2:.2f})" '
            'font-family="Segoe UI, sans-serif">ID (mA)</text>',
        ]
    )

    fill_coords = [xy(curve_points[0][0], 0.0)]
    fill_coords.extend(xy(vgs, current) for vgs, current in curve_points)
    fill_coords.append(xy(curve_points[-1][0], 0.0))
    parts.append(
        f'<polygon data-series="curve-fill" points="{" ".join(fill_coords)}" '
        'fill="#F26522" fill-opacity="0.08" stroke="none"/>'
    )
    parts.append(
        f'<polyline data-series="transfer-curve" points="{" ".join(xy(vgs, current) for vgs, current in curve_points)}" '
        'fill="none" stroke="#F26522" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>'
    )
    for vgs, current in curve_points[::8]:
        parts.append(
            f'<circle data-series="transfer-marker" cx="{sx(vgs):.2f}" cy="{sy(current):.2f}" '
            'r="2.1" fill="#FFE082" stroke="#F26522" stroke-width="0.7"/>'
        )

    # Bias line in the VGS-ID plane, clipped to the plot window.
    line_label = ""
    segment: tuple[tuple[float, float], tuple[float, float]] | None = None
    if bias == FIXED_BIAS:
        vg = float(inputs["vg_v"])
        line_label = f"Bias line: VGS = VG = {vg:.3f} V (fixed gate bias)"
        segment = _clip_segment((vg, y_min), (vg, y_max), x_min, x_max, y_min, y_max)
    elif bias == SELF_BIAS:
        rs = float(inputs["rs_kohm"])
        line_label = (
            f"Bias line: VGS = -ID * RS (RS = {rs:.3f} kΩ, gate grounded)"
            if rs > 0.0
            else "Bias line: VGS = 0 V (RS = 0 kΩ, gate grounded)"
        )
        if rs > 0.0:
            p1 = (x_min, -x_min / rs)
            p2 = (x_max, -x_max / rs)
            segment = _clip_segment(p1, p2, x_min, x_max, y_min, y_max)
        else:
            segment = _clip_segment((0.0, y_min), (0.0, y_max), x_min, x_max, y_min, y_max)
    elif bias == VOLTAGE_DIVIDER:
        rs = float(inputs["rs_kohm"])
        vg_val = nodes.get("vg_v")
        if vg_val is None:
            vg_val = result.get("derived_parameters", {}).get("divider_vg_v")
        if vg_val is None:
            vg_val = float(inputs["vdd_v"]) * float(inputs["r2_kohm"]) / (
                float(inputs["r1_kohm"]) + float(inputs["r2_kohm"])
            )
        vg = float(vg_val)
        line_label = (
            f"Bias line: VGS = VG - ID * RS (VG = {vg:.3f} V, RS = {rs:.3f} kΩ)"
            if rs > 0.0
            else f"Bias line: VGS = VG = {vg:.3f} V (RS = 0 kΩ)"
        )
        if rs > 0.0:
            p1 = (x_min, (vg - x_min) / rs)
            p2 = (x_max, (vg - x_max) / rs)
            segment = _clip_segment(p1, p2, x_min, x_max, y_min, y_max)
        else:
            segment = _clip_segment((vg, y_min), (vg, y_max), x_min, x_max, y_min, y_max)
    else:
        vdd = float(inputs["vdd_v"])
        rd = float(inputs["rd_kohm"])
        line_label = (
            f"Bias line: VGS = VDD - ID * RD (VDD = {vdd:.3f} V, RD = {rd:.3f} kΩ; "
            "VG ≈ VD for IG ≈ 0)"
            if rd > 0.0
            else f"Bias line: VGS = VDD = {vdd:.3f} V (RD = 0 kΩ)"
        )
        if rd > 0.0:
            p1 = (x_min, (vdd - x_min) / rd)
            p2 = (x_max, (vdd - x_max) / rd)
            segment = _clip_segment(p1, p2, x_min, x_max, y_min, y_max)
        else:
            segment = _clip_segment((vdd, y_min), (vdd, y_max), x_min, x_max, y_min, y_max)
    if segment is not None:
        (bx1, by1), (bx2, by2) = segment
        if abs(bx1 - bx2) <= 1e-9 and abs(by1 - by2) <= 1e-9:
            parts.append(
                f'<circle data-series="bias-line-point" cx="{sx(bx1):.2f}" cy="{sy(by1):.2f}" '
                f'r="4" fill="#FFE082" aria-label="{_esc(line_label)}"/>'
            )
        else:
            parts.append(
                f'<line data-series="bias-line" x1="{sx(bx1):.2f}" y1="{sy(by1):.2f}" '
                f'x2="{sx(bx2):.2f}" y2="{sy(by2):.2f}" stroke="#FFE082" stroke-width="2.2" '
                f'stroke-dasharray="8 5" aria-label="{_esc(line_label)}"/>'
            )

    if q_vgs_f is not None and q_id_f is not None:
        q_x = sx(q_vgs_f)
        q_y = sy(q_id_f)
        diamond = (
            f"{q_x:.2f},{q_y - 10:.2f} {q_x + 10:.2f},{q_y:.2f} "
            f"{q_x:.2f},{q_y + 10:.2f} {q_x - 10:.2f},{q_y:.2f}"
        )
        q_aria = (
            f"Transfer Plot Q-point ({status}): VGSQ = {q_vgs_f:.3f} V, "
            f"IDQ = {q_id_f:.3f} mA"
        )
        parts.append(
            f'<polygon data-series="q-point" data-plot="transfer" points="{diamond}" '
            f'fill="#FFE082" stroke="#F26522" stroke-width="2.2" aria-label="{_esc(q_aria)}"/>'
        )
        label_anchor = "end" if q_x > width - 300 else "start"
        label_x = q_x - 15 if label_anchor == "end" else q_x + 15
        label_y = max(top + 22, q_y - 16)
        parts.append(
            f'<text data-series="q-point-label" data-plot="transfer" x="{label_x:.2f}" '
            f'y="{label_y:.2f}" fill="#FFF8E7" font-size="11.5" font-weight="700" '
            f'text-anchor="{label_anchor}" font-family="Segoe UI, sans-serif">'
            f'{_esc(f"Q ({status}): VGSQ = {q_vgs_f:.3f} V, IDQ = {q_id_f:.3f} mA")}</text>'
        )
    else:
        parts.append(
            f'<text x="{left + 18}" y="{top + 26}" fill="#FFB86B" font-size="12" '
            f'font-weight="700" font-family="Segoe UI, sans-serif">'
            f'{_esc(f"No Q-point plotted: {status}")}</text>'
        )

    parts.append("</svg>")
    return "\n".join(parts)


def render_load_line_svg(result: Mapping[str, Any]) -> str:
    """Plot B: DC drain load line VDS-ID with Q(VDSQ, IDQ), separate axes."""

    case_id = str(result["case_id"])
    device = str(result["device_type"])
    bias = str(result["bias_type"])
    inputs = result["inputs"]
    q = result["q_point"]
    status = str(result["status"])
    q_vds = q["vdsq_v"]
    q_id = q["idq_ma"]
    q_vds_f = None if q_vds is None else float(q_vds)
    q_id_f = None if q_id is None else float(q_id)

    vdd = float(inputs["vdd_v"])
    rd = float(inputs["rd_kohm"])
    rs = float(inputs["rs_kohm"]) if bias in (SELF_BIAS, VOLTAGE_DIVIDER) else 0.0
    total_r = rd + rs

    x_min = 0.0
    if q_vds_f is not None and q_vds_f < 0.0:
        x_min = q_vds_f * 1.1
    x_max = max(vdd, q_vds_f if q_vds_f is not None else vdd, 1.0) * 1.06
    if x_max <= x_min:
        x_max = x_min + 1.0
    if total_r > 0.0:
        id_intercept = vdd / total_r
        y_max = max(id_intercept, q_id_f if q_id_f is not None else 0.0, 1.0) * 1.14
    else:
        y_max = max(q_id_f if q_id_f is not None else 0.0, 1.0) * 1.2
    y_min = 0.0

    width, height = 820, 470
    left, right, top, bottom = 78, 28, 68, 68
    plot_w = width - left - right
    plot_h = height - top - bottom

    def sx(value: float) -> float:
        return left + (value - x_min) / (x_max - x_min) * plot_w

    def sy(value: float) -> float:
        return top + plot_h - (value - y_min) / (y_max - y_min) * plot_h

    if q_vds_f is None or q_id_f is None:
        desc = (
            f"Plot B for {case_id}: DC drain load line on VDS (V) and ID (mA) axes; "
            f"no Q-point is plotted because status is {status}."
        )
    else:
        desc = (
            f"Plot B for {case_id}: DC drain load line on separate VDS (V) and ID (mA) "
            f"axes with Q-point VDSQ = {q_vds_f:.3f} V, IDQ = {q_id_f:.3f} mA; status {status}."
        )
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 820 470" width="820" height="470" '
        'role="img" aria-labelledby="lab06-plot-b-title lab06-plot-b-desc" '
        f'class="svg-plot" data-svg="plot-load-line" data-plot="drain-load" data-case="{_esc(case_id)}">',
        f'<title id="lab06-plot-b-title">Plot B · DC Drain Load Line + Q — '
        f'{_esc(case_id)} {_esc(device)} {_esc(bias)}</title>',
        f'<desc id="lab06-plot-b-desc">{_esc(desc)}</desc>',
        '<rect x="0" y="0" width="820" height="470" rx="16" fill="#1B162B"/>',
        '<text x="78" y="29" fill="#F26522" font-size="16.5" font-weight="700" '
        'font-family="Segoe UI, sans-serif">Plot B · DC Drain Load Line + Q</text>',
        '<text x="78" y="48" fill="#CBBFA9" font-size="11.2" font-family="Segoe UI, sans-serif">'
        f'{_esc(case_id)} · VDS–ID plane (separate from VGS–ID Plot A) · '
        f'Q status: {_esc(status)}</text>',
    ]

    tick_count = 5
    for index in range(tick_count):
        fraction = index / (tick_count - 1)
        x_value = x_min + fraction * (x_max - x_min)
        y_value = y_min + fraction * (y_max - y_min)
        x_pos = sx(x_value)
        y_pos = sy(y_value)
        parts.append(
            f'<line x1="{x_pos:.2f}" y1="{top}" x2="{x_pos:.2f}" y2="{top + plot_h}" '
            'stroke="#F26522" stroke-opacity="0.16" stroke-width="1" stroke-dasharray="2 5"/>'
        )
        parts.append(
            f'<line x1="{left}" y1="{y_pos:.2f}" x2="{left + plot_w}" y2="{y_pos:.2f}" '
            'stroke="#F26522" stroke-opacity="0.16" stroke-width="1" stroke-dasharray="2 5"/>'
        )
        parts.append(
            f'<text x="{x_pos:.2f}" y="{top + plot_h + 19}" fill="#FFF8E7" font-size="10.5" '
            f'text-anchor="middle" font-family="Consolas, monospace">{_esc(_fmt_tick(x_value))}</text>'
        )
        parts.append(
            f'<text x="{left - 10}" y="{y_pos + 4:.2f}" fill="#FFF8E7" font-size="10.5" '
            f'text-anchor="end" font-family="Consolas, monospace">{_esc(_fmt_tick(y_value))}</text>'
        )

    parts.extend(
        [
            f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_h}" '
            'stroke="#F26522" stroke-width="1.5"/>',
            f'<line x1="{left}" y1="{top + plot_h}" x2="{left + plot_w}" y2="{top + plot_h}" '
            'stroke="#F26522" stroke-width="1.5"/>',
            f'<text x="{left + plot_w / 2:.2f}" y="{height - 18}" fill="#FFF8E7" '
            'font-size="13" font-weight="700" text-anchor="middle" '
            'font-family="Segoe UI, sans-serif">VDS (V)</text>',
            f'<text x="20" y="{top + plot_h / 2:.2f}" fill="#FFF8E7" font-size="13" '
            'font-weight="700" text-anchor="middle" '
            f'transform="rotate(-90 20 {top + plot_h / 2:.2f})" '
            'font-family="Segoe UI, sans-serif">ID (mA)</text>',
        ]
    )

    # DC drain load line: VDS = VDD - ID*(RD + RS), plotted on VDS-ID axes.
    if total_r > 0.0:
        line_label = (
            f"DC drain load line: VDS = VDD - ID*(RD + RS) = {vdd:.3f} V - "
            f"ID*(RD + RS), with RD + RS = {total_r:.3f} kΩ"
        )
        segment = _clip_segment((vdd, 0.0), (0.0, vdd / total_r), x_min, x_max, y_min, y_max)
    else:
        line_label = (
            f"DC drain load line: VDS = VDD = {vdd:.3f} V (RD + RS = 0 kΩ, vertical line)"
        )
        segment = _clip_segment((vdd, y_min), (vdd, y_max), x_min, x_max, y_min, y_max)
    if segment is not None:
        (lx1, ly1), (lx2, ly2) = segment
        if abs(lx1 - lx2) <= 1e-9 and abs(ly1 - ly2) <= 1e-9:
            parts.append(
                f'<circle data-series="drain-load-line-point" cx="{sx(lx1):.2f}" '
                f'cy="{sy(ly1):.2f}" r="4" fill="#FFE082" aria-label="{_esc(line_label)}"/>'
            )
        else:
            parts.append(
                f'<line data-series="drain-load-line" x1="{sx(lx1):.2f}" y1="{sy(ly1):.2f}" '
                f'x2="{sx(lx2):.2f}" y2="{sy(ly2):.2f}" stroke="#FFE082" stroke-width="2.5" '
                f'stroke-dasharray="9 5" aria-label="{_esc(line_label)}"/>'
            )

    if q_vds_f is not None and q_id_f is not None:
        q_x = sx(q_vds_f)
        q_y = sy(q_id_f)
        diamond = (
            f"{q_x:.2f},{q_y - 10:.2f} {q_x + 10:.2f},{q_y:.2f} "
            f"{q_x:.2f},{q_y + 10:.2f} {q_x - 10:.2f},{q_y:.2f}"
        )
        q_aria = (
            f"Drain-load Q-point ({status}): VDSQ = {q_vds_f:.3f} V, "
            f"IDQ = {q_id_f:.3f} mA"
        )
        parts.append(
            f'<polygon data-series="q-point" data-plot="drain-load" points="{diamond}" '
            f'fill="#FFE082" stroke="#F26522" stroke-width="2.2" aria-label="{_esc(q_aria)}"/>'
        )
        label_anchor = "end" if q_x > width - 300 else "start"
        label_x = q_x - 15 if label_anchor == "end" else q_x + 15
        label_y = max(top + 22, q_y - 16)
        parts.append(
            f'<text data-series="q-point-label" data-plot="drain-load" x="{label_x:.2f}" '
            f'y="{label_y:.2f}" fill="#FFF8E7" font-size="11.5" font-weight="700" '
            f'text-anchor="{label_anchor}" font-family="Segoe UI, sans-serif">'
            f'{_esc(f"Q ({status}): VDSQ = {q_vds_f:.3f} V, IDQ = {q_id_f:.3f} mA")}</text>'
        )
    else:
        parts.append(
            f'<text x="{left + 18}" y="{top + 26}" fill="#FFB86B" font-size="12" '
            f'font-weight="700" font-family="Segoe UI, sans-serif">'
            f'{_esc(f"No Q-point plotted: {status}")}</text>'
        )

    parts.append("</svg>")
    return "\n".join(parts)

def _mode_nav(active: str) -> str:
    lab5_active = active == "lab5"
    lab6_active = active == "lab6"
    lab5_attrs = ' class="mode-link active" aria-current="page"' if lab5_active else ' class="mode-link"'
    lab6_attrs = ' class="mode-link active" aria-current="page"' if lab6_active else ' class="mode-link"'
    return (
        '<nav class="mode-nav" aria-label="Lab mode switcher" data-mode-nav="true">'
        f'<a{lab5_attrs} href="/" data-mode-link="lab5">'
        'Lab 05 · JFET Transfer &amp; Self-Bias</a>'
        f'<a{lab6_attrs} href="/?mode=lab6" data-mode-link="lab6">'
        'Lab 06 · FET Bias &amp; Q-Point</a>'
        '</nav>'
    )


def _render_page(title: str, body: str, active_mode: str = "lab6") -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{_esc(title)}</title>
  <style>{LAB06_PAGE_CSS}</style>
</head>
<body data-mode="{_esc(active_mode)}">
  <div class="shell">
    <header class="hero">
      <div class="topline">
        <div class="eyebrow">ENG29 2121 · Lab 06 · EE01–EE09 · N-channel DC</div>
        {_mode_nav("lab6")}
      </div>
      <h1>FET Bias &amp; Q-Point Analyzer</h1>
      <p class="lede">Analyze JFET, d-MOSFET, and e-MOSFET DC bias circuits (EE01–EE09) from live inputs: Q-point, node voltages, load line, transfer intersection, equation breakdown, and model-validity checks.</p>
      <div class="chips">
        <span>Units: V · kΩ · mA · K in mA/V²</span>
        <span>Transfer curve × bias line → Q(VGSQ, IDQ)</span>
        <span>Drain load line → Q(VDSQ, IDQ)</span>
        <span>ER-01 live recompute · ER-02 validity guard</span>
      </div>
    </header>
    {body}
    <footer class="footer">Lab 06 extension · Lab 05 baseline and CLI remain available · Every result is recalculated from the current inputs; no result is cached.</footer>
  </div>
</body>
</html>"""


_FIELD_LABELS = {
    "idss_ma": "IDSS (mA)",
    "vp_v": "VP = VGS(off) (V)",
    "vt_v": "VT (V)",
    "k_ma_v2": "K (mA/V²)",
    "vdd_v": "VDD (V)",
    "rd_kohm": "RD (kΩ)",
    "rs_kohm": "RS (kΩ)",
    "vg_v": "VG = VGS gate bias (V)",
    "r1_kohm": "R1 (kΩ)",
    "r2_kohm": "R2 (kΩ)",
    "rg_kohm": "RG (kΩ)",
}

_FIELD_PLACEHOLDERS = {
    "idss_ma": "e.g. 8",
    "vp_v": "e.g. -4",
    "vt_v": "e.g. 2",
    "k_ma_v2": "e.g. 1",
    "vdd_v": "e.g. 15",
    "rd_kohm": "e.g. 2",
    "rs_kohm": "e.g. 1",
    "vg_v": "e.g. -2 / 1 / 4",
    "r1_kohm": "e.g. 400",
    "r2_kohm": "e.g. 100",
    "rg_kohm": "e.g. 1000",
}


def _field_hint(field_name: str, device: str, case_id: str) -> str:
    if field_name == "idss_ma":
        return "IDSS > 0 mA"
    if field_name == "vp_v":
        return "VP < 0 V; IDSS(1 − VGS/VP)² for VGS > VP"
    if field_name == "vt_v":
        return "VT > 0 V; cutoff when VGS ≤ VT"
    if field_name == "k_ma_v2":
        return "K > 0 mA/V²; ID = K(VGS − VT)²"
    if field_name == "vdd_v":
        return "VDD ≥ 0 V"
    if field_name == "rd_kohm":
        return "RD ≥ 0 kΩ"
    if field_name == "rs_kohm":
        return "RS ≥ 0 kΩ source feedback resistor"
    if field_name == "vg_v":
        if device == JFET:
            return "VG ≤ 0 V (N-channel JFET, reverse-biased gate)"
        if device == D_MOSFET:
            return "VG may be negative, zero, or positive for d-MOSFET"
        return "VG compared with VT; VG ≤ VT gives CUTOFF"
    if field_name == "r1_kohm":
        return "R1 from VDD to gate; divider VG = VDD·R2/(R1+R2)"
    if field_name == "r2_kohm":
        return "R2 from gate to ground; R1 + R2 > 0"
    if field_name == "rg_kohm":
        return "RG ≥ 0 kΩ; IG ≈ 0 so ideal DC VG ≈ VD"
    return FIELD_META[field_name][2]


def _render_field(case_id: str, field_name: str, values: Mapping[str, str]) -> str:
    meta = CASES[case_id]
    device = str(meta["device_type"])
    value = _esc(values.get(field_name, ""))
    label = _esc(_FIELD_LABELS[field_name])
    hint = _esc(_field_hint(field_name, device, case_id))
    placeholder = _esc(_FIELD_PLACEHOLDERS[field_name])
    return f"""
            <label class="field" for="lab06-{field_name}">
              <span class="label-text">{label}</span>
              <input id="lab06-{field_name}" name="{field_name}" type="text" inputmode="decimal" placeholder="{placeholder}" value="{value}" required>
              <span class="hint">{hint}</span>
            </label>"""


def _render_lab06_form(case_id: str, values: Mapping[str, str]) -> str:
    meta = CASES[case_id]
    device = str(meta["device_type"])
    bias = str(meta["bias_type"])
    case_inputs = meta["inputs"]
    device_fields = [f for f in case_inputs if f in ("idss_ma", "vp_v", "vt_v", "k_ma_v2")]
    circuit_fields = [f for f in case_inputs if f not in device_fields]
    options = "\n".join(
        f'<option value="{cid}"{" selected" if cid == case_id else ""}>'
        f'{_esc(CASES[cid]["short_label"])}</option>'
        for cid in CASE_ORDER
    )
    device_legend = (
        "Device · N-channel JFET / d-MOSFET · Shockley model"
        if device in (JFET, D_MOSFET)
        else "Device · N-channel e-MOSFET · threshold square law"
    )
    device_note = {
        JFET: "JFET: IDSS > 0 mA, VP < 0 V; gate-source junction requires VGS ≤ 0 V.",
        D_MOSFET: "d-MOSFET: IDSS > 0 mA, VP < 0 V; VGS may be negative (depletion), zero, or positive (enhancement).",
        E_MOSFET: "e-MOSFET: VT > 0 V, K > 0 mA/V²; ID = K(VGS − VT)² only when VGS > VT, otherwise CUTOFF.",
    }[device]
    circuit_note = {
        FIXED_BIAS: "Source grounded: VS = 0 V and VGS = VG (gate bias supply).",
        SELF_BIAS: "Gate grounded: VG = 0 V and IG ≈ 0, so VGS = −ID·RS.",
        VOLTAGE_DIVIDER: "Ideal gate current ≈ 0: VG = VDD·R2/(R1+R2) and VGS = VG − ID·RS; note VG ≠ VGSQ.",
        FEEDBACK_BIAS: "Drain-to-gate RG with IG ≈ 0: VG ≈ VD and VGS = VDD − ID·RD (source grounded).",
    }[bias]
    device_html = "\n".join(_render_field(case_id, f, values) for f in device_fields)
    circuit_html = "\n".join(_render_field(case_id, f, values) for f in circuit_fields)

    return f"""
    <section class="card form-card" id="lab6-form" aria-labelledby="lab06-input-heading">
      <h2 id="lab06-input-heading">Circuit &amp; Device Inputs</h2>
      <p class="sub">Selected case: <strong>{_esc(meta["short_label"])}</strong> — {_esc(meta["summary"])} Enter fixed-unit numbers only; unit text is rejected inside the fields.</p>
      <form class="case-picker" method="get" action="/#lab6-form" autocomplete="off" aria-label="Choose Lab 06 case">
        <input type="hidden" name="mode" value="lab6">
        <label class="field" for="lab06-case-select">
          <span class="label-text">Case / device · bias topology</span>
          <select id="lab06-case-select" name="case">{options}</select>
          <span class="hint">EE01–EE09 are supported. Loading a case fills its reference/default preset.</span>
        </label>
        <button class="secondary" type="submit">Load case preset</button>
      </form>
      <form action="/analyze" method="post" autocomplete="off" aria-label="Lab 06 analysis form">
        <input type="hidden" name="mode" value="lab6">
        <input type="hidden" name="case_id" value="{_esc(case_id)}">
        <fieldset>
          <legend>{_esc(device_legend)}</legend>
          <p class="sub">{_esc(device_note)}</p>
          <div class="field-grid">{device_html}
          </div>
        </fieldset>
        <fieldset>
          <legend>Circuit · {_esc(bias)}</legend>
          <p class="sub">{_esc(circuit_note)}</p>
          <div class="field-grid">{circuit_html}
          </div>
        </fieldset>
        <div class="form-actions">
          <button type="submit">Analyze Q-point &amp; plots</button>
          <span class="form-note">ER-01: every submit recalculates from live inputs. Units: V · kΩ · mA · K in mA/V².</span>
        </div>
      </form>
    </section>"""


def _render_presets(active_case: str) -> str:
    buttons = "\n".join(
        f'<a class="preset-btn{" active" if cid == active_case else ""}" '
        f'href="/?mode=lab6&amp;case={cid}#lab6-form" data-preset="{cid}"'
        + (' aria-current="page"' if cid == active_case else "")
        + f'>{_esc(CASES[cid]["short_label"])}</a>'
        for cid in CASE_ORDER
    )
    return f"""
    <section class="card preset-card" aria-labelledby="lab06-preset-heading">
      <h2 id="lab06-preset-heading">Reference Presets · EE01–EE09</h2>
      <p class="sub">Click a preset to load its topology and reference values. EE02, EE03, EE04, EE06, EE07, EE08, EE09 use the Lab 06 common reference inputs; EE01 and EE05 use sensible documented defaults.</p>
      <div class="preset-bar">{buttons}</div>
    </section>"""


def _render_guardrails(spice_status: Mapping[str, Any] | None = None) -> str:
    status = dict(spice_status) if spice_status is not None else ngspice_status()
    badge = _spice_badge_html(bool(status.get("available")), None)
    version_html = ""
    if status.get("available") and status.get("version"):
        version_html = f'<p class="form-note">ngspice: {_esc(status["version"])}</p>'
    else:
        version_html = f'<p class="form-note">{_esc(status.get("message", "Analytical fallback active."))}</p>'
    return f"""
    <aside class="card side-card" aria-labelledby="lab06-guardrail-heading">
      <h2 id="lab06-guardrail-heading">Lab 06 Guardrails</h2>
      {badge}
      {version_html}
      <ul class="check-list">
        <li><strong>Device equations:</strong> JFET / d-MOSFET use Shockley ID = IDSS(1 − VGS/VP)² with IDSS &gt; 0 mA, VP &lt; 0 V; e-MOSFET uses ID = K(VGS − VT)² only for VGS &gt; VT, with VT &gt; 0 V, K &gt; 0 mA/V².</li>
        <li><strong>Model scope:</strong> JFET requires VGS ≤ 0 V; d-MOSFET accepts negative, zero, or positive VGS; e-MOSFET reports CUTOFF when VGS ≤ VT.</li>
        <li><strong>ER-01 live recompute:</strong> changing VDD, RD, RS, gate bias, divider resistors, RG, or device parameters immediately changes the computed Q-point and graphs. Nothing is cached.</li>
        <li><strong>ER-02 validity:</strong> MODEL_VALID requires a conducting physical root and VDS ≥ VGS − VP (JFET/d-MOSFET) or VDS ≥ VGS − VT (e-MOSFET). Cutoff, NO_PHYSICAL_ROOT, or failed saturation never claims MODEL_VALID.</li>
        <li><strong>Physical root:</strong> nonlinear bias equations are solved by bracketing the valid VGS range so non-physical quadratic roots are rejected.</li>
        <li><strong>Feedback bias:</strong> RG is accepted and reported; with ideal gate current IG ≈ 0, RG has no DC voltage drop, so VG ≈ VD.</li>
        <li><strong>ngspice fallback:</strong> ngspice comparison is optional; the analytical solver is always authoritative when ngspice is unavailable or fails.</li>
        <li><strong>Units:</strong> fixed V, kΩ, mA, and K in mA/V²; voltage drops use mA·kΩ = V.</li>
      </ul>
    </aside>"""


def render_lab06_index(case_id: str | None = None) -> str:
    try:
        normalized = normalize_case_id(case_id) if case_id else DEFAULT_CASE
    except ValueError:
        normalized = DEFAULT_CASE
    values = _preset_strings(normalized)
    body = f"""
    {_render_presets(normalized)}
    <div class="layout">
      {_render_lab06_form(normalized, values)}
      {_render_guardrails()}
    </div>
    <section class="card">
      <h2>How the Two Graphs Answer Different Questions</h2>
      <p class="sub">Plot A solves the device equation together with the circuit bias relation in the VGS–ID plane. Plot B is a separate VDS–ID construction: it checks the DC drain load line and plots the resulting Q(VDSQ, IDQ). Shockley/square-law transfer curves are never mixed onto the drain load-line axes.</p>
    </section>
    {_render_learning_qa()}"""
    return _render_page("Lab 06 · FET Bias & Q-Point Analyzer", body)


def render_lab06_error(error: str, payload: Mapping[str, Any]) -> str:
    case_id = DEFAULT_CASE
    values = _preset_strings(DEFAULT_CASE)
    try:
        resolved = resolve_case_id(payload)
        case_id = resolved
        values = _raw_values(resolved, payload)
        # Preserve blanks on error instead of silently filling missing fields.
        for key in CASES[case_id]["inputs"]:
            values.setdefault(key, "")
    except ValueError:
        pass
    body = f"""
    {_render_presets(case_id)}
    <div class="alert alert-error" role="alert">
      <strong>Input error:</strong>
      <span class="error-text">{_esc(error)}</span>
    </div>
    <div class="layout">
      {_render_lab06_form(case_id, values)}
      {_render_guardrails()}
    </div>"""
    return _render_page("Input error · Lab 06 FET Bias & Q-Point Analyzer", body)

def _metric(label: str, value: Any, unit: str = "") -> str:
    if value is None:
        text = "N/A"
    else:
        try:
            text = f"{float(value):.3f}" + (f" {unit}" if unit else "")
        except (TypeError, ValueError):
            text = str(value) + (f" {unit}" if unit else "")
    return f'<div class="metric"><span>{_esc(label)}</span><strong>{_esc(text)}</strong></div>'


def _render_input_summary(result: Mapping[str, Any]) -> str:
    case_id = str(result["case_id"])
    inputs = result["inputs"]
    rows = [
        '<div><dt>Case</dt><dd>'
        f'{_esc(case_id)} · {_esc(result["device_type"])} · {_esc(result["bias_type"])}</dd></div>'
    ]
    for field_name in CASES[case_id]["inputs"]:
        _label, unit, _hint = FIELD_META[field_name]
        value = float(inputs[field_name])
        rows.append(
            f'<div><dt>{_esc(_FIELD_LABELS[field_name])}</dt>'
            f'<dd>{value:.3f} {_esc(unit)}</dd></div>'
        )
    derived = result.get("derived_parameters", {})
    if "divider_vg_v" in derived:
        rows.append(
            '<div><dt>Derived divider VG</dt>'
            f'<dd>{float(derived["divider_vg_v"]):.3f} V</dd></div>'
        )
    if result["bias_type"] == FEEDBACK_BIAS:
        rows.append(
            '<div><dt>RG ideal-gate effect</dt>'
            '<dd>IG ≈ 0 → no DC drop; VG ≈ VD</dd></div>'
        )
    return f'<dl class="summary-list">{"".join(rows)}</dl>'


def _render_equations(result: Mapping[str, Any]) -> str:
    eq = result["equations"]
    node_items = "".join(f"<li>{_esc(line)}</li>" for line in eq.get("node_equations", []))
    return f"""
    <section class="card" aria-labelledby="lab06-equations-heading">
      <h2 id="lab06-equations-heading">Equation Breakdown &amp; Substitution</h2>
      <p class="sub">Every line below is derived from the same current input set, with units carried explicitly. <span class="unit-badge">V</span> <span class="unit-badge">kΩ</span> <span class="unit-badge">mA</span> <span class="unit-badge">mA/V²</span></p>
      <div class="equation-label">Device transfer equation</div>
      <div class="equation-box">{_esc(eq.get("device_equation", ""))}</div>
      <div class="equation-label">Circuit bias relation</div>
      <div class="equation-box">{_esc(eq.get("bias_equation", ""))}</div>
      <div class="equation-label">Numeric substitution</div>
      <div class="equation-box">{_esc(eq.get("device_substitution", ""))}
{_esc(eq.get("bias_substitution", ""))}</div>
      <div class="equation-label">Node-voltage checks</div>
      <ul class="equation-list">{node_items}</ul>
      <div class="equation-label">Operating-region / model-validity check</div>
      <div class="equation-box">{_esc(eq.get("region_check", ""))}</div>
      <div class="equation-label">Physical-root selection</div>
      <div class="equation-box">{_esc(eq.get("physical_root", ""))}</div>
    </section>"""


def _render_model_check(result: Mapping[str, Any]) -> str:
    warning = result.get("warning")
    warning_html = (
        f'<p class="warning-text"><strong>Warning:</strong> {_esc(warning)}</p>'
        if warning
        else '<p class="form-note">No model-validity warning for this operating point.</p>'
    )
    return f"""
    <section class="card">
      <h2>Model Check &amp; Physical Root</h2>
      <dl class="summary-list">
        <div><dt>Operating status</dt><dd>{_esc(result["status"])}</dd></div>
        <div><dt>MODEL_VALID</dt><dd>{"Yes" if result["model_valid"] else "No"}</dd></div>
        <div><dt>Region</dt><dd>{_esc(result["region"])}</dd></div>
        <div><dt>Saturation check</dt><dd>{_esc(result["equations"].get("region_check", ""))}</dd></div>
        <div><dt>Validity rule</dt><dd>{_esc(result["root_note"])}</dd></div>
      </dl>
      {warning_html}
    </section>"""


def _render_spice_card(spice: Mapping[str, Any]) -> str:
    status = str(spice.get("status", "UNAVAILABLE"))
    available = bool(spice.get("available"))
    if status == "MATCH":
        badge = '<span class="badge badge-ok">ngspice · MATCH</span>'
    elif status == "MISMATCH":
        badge = '<span class="badge badge-warn">ngspice · MISMATCH</span>'
    elif status == "ERROR":
        badge = '<span class="badge badge-warn">ngspice error · analytical fallback</span>'
    elif status == "SKIPPED":
        badge = '<span class="badge badge-muted">ngspice comparison skipped</span>'
    else:
        badge = '<span class="badge badge-muted">Analytical fallback · ngspice unavailable</span>'
    details = ""
    if spice.get("differences"):
        diffs = spice["differences"]
        tol = spice.get("tolerances") or {}
        rows = "".join(
            f'<div><dt>{_esc(key)}</dt><dd>Δ = {float(value):+.4f} '
            f'(tol {float(tol.get(key, 0.0)):.4f})</dd></div>'
            for key, value in diffs.items()
        )
        details += f'<dl class="summary-list">{rows}</dl>'
    if spice.get("spice"):
        sp = spice["spice"]
        details += (
            f'<p class="form-note">SPICE Q-point: IDQ = {float(sp["idq_ma"]):.3f} mA · '
            f'VGSQ = {float(sp["vgsq_v"]):.3f} V · VDSQ = {float(sp["vdsq_v"]):.3f} V</p>'
        )
    netlist = spice.get("netlist", "")
    netlist_html = (
        '<details><summary>Generated ngspice DC netlist</summary>'
        f'<div class="equation-box">{_esc(netlist)}</div></details>'
        if netlist
        else ""
    )
    return f"""
    <section class="card" data-spice-status="{_esc(status)}">
      <h2>ngspice Comparison</h2>
      <div class="status-row">{badge}</div>
      <p class="form-note" data-ngspice-message="true">{_esc(spice.get("message", ""))}</p>
      <dl class="summary-list">
        <div><dt>Backend shown</dt><dd>{_esc(spice.get("backend", "analytical_fallback"))}</dd></div>
        <div><dt>Comparison status</dt><dd>{_esc(status)}</dd></div>
        <div><dt>Analytical solver</dt><dd>Always used for displayed Q-point</dd></div>
      </dl>
      {details}
      {netlist_html}
    </section>"""


def _render_learning_qa() -> str:
    qa = [
        (
            "จุดตัด Transfer Characteristic กับ Bias Line ให้ผลทางวิศวกรรมอะไร?",
            "What does the intersection of the transfer characteristic and bias line give in engineering terms?",
            "จุดตัดคือคำตอบร่วมของสมการอุปกรณ์ (ID–VGS) กับสมการไบอัสของวงจร จึงให้จุดทำงาน Q ที่มี VGSQ และ IDQ ค่าเดียวกันทั้งสองสมการ จากนั้นนำไปคำนวณ VDSQ และตรวจว่าอยู่ในบริเวณอิ่มตัวหรือไม่",
            "The intersection is the simultaneous solution of the device transfer equation and the circuit bias relation. It gives the quiescent point (VGSQ, IDQ) satisfied by both, which then determines VDSQ and whether the device is in saturation.",
        ),
        (
            "เหตุใด e-MOSFET ต้องพิจารณา VT และวงจร Gate Bias ต่างจาก JFET?",
            "Why must an e-MOSFET account for VT and gate bias differently from a JFET?",
            "e-MOSFET เป็นอุปกรณ์ normally-off จึงต้องมี VGS > VT จึงจะนำกระแส และใช้ ID = K(VGS − VT)² แทน Shockley ส่วน JFET เป็น normally-on ที่มี IDSS และ VP < 0 ทำงานในช่วง VGS ≤ 0 V แรงดันเกตจึงต้องออกแบบให้เกิน VT สำหรับ e-MOSFET แต่ต้องไม่ทำให้เกต–ซอร์สของ JFET forward bias",
            "An e-MOSFET is normally-off: it conducts only when VGS > VT and follows ID = K(VGS − VT)², not the JFET Shockley curve. A JFET is normally-on with IDSS and VP < 0 and requires VGS ≤ 0 V. Thus gate bias must exceed VT for an e-MOSFET while avoiding forward-biasing the JFET gate-source junction.",
        ),
        (
            "การเปลี่ยน RS ส่งผลต่อเส้น Bias และ Q อย่างไร?",
            "How does changing RS affect the bias line and Q-point?",
            "ใน Self-Bias เส้นไบอัส VGS = −ID·RS จะชันขึ้นเมื่อ RS เพิ่ม (ความชัน −1/RS) จุดตัดเลื่อนไปทาง IDQ ลดลงและ VGSQ เป็นลบมากขึ้น ใน Voltage Divider เส้น VGS = VG − ID·RS ก็ชันขึ้นเช่นกัน ทำให้ IDQ และ VGSQ ลดลงตาม แล้ว VDSQ เพิ่มขึ้น (VDD − ID(RD+RS)); ควรตรวจว่ายังอยู่ในช่วงอิ่มตัวหรือไม่",
            "In self-bias the line VGS = −ID·RS becomes steeper as RS increases (slope −1/RS), so the intersection moves to a lower IDQ and a more negative VGSQ. In voltage-divider bias the line VGS = VG − ID·RS also steepens, reducing IDQ and VGSQ and increasing VDSQ = VDD − ID(RD+RS); check that saturation still holds.",
        ),
        (
            "Feedback Bias และ Self-Bias ต่างกันอย่างไรในการกำหนด VGS?",
            "How do feedback bias and self-bias differ in setting VGS?",
            "Self-Bias อ้างเกตลงกราวด์ (VG = 0) และใช้ resistor ที่ซอร์สให้ VGS = −ID·RS ส่วน Drain-to-Gate Feedback ต่อ RG จากเดรนมาเกต โดย IG ≈ 0 ทำให้ VG ≈ VD = VDD − ID·RD ดังนั้น VGS จึงขึ้นกับแรงดันเดรน/กระแสเดรน ไม่ใช่แรงดันตกคร่อม RS (และ RG ไม่ทำให้แรงดันตกในอุดมคติ)",
            "Self-bias grounds the gate (VG = 0) and uses the source resistor so VGS = −ID·RS. Drain-to-gate feedback connects RG from drain to gate; with IG ≈ 0, VG ≈ VD = VDD − ID·RD, so VGS is set by the drain voltage/current rather than a source resistor drop. RG causes no ideal DC drop.",
        ),
        (
            "เพราะเหตุใดผล Q จากสมการเดียวอาจไม่ใช่ Q ที่ใช้งานได้จริง?",
            "Why might a Q-point from a single equation not be a usable operating point?",
            "สมการอุปกรณ์ เช่น Shockley หรือ square-law อธิบายเฉพาะช่วงอิ่มตัวและสมมติฐานอุดมคติ ต้องแก้ร่วมกับสมการไบอัส เลือกรากทางฟิสิกส์ และตรวจ VDS ≥ VGS − VP (JFET/d-MOSFET) หรือ VDS ≥ VGS − VT (e-MOSFET) หากอุปกรณ์อยู่ใน cutoff ไม่มีรากทางฟิสิกส์ หรือ VDS ต่ำเกินไป (ohmic/triode) คำตอบนั้นเป็นเพียงค่าทดลองและต้องรายงาน CUTOFF/SATURATION_WARNING/NO_PHYSICAL_ROOT ไม่ใช่ MODEL_VALID",
            "A device equation such as Shockley or square-law describes only the saturation region under ideal assumptions. It must be solved together with the bias relation, the physical root selected, and the region checked: VDS ≥ VGS − VP for JFET/d-MOSFET or VDS ≥ VGS − VT for e-MOSFET. In cutoff, with no physical root, or when VDS is too low (ohmic/triode), the result is only a trial and must be reported as CUTOFF/SATURATION_WARNING/NO_PHYSICAL_ROOT, never MODEL_VALID.",
        ),
    ]
    items = []
    for index, (q_th, q_en, a_th, a_en) in enumerate(qa, 1):
        items.append(
            f'<div class="qa-item" data-qa="{index}">'
            f'<h3><span class="qa-th">ข้อ {index}: {_esc(q_th)}</span></h3>'
            f'<p class="qa-en">{_esc(q_en)}</p>'
            f'<p class="qa-answer"><strong>ไทย:</strong> {_esc(a_th)}<br>'
            f'<strong>English:</strong> {_esc(a_en)}</p></div>'
        )
    return f"""
    <section class="card" aria-labelledby="lab06-qa-heading">
      <h2 id="lab06-qa-heading">Section 10 · Learning Q&amp;A</h2>
      <details id="learning-qa">
        <summary>คำถามสรุปการเรียนรู้ 5 ข้อ · Section 10 Learning Q&amp;A (Thai / English)</summary>
        {"".join(items)}
      </details>
    </section>"""


def _render_results_section(result: Mapping[str, Any]) -> str:
    status = str(result["status"])
    warning_html = (
        f'<p class="warning-text"><strong>Warning:</strong> {_esc(result["warning"])}</p>'
        if result.get("warning")
        else ""
    )
    q = result["q_point"]
    nodes = result["nodes"]
    region_check = result["equations"].get("region_check", "")
    spice = result.get("spice") or {}
    spice_badge = ""
    if spice:
        spice_status = str(spice.get("status", "UNAVAILABLE"))
        if spice_status == "MATCH":
            spice_badge = '<span class="badge badge-ok">ngspice · MATCH</span>'
        elif spice_status in ("MISMATCH", "ERROR"):
            spice_badge = f'<span class="badge badge-warn">ngspice · {_esc(spice_status)}</span>'
        else:
            spice_badge = '<span class="badge badge-muted">Analytical fallback · ngspice unavailable</span>'

    return f"""
    <div class="alert {_status_class(status)}" role="status" data-result-case="{_esc(result["case_id"])}">
      <div class="status-row">
        <span class="status-pill">{_esc(status)}</span>
        <strong>{_esc(result["case_id"])} · {_esc(result["case_title"])}</strong>
        <span class="unit-badge">{_esc(result["device_type"])}</span>
        <span class="unit-badge">{_esc(result["bias_type"])}</span>
        {spice_badge}
      </div>
      {warning_html}
      <p class="region-check">Operating-region check: {_esc(region_check)}</p>
      <p class="region-check">MODEL_VALID = {"YES" if result["model_valid"] else "NO"} · Region: {_esc(result["region"])}</p>
    </div>

    <section class="card" aria-labelledby="lab06-q-heading">
      <h2 id="lab06-q-heading">Q-Point &amp; Node Voltages</h2>
      <p class="sub">{_esc(result["case_summary"])} All values are calculated from the current input set.</p>
      <div class="metric-grid">
        {_metric("Drain current IDQ", q["idq_ma"], "mA")}
        {_metric("Gate-source voltage VGSQ", q["vgsq_v"], "V")}
        {_metric("Drain-source voltage VDSQ", q["vdsq_v"], "V")}
        {_metric("VDS = VD − VS", nodes["vds_v"], "V")}
        {_metric("Gate node VG", nodes["vg_v"], "V")}
        {_metric("Source node VS", nodes["vs_v"], "V")}
        {_metric("Drain node VD", nodes["vd_v"], "V")}
        {_metric("Saturation limit", result["saturation_check"]["limit_v"], "V")}
      </div>
      <p class="region-check">Validity: {_esc(result["root_note"])}</p>
    </section>

    <div class="plot-grid">
      <section class="card plot-card" aria-labelledby="plot-a-heading">
        <h2 id="plot-a-heading">Plot A · Transfer Characteristic × Bias Line</h2>
        <p class="sub">VGS (V) vs ID (mA). The Q-point marks the intersection of the device transfer curve and the circuit bias relation at (VGSQ, IDQ) = ({_esc("N/A" if q["vgsq_v"] is None else f"{float(q['vgsq_v']):.3f} V")}, {_esc("N/A" if q["idq_ma"] is None else f"{float(q['idq_ma']):.3f} mA")}).</p>
        <div class="svg-wrap">{render_transfer_plot_svg(result)}</div>
      </section>
      <section class="card plot-card" aria-labelledby="plot-b-heading">
        <h2 id="plot-b-heading">Plot B · DC Drain Load Line + Q</h2>
        <p class="sub">VDS (V) vs ID (mA), a separate plane from Plot A. The Q-point sits on the drain load line at (VDSQ, IDQ) = ({_esc("N/A" if q["vdsq_v"] is None else f"{float(q['vdsq_v']):.3f} V")}, {_esc("N/A" if q["idq_ma"] is None else f"{float(q['idq_ma']):.3f} mA")}).</p>
        <div class="svg-wrap">{render_load_line_svg(result)}</div>
      </section>
    </div>

    <section class="card" aria-labelledby="lab06-schematic-heading">
      <h2 id="lab06-schematic-heading">Device-Accurate Schematic</h2>
      <p class="sub">Symbol and wiring match the selected N-channel device family and EE topology. JFET uses a gate arrow on the channel; MOSFETs use an insulated gate and body arrow, with solid channel for d-MOSFET and broken channel for e-MOSFET.</p>
      <div class="svg-wrap">{render_schematic_svg(result)}</div>
    </section>

    {_render_equations(result)}

    <div class="two-col">
      <section class="card" aria-labelledby="lab06-inputs-heading">
        <h2 id="lab06-inputs-heading">Inputs Used</h2>
        <p class="sub">Only topology-relevant inputs are shown and used in the solve.</p>
        {_render_input_summary(result)}
      </section>
      {_render_model_check(result)}
    </div>

    {_render_spice_card(spice)}

    {_render_learning_qa()}"""


def render_lab06_results(
    result: Mapping[str, Any], payload: Mapping[str, Any]
) -> str:
    case_id = str(result["case_id"])
    values: dict[str, str] = {}
    for field_name in CASES[case_id]["inputs"]:
        raw = _lookup(payload, _FIELD_ALIASES[field_name])
        if raw is None or (isinstance(raw, str) and raw.strip() == ""):
            values[field_name] = _fmt_input(result["inputs"][field_name])
        else:
            values[field_name] = str(raw)
    body = f"""
    {_render_presets(case_id)}
    <div class="layout">
      {_render_lab06_form(case_id, values)}
      {_render_guardrails()}
    </div>
    {_render_results_section(result)}"""
    return _render_page(
        f"Lab 06 Results · {case_id} · FET Bias & Q-Point Analyzer", body
    )


def presets_payload() -> dict[str, Any]:
    """Return JSON-serialisable Lab 06 case metadata and reference presets."""

    return {
        "lab": "Lab 06",
        "cases": [
            {
                "case_id": meta["case_id"],
                "device_type": meta["device_type"],
                "bias_type": meta["bias_type"],
                "title": meta["title"],
                "summary": meta["summary"],
                "inputs": list(meta["inputs"]),
                "preset": dict(meta["preset"]),
                "preset_note": meta.get("preset_note"),
            }
            for meta in list_cases()
        ],
    }




