"""Lightweight standard-library web interface for the Lab 05 JFET analyzer.

The web layer is intentionally thin: every request parses fixed-unit inputs,
runs the existing Shockley transfer model and DC self-bias solver, and renders
the result directly. No result is hardcoded, persisted, or cached.

Routes
------
GET  /              HTML input form
POST /analyze       HTML results page (form-encoded or JSON body)
POST /api/analyze   JSON analysis response
GET  /api/health    JSON health check

Run with ``python -m jfet_analyzer.web``.
"""

from __future__ import annotations

import argparse
import html
import json
import math
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any, Mapping
from urllib.parse import parse_qs
from wsgiref.simple_server import WSGIRequestHandler, make_server

from . import lab06_web
from .spice_bridge import ngspice_status
from .transfer import (
    CUTOFF,
    DEFAULT_VGS_STEP,
    SHOCKLEY,
    calculate_transfer_curve,
    evaluate_transfer_point,
)
from src.self_bias import solve_self_bias

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000
MAX_BODY_BYTES = 64 * 1024
HTML_CONTENT_TYPE = "text/html; charset=utf-8"
JSON_CONTENT_TYPE = "application/json; charset=utf-8"

# Form/API field name -> (aliases, display name, display unit)
_INPUT_FIELDS: tuple[tuple[str, tuple[str, ...], str, str, bool], ...] = (
    ("idss_ma", ("idss_ma", "idss"), "IDSS", "mA", False),
    ("vp_v", ("vp_v", "vp"), "VP", "V", False),
    ("vgs_v", ("vgs_v", "vgs"), "VGS", "V", True),
    ("vdd_v", ("vdd_v", "vdd"), "VDD", "V", False),
    ("rd_kohm", ("rd_kohm", "rd"), "RD", "kΩ", False),
    ("rs_kohm", ("rs_kohm", "rs"), "RS", "kΩ", False),
)


class WebInputError(ValueError):
    """Raised for malformed HTTP payloads or missing form fields."""


@dataclass(frozen=True)
class Lab05Inputs:
    """Parsed fixed-unit inputs for one Lab 05 web request."""

    idss_ma: float
    vp_v: float
    vgs_v: float | None
    vdd_v: float
    rd_kohm: float
    rs_kohm: float


def _normalise_error(message: str) -> str:
    """Use the same explicit kΩ unit in web messages as in the web UI."""

    return message.replace("kOhm", "kΩ")


def analyze_lab05(
    idss_ma: float,
    vp_v: float,
    vdd_v: float,
    rd_kohm: float,
    rs_kohm: float,
    vgs_v: float | None = None,
) -> dict[str, Any]:
    """Run the real Lab 05 solver and return a JSON-serialisable result."""

    idss_ma = float(idss_ma)
    vp_v = float(vp_v)
    vdd_v = float(vdd_v)
    rd_kohm = float(rd_kohm)
    rs_kohm = float(rs_kohm)
    if vgs_v is not None:
        vgs_v = float(vgs_v)

    try:
        points = calculate_transfer_curve(idss_ma, vp_v)
        test_point = (
            evaluate_transfer_point(vgs_v, idss_ma, vp_v)
            if vgs_v is not None
            else None
        )
        bias = solve_self_bias(idss_ma, vp_v, vdd_v, rd_kohm, rs_kohm)
    except ValueError as exc:
        raise ValueError(_normalise_error(str(exc))) from None

    transfer_payload = [
        {
            "vgs_v": point.vgs_v,
            "id_ma": point.id_ma,
            "status": point.status,
        }
        for point in points
    ]
    test_point_payload = (
        {
            "vgs_v": test_point.vgs_v,
            "id_ma": test_point.id_ma,
            "status": test_point.status,
        }
        if test_point is not None
        else None
    )

    if bias.rs_kohm > 0.0:
        id_at_vp_ma: float | None = -bias.vp_v / bias.rs_kohm
    else:
        id_at_vp_ma = None

    return {
        "inputs": {
            "idss_ma": idss_ma,
            "vp_v": vp_v,
            "vgs_v": vgs_v,
            "vdd_v": vdd_v,
            "rd_kohm": rd_kohm,
            "rs_kohm": rs_kohm,
        },
        "transfer": {
            "points": transfer_payload,
            "point_count": len(transfer_payload),
            "start_v": points[0].vgs_v,
            "stop_v": points[-1].vgs_v,
            "step_v": DEFAULT_VGS_STEP,
        },
        "test_point": test_point_payload,
        "self_bias": {
            "idss_ma": bias.idss_ma,
            "vp_v": bias.vp_v,
            "vdd_v": bias.vdd_v,
            "rd_kohm": bias.rd_kohm,
            "rs_kohm": bias.rs_kohm,
            "idq_ma": bias.idq_ma,
            "vgsq_v": bias.vgsq_v,
            "vdsq_v": bias.vdsq_v,
            "saturation_limit_v": bias.saturation_limit_v,
            "saturation_margin_v": bias.saturation_margin_v,
            "saturated": bias.saturated,
            "status": bias.status,
            "warning": bias.warning,
        },
        "load_line": {
            "equation": "VGS = -ID * RS",
            "gate_voltage_v": 0.0,
            "gate_current": "≈ 0",
            "rs_kohm": bias.rs_kohm,
            "id_at_vp_ma": id_at_vp_ma,
            "id_at_zero_vgs_ma": 0.0,
        },
    }


def _lookup(payload: Mapping[str, Any], names: tuple[str, ...]) -> Any:
    for name in names:
        if name in payload:
            return payload[name]
    return None


def _parse_number(
    raw: Any,
    name: str,
    unit: str,
    *,
    optional: bool = False,
) -> float | None:
    if raw is None or (isinstance(raw, str) and raw.strip() == ""):
        if optional:
            return None
        raise WebInputError(f"{name} ({unit}) is required; enter a numeric value.")
    if isinstance(raw, bool):
        raise WebInputError(f"{name} ({unit}) must be a number without unit text.")
    if isinstance(raw, (int, float)):
        value = float(raw)
    elif isinstance(raw, str):
        text = raw.strip()
        try:
            value = float(text)
        except ValueError:
            raise WebInputError(
                f"{name} ({unit}) must be a number without unit text."
            ) from None
    else:
        raise WebInputError(f"{name} ({unit}) must be a number without unit text.")
    if not math.isfinite(value):
        raise WebInputError(f"{name} ({unit}) must be a finite number.")
    return value


def parse_lab05_inputs(payload: Mapping[str, Any]) -> Lab05Inputs:
    """Parse fixed-unit form or JSON values into strongly typed inputs."""

    values: dict[str, float | None] = {}
    for field, aliases, name, unit, optional in _INPUT_FIELDS:
        values[field] = _parse_number(
            _lookup(payload, aliases),
            name,
            unit,
            optional=optional,
        )
    return Lab05Inputs(
        idss_ma=float(values["idss_ma"]),
        vp_v=float(values["vp_v"]),
        vgs_v=values["vgs_v"],
        vdd_v=float(values["vdd_v"]),
        rd_kohm=float(values["rd_kohm"]),
        rs_kohm=float(values["rs_kohm"]),
    )


def _raw_form_values(payload: Mapping[str, Any]) -> dict[str, str]:
    values: dict[str, str] = {}
    for field, aliases, _name, _unit, _optional in _INPUT_FIELDS:
        raw = _lookup(payload, aliases)
        values[field] = "" if raw is None else str(raw)
    return values


PAGE_CSS = """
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
  --ok: #8ce99a;
  --warn: #ffb86b;
  --danger: #ff8a7a;
  --mono: "Cascadia Code", "Consolas", "SFMono-Regular", monospace;
  --sans: "Segoe UI", "Inter", system-ui, -apple-system, sans-serif;
}
* { box-sizing: border-box; }
html { color-scheme: dark; }
body {
  margin: 0;
  min-height: 100vh;
  font-family: var(--sans);
  color: var(--cream);
  background:
    radial-gradient(circle at 12% 0%, rgba(242, 101, 34, 0.20), transparent 34rem),
    radial-gradient(circle at 92% 12%, rgba(253, 185, 19, 0.12), transparent 30rem),
    linear-gradient(160deg, var(--bg), var(--bg-2) 55%, #0d0a16);
}
.shell { width: min(1120px, calc(100% - 2rem)); margin: 0 auto; padding: 2rem 0 3rem; }
.hero { padding: 1rem 0 1.7rem; }
.hero-top { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 0.7rem; align-items: center; }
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
}
.mode-link:hover { border-color: var(--gold); }
.mode-link.active, .mode-link[aria-current="page"] {
  color: #1a0d08;
  background: linear-gradient(135deg, var(--gold), var(--orange));
  border-color: transparent;
}
.eyebrow {
  color: var(--gold-light);
  font-size: 0.78rem;
  font-weight: 700;
  letter-spacing: 0.18em;
  text-transform: uppercase;
}
h1 {
  margin: 0.35rem 0 0.45rem;
  color: var(--gold);
  font-size: clamp(1.85rem, 4vw, 2.9rem);
  line-height: 1.08;
  text-shadow: 0 0 24px rgba(242, 101, 34, 0.35);
}
.lede { margin: 0; max-width: 46rem; color: var(--muted); font-size: 1.02rem; }
.chips { display: flex; flex-wrap: wrap; gap: 0.5rem; margin-top: 1rem; }
.chips span {
  border: 1px solid var(--line);
  border-radius: 999px;
  padding: 0.3rem 0.68rem;
  color: var(--gold-light);
  background: rgba(27, 22, 43, 0.74);
  font-size: 0.8rem;
}
.layout { display: grid; grid-template-columns: minmax(0, 1.55fr) minmax(280px, 0.85fr); gap: 1rem; align-items: start; }
.card {
  background: linear-gradient(180deg, rgba(36, 27, 58, 0.94), rgba(27, 22, 43, 0.96));
  border: 1px solid var(--line);
  border-radius: 18px;
  padding: 1.25rem;
  margin-bottom: 1rem;
  box-shadow: 0 18px 48px rgba(0, 0, 0, 0.28);
}
.card h2 { margin: 0 0 0.35rem; color: var(--gold); font-size: 1.12rem; }
.card .sub { margin: 0 0 1rem; color: var(--muted); font-size: 0.86rem; }
form { margin: 0; }
fieldset { border: 0; margin: 0 0 1rem; padding: 0; }
legend {
  margin-bottom: 0.65rem;
  color: var(--gold-light);
  font-size: 0.8rem;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}
.field-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0.8rem; }
.field { display: flex; flex-direction: column; gap: 0.32rem; }
.label-text { color: var(--cream); font-size: 0.88rem; font-weight: 650; }
.label-text em { color: var(--muted); font-style: normal; font-weight: 400; font-size: 0.76rem; }
.field input {
  width: 100%;
  border: 1px solid var(--line-strong);
  border-radius: 10px;
  background: #120f1d;
  color: var(--cream);
  padding: 0.62rem 0.7rem;
  font: 600 0.98rem var(--mono);
  outline: none;
  transition: border-color 120ms ease, box-shadow 120ms ease;
}
.field input::placeholder { color: #756b86; font-weight: 400; }
.field input:focus { border-color: var(--gold); box-shadow: 0 0 0 3px rgba(253, 185, 19, 0.16); }
.hint { color: #a99db7; font-size: 0.72rem; }
.form-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 0.8rem; margin-top: 0.25rem; }
button {
  border: 0;
  border-radius: 11px;
  padding: 0.75rem 1.15rem;
  color: #1a0d08;
  background: linear-gradient(135deg, var(--gold), var(--orange));
  font: 800 0.92rem var(--sans);
  cursor: pointer;
  box-shadow: 0 10px 26px rgba(242, 101, 34, 0.26);
}
button:hover { filter: brightness(1.06); }
.form-note { color: var(--muted); font-size: 0.8rem; }
.check-list { margin: 0.6rem 0 0; padding: 0; list-style: none; display: grid; gap: 0.65rem; }
.check-list li { position: relative; padding-left: 1.1rem; color: var(--muted); font-size: 0.85rem; line-height: 1.45; }
.check-list li::before { content: "◆"; position: absolute; left: 0; top: 0; color: var(--orange); font-size: 0.68rem; }
.check-list strong { color: var(--gold-light); }
.alert {
  border-radius: 16px;
  padding: 1rem 1.15rem;
  margin-bottom: 1rem;
  border: 1px solid var(--line-strong);
  background: rgba(27, 22, 43, 0.96);
}
.alert-error { border-color: rgba(255, 138, 122, 0.62); background: rgba(74, 24, 28, 0.58); }
.alert-error strong { color: var(--danger); }
.alert-error .error-text { color: var(--cream); }
.status-ok { border-color: rgba(140, 233, 154, 0.52); background: linear-gradient(135deg, rgba(23, 62, 43, 0.72), rgba(27, 22, 43, 0.96)); }
.status-warn { border-color: rgba(255, 184, 107, 0.62); background: linear-gradient(135deg, rgba(86, 42, 18, 0.76), rgba(27, 22, 43, 0.96)); }
.status-row { display: flex; flex-wrap: wrap; align-items: center; gap: 0.7rem; }
.status-pill {
  display: inline-block;
  border-radius: 999px;
  padding: 0.28rem 0.66rem;
  font: 800 0.74rem var(--mono);
  letter-spacing: 0.06em;
  color: #10160f;
  background: var(--ok);
}
.status-warn .status-pill { background: var(--warn); color: #241304; }
.warning-text { margin: 0.65rem 0 0; color: var(--gold-light); line-height: 1.45; }
.saturation-check { margin: 0.65rem 0 0; color: var(--muted); font: 0.84rem var(--mono); }
.metric-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 0.75rem; margin-top: 0.85rem; }
.metric-grid.three { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.metric {
  border: 1px solid var(--line);
  border-radius: 13px;
  padding: 0.8rem;
  background: rgba(18, 15, 29, 0.62);
}
.metric span { display: block; color: #a99db7; font-size: 0.72rem; margin-bottom: 0.3rem; }
.metric strong { color: var(--cream); font: 700 0.86rem var(--mono); }
.check-line { margin: 0.9rem 0 0; color: var(--gold-light); font: 0.84rem var(--mono); }
.plot-card { overflow: hidden; }
.jfet-plot { display: block; width: 100%; height: auto; border-radius: 14px; border: 1px solid var(--line); margin-top: 0.4rem; }
.two-col { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 1rem; }
.summary-list { margin: 0.7rem 0 0; display: grid; gap: 0.55rem; }
.summary-list div { display: flex; justify-content: space-between; gap: 1rem; border-bottom: 1px solid rgba(253, 185, 19, 0.12); padding-bottom: 0.45rem; }
.summary-list div:last-child { border-bottom: 0; padding-bottom: 0; }
.summary-list dt { color: #a99db7; font-size: 0.78rem; }
.summary-list dd { margin: 0; color: var(--cream); font: 0.8rem var(--mono); text-align: right; }
details summary { cursor: pointer; color: var(--gold-light); font-weight: 700; }
.table-wrap { max-height: 24rem; overflow: auto; margin-top: 0.8rem; border: 1px solid var(--line); border-radius: 12px; }
table { width: 100%; border-collapse: collapse; font: 0.8rem var(--mono); }
th, td { padding: 0.45rem 0.7rem; text-align: right; border-bottom: 1px solid rgba(253, 185, 19, 0.10); }
th { position: sticky; top: 0; background: #1b162b; color: var(--gold); text-align: right; }
th:last-child, td:last-child { text-align: left; }
tbody tr:last-child td { border-bottom: 0; }
tbody tr:hover { background: rgba(253, 185, 19, 0.06); }
.footer { margin-top: 1.4rem; color: #9a8ea9; font-size: 0.78rem; text-align: center; }
@media (max-width: 900px) {
  .layout { grid-template-columns: 1fr; }
  .field-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .metric-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .two-col { grid-template-columns: 1fr; }
}
@media (max-width: 560px) {
  .shell { width: min(calc(100% - 1rem), 1120px); padding-top: 1rem; }
  .field-grid, .metric-grid, .metric-grid.three { grid-template-columns: 1fr; }
  .card { padding: 1rem; border-radius: 14px; }
}
"""


def _esc(value: Any) -> str:
    return html.escape(str(value), quote=True)


def _render_layout(title: str, body: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{_esc(title)}</title>
  <style>{PAGE_CSS}</style>
</head>
<body data-mode="lab5">
  <div class="shell">
    <header class="hero">
      <div class="hero-top">
        <div class="eyebrow">ENG29 2121 · Lab 05</div>
        <nav class="mode-nav" aria-label="Lab mode switcher" data-mode-nav="true">
          <a class="mode-link active" href="/" data-mode-link="lab5" aria-current="page">Lab 05 · JFET Transfer &amp; Self-Bias</a>
          <a class="mode-link" href="/?mode=lab6" data-mode-link="lab6">Lab 06 · FET Bias &amp; Q-Point</a>
        </nav>
      </div>
      <h1>SUT Arcane JFET Analyzer</h1>
      <p class="lede">N-channel JFET transfer characteristic and DC self-bias Q-point from the Shockley model.</p>
      <div class="chips">
        <span>VP = VGS(off) &lt; 0</span>
        <span>Gate grounded · IG ≈ 0</span>
        <span>Explicit units · mA · kΩ · V</span>
      </div>
    </header>
    {body}
    <footer class="footer">Lab 05 baseline web app · Every result is calculated from the existing solver on each request; nothing is cached. Lab 06 is available from the mode switcher.</footer>
  </div>
</body>
</html>"""


def _render_form(form_values: Mapping[str, Any]) -> str:
    def value(name: str) -> str:
        raw = form_values.get(name, "")
        return _esc("" if raw is None else raw)

    return f"""
    <section class="card form-card" aria-labelledby="input-heading">
      <h2 id="input-heading">Circuit &amp; Device Inputs</h2>
      <p class="sub">Enter fixed-unit numbers only. Unit text such as mA, V, or kΩ is not accepted inside the fields.</p>
      <form action="/analyze" method="post" autocomplete="off">
        <fieldset>
          <legend>N-channel JFET · Shockley model</legend>
          <div class="field-grid">
            <label class="field" for="idss_ma">
              <span class="label-text">IDSS (mA)</span>
              <input id="idss_ma" name="idss_ma" type="text" inputmode="decimal" placeholder="e.g. 8" value="{value('idss_ma')}" required>
              <span class="hint">IDSS must be &gt; 0 mA</span>
            </label>
            <label class="field" for="vp_v">
              <span class="label-text">VP = VGS(off) (V)</span>
              <input id="vp_v" name="vp_v" type="text" inputmode="decimal" placeholder="e.g. -4" value="{value('vp_v')}" required>
              <span class="hint">VP must be &lt; 0 V</span>
            </label>
            <label class="field" for="vgs_v">
              <span class="label-text">VGS (V) <em>optional test point</em></span>
              <input id="vgs_v" name="vgs_v" type="text" inputmode="decimal" placeholder="e.g. -2 (blank skips)" value="{value('vgs_v')}">
              <span class="hint">VGS must be ≤ 0 V; blank skips the test point</span>
            </label>
          </div>
        </fieldset>
        <fieldset>
          <legend>DC self-bias circuit · gate grounded</legend>
          <div class="field-grid">
            <label class="field" for="vdd_v">
              <span class="label-text">VDD (V)</span>
              <input id="vdd_v" name="vdd_v" type="text" inputmode="decimal" placeholder="e.g. 15" value="{value('vdd_v')}" required>
              <span class="hint">VDD must be ≥ 0 V</span>
            </label>
            <label class="field" for="rd_kohm">
              <span class="label-text">RD (kΩ)</span>
              <input id="rd_kohm" name="rd_kohm" type="text" inputmode="decimal" placeholder="e.g. 2" value="{value('rd_kohm')}" required>
              <span class="hint">RD must be ≥ 0 kΩ</span>
            </label>
            <label class="field" for="rs_kohm">
              <span class="label-text">RS (kΩ)</span>
              <input id="rs_kohm" name="rs_kohm" type="text" inputmode="decimal" placeholder="e.g. 1" value="{value('rs_kohm')}" required>
              <span class="hint">RS must be ≥ 0 kΩ</span>
            </label>
          </div>
        </fieldset>
        <div class="form-actions">
          <button type="submit">Analyze transfer curve &amp; Q-point</button>
          <span class="form-note">VG = 0 V · IG ≈ 0 · VGS = −ID·RS</span>
        </div>
      </form>
    </section>"""


def _render_guardrails() -> str:
    return """
    <aside class="card side-card" aria-labelledby="guardrail-heading">
      <h2 id="guardrail-heading">Lab 05 Guardrails</h2>
      <ul class="check-list">
        <li><strong>Device scope:</strong> IDSS &gt; 0 mA, VP = VGS(off) &lt; 0 V, and VGS ≤ 0 V for the N-channel JFET Lab 05 model.</li>
        <li><strong>Circuit limits:</strong> VDD ≥ 0 V, RD ≥ 0 kΩ, and RS ≥ 0 kΩ.</li>
        <li><strong>Transfer sweep:</strong> automatically sweeps VGS from VP to 0 V in 0.1 V steps.</li>
        <li><strong>Self-bias:</strong> gate grounded (VG = 0 V, IG ≈ 0), so VGS = −ID·RS and VDSQ = VDD − IDQ(RD + RS).</li>
        <li><strong>Saturation:</strong> SATURATED when VDSQ + EPS ≥ VGSQ − VP; otherwise SATURATION_WARNING labels the trial values as not a valid saturated Q-point.</li>
      </ul>
    </aside>"""


def _render_index() -> str:
    body = f"""
    <div class="layout">
      {_render_form({})}
      {_render_guardrails()}
    </div>"""
    return _render_layout("SUT Arcane JFET Analyzer · Lab 05", body)


def _fmt_tick(value: float) -> str:
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def render_transfer_svg(result: Mapping[str, Any]) -> str:
    """Render an accessible inline SVG directly from solver result data."""

    inputs = result["inputs"]
    points = result["transfer"]["points"]
    test_point = result["test_point"]
    bias = result["self_bias"]

    idss_ma = float(inputs["idss_ma"])
    vp_v = float(inputs["vp_v"])
    width = 820
    height = 480
    left = 78
    right = 30
    top = 66
    bottom = 66
    plot_w = width - left - right
    plot_h = height - top - bottom

    x_min = vp_v
    if test_point is not None:
        x_min = min(x_min, float(test_point["vgs_v"]))
    x_max = 0.0
    if x_min == x_max:
        x_min -= 1.0

    max_id = idss_ma
    if test_point is not None and test_point["id_ma"] is not None:
        max_id = max(max_id, float(test_point["id_ma"]))
    max_id = max(max_id, float(bias["idq_ma"]))
    y_max = max_id * 1.12 if max_id > 0.0 else 1.0
    y_min = 0.0

    def sx(value: float) -> float:
        return left + (value - x_min) / (x_max - x_min) * plot_w

    def sy(value: float) -> float:
        return top + plot_h - (value - y_min) / (y_max - y_min) * plot_h

    def xy(value_x: float, value_y: float) -> str:
        return f"{sx(value_x):.2f},{sy(value_y):.2f}"

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" '
        'aria-labelledby="jfet-plot-title jfet-plot-desc" class="jfet-plot">',
        f'<title id="jfet-plot-title">Shockley transfer curve and self-bias load line '
        f'(IDSS = {idss_ma:.3f} mA, VP = {vp_v:.3f} V)</title>',
        f'<desc id="jfet-plot-desc">N-channel JFET transfer curve from VGS = {vp_v:.3f} V '
        f'to 0 V with self-bias load line and Q-point at VGSQ = {bias["vgsq_v"]:.3f} V, '
        f'IDQ = {bias["idq_ma"]:.3f} mA, status {bias["status"]}.</desc>',
        f'<rect x="0" y="0" width="{width}" height="{height}" rx="16" fill="#1B162B"/>',
        f'<text x="{left}" y="30" fill="#FDB913" font-size="17" font-weight="700" '
        f'font-family="Segoe UI, sans-serif">Shockley Transfer Curve + Self-Bias Load Line</text>',
        f'<text x="{left}" y="49" fill="#CBBFA9" font-size="11.5" '
        f'font-family="Segoe UI, sans-serif">N-channel JFET · IDSS = {idss_ma:.3f} mA · '
        f'VP = {vp_v:.3f} V · Q-point status: {_esc(bias["status"])}</text>',
    ]

    # Grid and tick labels.
    tick_count = 5
    for index in range(tick_count):
        fraction = index / (tick_count - 1)
        x_value = x_min + fraction * (x_max - x_min)
        y_value = y_min + fraction * (y_max - y_min)
        x_pos = sx(x_value)
        y_pos = sy(y_value)
        parts.append(
            f'<line x1="{x_pos:.2f}" y1="{top}" x2="{x_pos:.2f}" y2="{top + plot_h}" '
            'stroke="#FDB913" stroke-opacity="0.16" stroke-width="1" stroke-dasharray="2 5"/>'
        )
        parts.append(
            f'<line x1="{left}" y1="{y_pos:.2f}" x2="{left + plot_w}" y2="{y_pos:.2f}" '
            'stroke="#FDB913" stroke-opacity="0.16" stroke-width="1" stroke-dasharray="2 5"/>'
        )
        parts.append(
            f'<text x="{x_pos:.2f}" y="{top + plot_h + 20}" fill="#FFF8E7" font-size="10.5" '
            f'text-anchor="middle" font-family="Consolas, monospace">{_esc(_fmt_tick(x_value))}</text>'
        )
        parts.append(
            f'<text x="{left - 10}" y="{y_pos + 4:.2f}" fill="#FFF8E7" font-size="10.5" '
            f'text-anchor="end" font-family="Consolas, monospace">{_esc(_fmt_tick(y_value))}</text>'
        )

    # Axes and labels.
    parts.extend(
        [
            f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_h}" '
            'stroke="#FDB913" stroke-width="1.5"/>',
            f'<line x1="{left}" y1="{top + plot_h}" x2="{left + plot_w}" y2="{top + plot_h}" '
            'stroke="#FDB913" stroke-width="1.5"/>',
            f'<text x="{left + plot_w / 2:.2f}" y="{height - 18}" fill="#FFF8E7" '
            'font-size="13" font-weight="700" text-anchor="middle" '
            'font-family="Segoe UI, sans-serif">VGS (V)</text>',
            f'<text x="20" y="{top + plot_h / 2:.2f}" fill="#FFF8E7" font-size="13" '
            'font-weight="700" text-anchor="middle" '
            f'transform="rotate(-90 20 {top + plot_h / 2:.2f})" '
            'font-family="Segoe UI, sans-serif">ID (mA)</text>',
        ]
    )

    # Gold fill under the Shockley transfer curve.
    curve_points = [
        (float(point["vgs_v"]), 0.0 if point["id_ma"] is None else float(point["id_ma"]))
        for point in points
    ]
    if curve_points:
        fill_coords = [xy(curve_points[0][0], 0.0)]
        fill_coords.extend(xy(vgs, current) for vgs, current in curve_points)
        fill_coords.append(xy(curve_points[-1][0], 0.0))
        parts.append(
            f'<polygon data-series="curve-fill" points="{" ".join(fill_coords)}" '
            'fill="#FDB913" fill-opacity="0.09" stroke="none"/>'
        )

    curve_attr = " ".join(xy(vgs, current) for vgs, current in curve_points)
    parts.append(
        f'<polyline data-series="transfer-curve" points="{curve_attr}" fill="none" '
        'stroke="#F26522" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>'
    )
    for vgs, current in curve_points:
        parts.append(
            f'<circle data-series="transfer-marker" cx="{sx(vgs):.2f}" cy="{sy(current):.2f}" '
            'r="2.4" fill="#FFD166" stroke="#F26522" stroke-width="0.8"/>'
        )

    # Self-bias load line VGS = -ID * RS, clipped to the plot's current range.
    rs_kohm = float(bias["rs_kohm"])
    if rs_kohm > 0.0:
        start_vgs = vp_v
        if -start_vgs / rs_kohm > y_max:
            start_vgs = -y_max * rs_kohm
        start_vgs = max(start_vgs, x_min)
        start_id = -start_vgs / rs_kohm
        parts.append(
            f'<line data-series="self-bias-line" '
            f'x1="{sx(start_vgs):.2f}" y1="{sy(start_id):.2f}" '
            f'x2="{sx(0.0):.2f}" y2="{sy(0.0):.2f}" '
            'stroke="#FFE082" stroke-width="2" stroke-dasharray="8 5" '
            f'aria-label="{_esc(f"Self-bias line: VGS = -ID * RS (RS = {rs_kohm:.3f} kΩ)")}"/>'
        )

    # Q-point diamond beacon.
    q_vgs = float(bias["vgsq_v"])
    q_id = float(bias["idq_ma"])
    q_x = sx(q_vgs)
    q_y = sy(q_id)
    diamond = (
        f"{q_x:.2f},{q_y - 10:.2f} {q_x + 10:.2f},{q_y:.2f} "
        f"{q_x:.2f},{q_y + 10:.2f} {q_x - 10:.2f},{q_y:.2f}"
    )
    q_aria = (
        f"Q-point ({bias['status']}): VGSQ = {q_vgs:.3f} V, "
        f"IDQ = {q_id:.3f} mA, VDSQ = {float(bias['vdsq_v']):.3f} V"
    )
    parts.append(
        f'<polygon data-series="q-point" points="{diamond}" fill="#FFD166" '
        f'stroke="#F26522" stroke-width="2.2" aria-label="{_esc(q_aria)}"/>'
    )
    label_anchor = "end" if q_x > width - 280 else "start"
    label_x = q_x - 16 if label_anchor == "end" else q_x + 16
    label_y = max(top + 22, q_y - 16)
    parts.append(
        f'<text data-series="q-point-label" x="{label_x:.2f}" y="{label_y:.2f}" '
        f'fill="#FFF8E7" font-size="11.5" font-weight="700" text-anchor="{label_anchor}" '
        f'font-family="Segoe UI, sans-serif">{_esc(f"Q ({bias['status']}): {q_vgs:.3f} V, {q_id:.3f} mA")}</text>'
    )

    # Optional single VGS test point.
    if test_point is not None and test_point["id_ma"] is not None:
        tp_vgs = float(test_point["vgs_v"])
        tp_id = float(test_point["id_ma"])
        tp_aria = (
            f"Single VGS test point ({test_point['status']}): "
            f"VGS = {tp_vgs:.3f} V, ID = {tp_id:.3f} mA"
        )
        parts.append(
            f'<circle data-series="test-point" cx="{sx(tp_vgs):.2f}" cy="{sy(tp_id):.2f}" '
            'r="6.5" fill="#FFF3B0" stroke="#F26522" stroke-width="2.2" '
            f'aria-label="{_esc(tp_aria)}"/>'
        )

    parts.append("</svg>")
    return "\n".join(parts)


def _render_error(error: str, form_values: Mapping[str, Any]) -> str:
    body = f"""
    <div class="alert alert-error" role="alert">
      <strong>Error:</strong>
      <span class="error-text">{_esc(error)}</span>
    </div>
    <div class="layout">
      {_render_form(form_values)}
      {_render_guardrails()}
    </div>"""
    return _render_layout("Input error · SUT Arcane JFET Analyzer", body)


def _render_results(result: Mapping[str, Any], form_values: Mapping[str, Any]) -> str:
    inputs = result["inputs"]
    bias = result["self_bias"]
    test_point = result["test_point"]
    load_line = result["load_line"]
    transfer = result["transfer"]

    saturated = bool(bias["saturated"])
    status = str(bias["status"])
    comparison = ">=" if saturated else "<"
    alert_class = "status-ok" if saturated else "status-warn"
    warning_html = ""
    if bias["warning"]:
        warning_html = (
            f'<p class="warning-text"><strong>WARNING:</strong> '
            f'{_esc(bias["warning"])}</p>'
        )

    test_point_html = ""
    if test_point is not None:
        test_point_html = f"""
    <section class="card">
      <h2>Single VGS Test Point</h2>
      <p class="sub">Evaluate one point against the Shockley / cutoff rules.</p>
      <div class="metric-grid three">
        <div class="metric"><span>Gate-source voltage</span><strong>VGS = {float(test_point['vgs_v']):.3f} V</strong></div>
        <div class="metric"><span>Drain current</span><strong>ID = {float(test_point['id_ma']):.3f} mA</strong></div>
        <div class="metric"><span>Region</span><strong>Status: {_esc(test_point['status'])}</strong></div>
      </div>
    </section>"""

    if float(bias["rs_kohm"]) > 0.0 and load_line["id_at_vp_ma"] is not None:
        load_line_at_vp = (
            f"At VGS = {float(inputs['vp_v']):.3f} V: "
            f"ID_line = {float(load_line['id_at_vp_ma']):.3f} mA"
        )
    else:
        load_line_at_vp = (
            "RS = 0 kΩ: VGS = 0 V and ID = IDSS "
            f"= {float(bias['idss_ma']):.3f} mA"
        )

    rows = "\n".join(
        f"<tr><td>{float(point['vgs_v']):.3f}</td>"
        f"<td>{float(point['id_ma']):.3f}</td>"
        f"<td>{_esc(point['status'])}</td></tr>"
        for point in transfer["points"]
    )

    body = f"""
    {_render_form(form_values)}
    <div class="alert {alert_class}" role="status">
      <div class="status-row">
        <span class="status-pill">{_esc(status)}</span>
        <strong>Status: {_esc(status)}</strong>
      </div>
      {warning_html}
      <p class="saturation-check">Saturation check: VDSQ = {float(bias['vdsq_v']):.3f} V {comparison} VGSQ - VP = {float(bias['saturation_limit_v']):.3f} V</p>
    </div>

    <section class="card">
      <h2>DC Self-Bias Q-Point</h2>
      <p class="sub">Gate grounded: VG = 0 V, IG ≈ 0 · VGS = -ID * RS</p>
      <div class="metric-grid">
        <div class="metric"><span>Drain current</span><strong>IDQ = {float(bias['idq_ma']):.3f} mA</strong></div>
        <div class="metric"><span>Gate-source voltage</span><strong>VGSQ = {float(bias['vgsq_v']):.3f} V</strong></div>
        <div class="metric"><span>Drain-source voltage</span><strong>VDSQ = {float(bias['vdsq_v']):.3f} V</strong></div>
        <div class="metric"><span>Saturation limit</span><strong>Saturation limit VGSQ - VP = {float(bias['saturation_limit_v']):.3f} V</strong></div>
      </div>
      <p class="check-line">Saturation check: VDSQ = {float(bias['vdsq_v']):.3f} V {comparison} VGSQ - VP = {float(bias['saturation_limit_v']):.3f} V</p>
    </section>

    {test_point_html}

    <section class="card plot-card">
      <h2>Shockley Transfer Curve + Self-Bias Load Line</h2>
      <p class="sub">IDSS = {float(inputs['idss_ma']):.3f} mA · VP = {float(inputs['vp_v']):.3f} V · automatic sweep {float(transfer['start_v']):.3f} V to {float(transfer['stop_v']):.3f} V ({int(transfer['point_count'])} points, step = {float(transfer['step_v']):.3f} V)</p>
      {render_transfer_svg(result)}
    </section>

    <div class="two-col">
      <section class="card">
        <h2>Q-Point / Load-Line Summary</h2>
        <dl class="summary-list">
          <div><dt>Gate</dt><dd>VG = 0.000 V · IG ≈ 0</dd></div>
          <div><dt>Self-bias load line</dt><dd>{_esc(load_line['equation'])}</dd></div>
          <div><dt>Source resistance</dt><dd>RS = {float(bias['rs_kohm']):.3f} kΩ</dd></div>
          <div><dt>Line at VGS = VP</dt><dd>{load_line_at_vp}</dd></div>
          <div><dt>Line at VGS = 0 V</dt><dd>At VGS = 0.000 V: ID_line = 0.000 mA</dd></div>
          <div><dt>Operating point</dt><dd>VGSQ = {float(bias['vgsq_v']):.3f} V · IDQ = {float(bias['idq_ma']):.3f} mA · VDSQ = {float(bias['vdsq_v']):.3f} V</dd></div>
        </dl>
      </section>
      <section class="card">
        <h2>Inputs Used</h2>
        <dl class="summary-list">
          <div><dt>Device</dt><dd>IDSS = {float(inputs['idss_ma']):.3f} mA</dd></div>
          <div><dt>Pinch-off</dt><dd>VP = {float(inputs['vp_v']):.3f} V</dd></div>
          <div><dt>Supply</dt><dd>VDD = {float(inputs['vdd_v']):.3f} V</dd></div>
          <div><dt>Drain resistor</dt><dd>RD = {float(inputs['rd_kohm']):.3f} kΩ</dd></div>
          <div><dt>Source resistor</dt><dd>RS = {float(inputs['rs_kohm']):.3f} kΩ</dd></div>
          <div><dt>Test point</dt><dd>{'skipped (full sweep only)' if inputs['vgs_v'] is None else f'VGS = {float(inputs['vgs_v']):.3f} V'}</dd></div>
        </dl>
      </section>
    </div>

    <section class="card">
      <details>
        <summary>Transfer curve data ({int(transfer['point_count'])} points) · SHOCKLEY values assume saturation; VDS not checked</summary>
        <div class="table-wrap">
          <table>
            <thead><tr><th>VGS (V)</th><th>ID (mA)</th><th>Status</th></tr></thead>
            <tbody>
              {rows}
            </tbody>
          </table>
        </div>
      </details>
    </section>"""
    return _render_layout("Lab 05 Results · SUT Arcane JFET Analyzer", body)


def _read_body(environ: Mapping[str, Any]) -> bytes:
    raw_length = environ.get("CONTENT_LENGTH") or "0"
    try:
        length = int(raw_length)
    except (TypeError, ValueError):
        raise WebInputError("Invalid Content-Length header.") from None
    if length < 0:
        raise WebInputError("Invalid Content-Length header.")
    if length > MAX_BODY_BYTES:
        raise WebInputError("Request body is too large.")
    stream = environ.get("wsgi.input")
    if stream is None:
        return b""
    try:
        body = stream.read(length)
    except (AttributeError, OSError, ValueError):
        raise WebInputError("Unable to read request body.") from None
    if isinstance(body, str):
        body = body.encode("utf-8")
    body = bytes(body)
    if len(body) != length:
        raise WebInputError("Request body is incomplete.")
    return body


def _parse_request_payload(environ: Mapping[str, Any]) -> dict[str, Any]:
    body = _read_body(environ)
    content_type = (environ.get("CONTENT_TYPE") or "").split(";", 1)[0].strip().lower()
    if content_type == "application/json":
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise WebInputError("Request body must be valid JSON.") from None
        if not isinstance(payload, dict):
            raise WebInputError("Request body must be a JSON object.")
        return payload
    if content_type in ("", "application/x-www-form-urlencoded"):
        try:
            text = body.decode("utf-8")
        except UnicodeDecodeError:
            raise WebInputError("Request body must be UTF-8 form data.") from None
        parsed = parse_qs(text, keep_blank_values=True)
        return {key: values[-1] for key, values in parsed.items()}
    raise WebInputError(
        "Unsupported Content-Type; use application/x-www-form-urlencoded or application/json."
    )


def _make_response(
    start_response,
    status_code: int,
    body: str | bytes,
    content_type: str,
    extra_headers: list[tuple[str, str]] | None = None,
):
    if isinstance(body, str):
        body = body.encode("utf-8")
    headers = [
        ("Content-Type", content_type),
        ("Content-Length", str(len(body))),
        ("Cache-Control", "no-store"),
        ("X-Content-Type-Options", "nosniff"),
    ]
    if extra_headers:
        headers.extend(extra_headers)
    status = f"{status_code} {HTTPStatus(status_code).phrase}"
    start_response(status, headers)
    return [body]


def _html_response(
    start_response,
    status_code: int,
    body: str,
    extra_headers: list[tuple[str, str]] | None = None,
):
    return _make_response(
        start_response, status_code, body, HTML_CONTENT_TYPE, extra_headers
    )


def _json_response(start_response, status_code: int, payload: Mapping[str, Any]):
    body = json.dumps(payload, indent=2, ensure_ascii=False)
    return _make_response(start_response, status_code, body, JSON_CONTENT_TYPE)


def _query_params(environ: Mapping[str, Any]) -> dict[str, str]:
    try:
        parsed = parse_qs(environ.get("QUERY_STRING") or "", keep_blank_values=True)
    except Exception:
        return {}
    return {key: values[-1] for key, values in parsed.items() if values}


def _request_mode(
    payload: Mapping[str, Any],
    query: Mapping[str, str],
    force_lab06: bool = False,
) -> str:
    if force_lab06:
        return "lab6"
    query_mode = str(query.get("mode", "")).strip().lower()
    payload_mode = str(payload.get("mode", "")).strip().lower() if "mode" in payload else ""
    mode = query_mode or payload_mode
    if mode == "lab6":
        return "lab6"
    if mode == "lab5":
        return "lab5"
    if not mode and any(
        key in payload for key in ("case_id", "case", "topology", "preset")
    ):
        return "lab6"
    return "lab5"


def _handle_analyze(
    start_response,
    environ: Mapping[str, Any],
    is_api: bool,
    force_lab06: bool = False,
):
    query = _query_params(environ)
    payload: dict[str, Any] = {}
    try:
        payload = _parse_request_payload(environ)
    except WebInputError as exc:
        message = str(exc)
        if is_api:
            return _json_response(start_response, 400, {"error": message})
        if force_lab06 or str(query.get("mode", "")).lower() == "lab6":
            return _html_response(
                start_response, 400, lab06_web.render_lab06_error(message, payload)
            )
        return _html_response(
            start_response, 400, _render_error(message, _raw_form_values(payload))
        )

    mode = _request_mode(payload, query, force_lab06=force_lab06)
    if mode == "lab6":
        query_case = (
            query.get("case")
            or query.get("case_id")
            or query.get("preset")
        )
        if query_case and not any(
            key in payload for key in ("case_id", "case", "topology", "preset")
        ):
            payload = dict(payload)
            payload["case"] = query_case
        try:
            result = lab06_web.analyze_lab06(payload)
        except (WebInputError, ValueError) as exc:
            message = str(exc)
            if is_api:
                return _json_response(start_response, 400, {"error": message})
            return _html_response(
                start_response, 400, lab06_web.render_lab06_error(message, payload)
            )
        if is_api:
            return _json_response(start_response, 200, result)
        return _html_response(
            start_response, 200, lab06_web.render_lab06_results(result, payload)
        )

    try:
        inputs = parse_lab05_inputs(payload)
        result = analyze_lab05(
            idss_ma=inputs.idss_ma,
            vp_v=inputs.vp_v,
            vdd_v=inputs.vdd_v,
            rd_kohm=inputs.rd_kohm,
            rs_kohm=inputs.rs_kohm,
            vgs_v=inputs.vgs_v,
        )
    except (WebInputError, ValueError) as exc:
        message = str(exc)
        if is_api:
            return _json_response(start_response, 400, {"error": message})
        return _html_response(
            start_response, 400, _render_error(message, _raw_form_values(payload))
        )

    if is_api:
        return _json_response(start_response, 200, result)
    return _html_response(
        start_response, 200, _render_results(result, _raw_form_values(payload))
    )


def application(environ, start_response):
    """WSGI entry point for the Lab 05 baseline and Lab 06 extension."""

    method = (environ.get("REQUEST_METHOD") or "GET").upper()
    path = environ.get("PATH_INFO") or "/"
    if path != "/":
        path = "/" + path.strip("/")
    query = _query_params(environ)

    if path == "/":
        if method == "GET":
            requested_mode = str(query.get("mode", "")).strip().lower()
            if requested_mode == "lab6":
                case_id = (
                    query.get("case")
                    or query.get("case_id")
                    or query.get("preset")
                )
                return _html_response(
                    start_response, 200, lab06_web.render_lab06_index(case_id)
                )
            if requested_mode in ("", "lab5", "05"):
                return _html_response(start_response, 200, _render_index())
            return _html_response(
                start_response,
                400,
                _render_layout(
                    "Unknown mode · SUT Arcane JFET Analyzer",
                    '<div class="alert alert-error" role="alert"><strong>Unknown mode.</strong> '
                    'Use <code>?mode=lab5</code> or <code>?mode=lab6</code>.</div>',
                ),
            )
        return _html_response(
            start_response,
            405,
            _render_layout(
                "Method not allowed · SUT Arcane JFET Analyzer",
                '<div class="alert alert-error" role="alert"><strong>Method not allowed.</strong> Use GET for this page.</div>',
            ),
            [("Allow", "GET")],
        )

    if path in ("/lab6", "/lab5"):
        if method != "GET":
            return _html_response(
                start_response,
                405,
                _render_layout(
                    "Method not allowed · Lab 05/06 FET Analyzer",
                    '<div class="alert alert-error" role="alert"><strong>Method not allowed.</strong> Use GET for this page.</div>',
                ),
                [("Allow", "GET")],
            )
        if path == "/lab5":
            return _html_response(start_response, 200, _render_index())
        case_id = (
            query.get("case") or query.get("case_id") or query.get("preset")
        )
        return _html_response(
            start_response, 200, lab06_web.render_lab06_index(case_id)
        )

    if path in ("/analyze", "/lab6/analyze"):
        if method != "POST":
            return _html_response(
                start_response,
                405,
                _render_layout(
                    "Method not allowed · Lab 05/06 FET Analyzer",
                    '<div class="alert alert-error" role="alert"><strong>Method not allowed.</strong> Use POST to submit the form.</div>',
                ),
                [("Allow", "POST")],
            )
        return _handle_analyze(
            start_response,
            environ,
            is_api=False,
            force_lab06=(path == "/lab6/analyze"),
        )

    if path in ("/api/analyze", "/api/lab6/analyze"):
        if method != "POST":
            return _make_response(
                start_response,
                405,
                json.dumps({"error": "Method not allowed. Use POST."}),
                JSON_CONTENT_TYPE,
                [("Allow", "POST")],
            )
        return _handle_analyze(
            start_response,
            environ,
            is_api=True,
            force_lab06=(path == "/api/lab6/analyze"),
        )

    if path == "/api/lab6/presets":
        if method != "GET":
            return _make_response(
                start_response,
                405,
                json.dumps({"error": "Method not allowed. Use GET."}),
                JSON_CONTENT_TYPE,
                [("Allow", "GET")],
            )
        return _json_response(start_response, 200, lab06_web.presets_payload())

    if path == "/api/health":
        if method != "GET":
            return _make_response(
                start_response,
                405,
                json.dumps({"error": "Method not allowed. Use GET."}),
                JSON_CONTENT_TYPE,
                [("Allow", "GET")],
            )
        spice = ngspice_status()
        return _json_response(
            start_response,
            200,
            {
                "status": "ok",
                "lab": "Lab 05",
                "model": "N-channel JFET Shockley",
                "modes": ["lab5", "lab6"],
                "lab06_cases": "EE01-EE09",
                "ngspice": {
                    "available": bool(spice.get("available")),
                    "version": spice.get("version"),
                    "message": spice.get("message"),
                },
            },
        )

    if path.startswith("/api/"):
        return _json_response(start_response, 404, {"error": "Not found."})
    return _html_response(
        start_response,
        404,
        _render_layout(
            "Not found · SUT Arcane JFET Analyzer",
            '<div class="alert alert-error" role="alert"><strong>Not found.</strong> The requested page does not exist.</div>',
        ),
    )


class _QuietWSGIRequestHandler(WSGIRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return None


def create_server(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT, quiet: bool = False):
    """Create a local WSGI server serving the Lab 05 web app."""

    handler = _QuietWSGIRequestHandler if quiet else WSGIRequestHandler
    return make_server(host, port, application, handler_class=handler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Start the Lab 05 JFET analyzer web app."
    )
    parser.add_argument(
        "--host",
        default=DEFAULT_HOST,
        help=f"Interface to bind (default: {DEFAULT_HOST}).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help=f"Port to listen on (default: {DEFAULT_PORT}).",
    )
    args = parser.parse_args(argv)
    server = create_server(args.host, args.port)
    display_host = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    print(f"Lab 05 JFET Analyzer web app running at http://{display_host}:{args.port}/")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping web app.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
