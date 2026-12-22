"""ENG29 2121 Lab 06 N-channel FET bias and Q-point solver (EE01-EE09).

Covered device families and topologies:

* JFET: Fixed Bias (EE01), Self-Bias (EE02), Voltage-Divider Bias (EE03)
* d-MOSFET: Fixed Bias (EE04), Self-Bias (EE05), Voltage-Divider Bias (EE06)
* e-MOSFET: Fixed Bias (EE07), Voltage-Divider Bias (EE08),
  Drain-to-Gate Feedback Bias (EE09)

Fixed units throughout: V, kOhm, mA, and K in mA/V^2. Voltage drops use the
consistent identity ``mA * kOhm = V``.

The solver never reports ``MODEL_VALID`` for cutoff, invalid inputs, a missing
physical root, or a failed saturation/operating-region check.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Mapping

EPS = 1e-9
_BISECTION_TOL = 1e-13
_MAX_BISECTION_ITERATIONS = 220

JFET = "JFET"
D_MOSFET = "d-MOSFET"
E_MOSFET = "e-MOSFET"

FIXED_BIAS = "Fixed Bias"
SELF_BIAS = "Self-Bias"
VOLTAGE_DIVIDER = "Voltage-Divider Bias"
FEEDBACK_BIAS = "Drain-to-Gate Feedback Bias"

MODEL_VALID = "MODEL_VALID"
CUTOFF = "CUTOFF"
SATURATION_WARNING = "SATURATION_WARNING"
NO_PHYSICAL_ROOT = "NO_PHYSICAL_ROOT"

MODEL_SCOPE = "the Lab 06 N-channel FET DC model scope"

# Canonical field -> (display label, unit, hint)
FIELD_META: dict[str, tuple[str, str, str]] = {
    "idss_ma": ("IDSS", "mA", "IDSS must be > 0 mA"),
    "vp_v": ("VP = VGS(off)", "V", "VP must be < 0 V (N-channel JFET/d-MOSFET)"),
    "vt_v": ("VT", "V", "VT must be > 0 V (N-channel e-MOSFET)"),
    "k_ma_v2": ("K", "mA/V²", "K must be > 0 mA/V²"),
    "vdd_v": ("VDD", "V", "VDD must be ≥ 0 V"),
    "rd_kohm": ("RD", "kΩ", "RD must be ≥ 0 kΩ"),
    "rs_kohm": ("RS", "kΩ", "RS must be ≥ 0 kΩ"),
    "vg_v": ("VG (gate bias = VGS)", "V", "Fixed-bias gate voltage referenced to ground"),
    "r1_kohm": ("R1", "kΩ", "Upper divider resistor, R1 ≥ 0 kΩ"),
    "r2_kohm": ("R2", "kΩ", "Lower divider resistor, R2 ≥ 0 kΩ"),
    "rg_kohm": ("RG", "kΩ", "Drain-to-gate feedback resistor, RG ≥ 0 kΩ"),
}

_INPUT_ALIASES: dict[str, tuple[str, ...]] = {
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

CASES: dict[str, dict[str, Any]] = {
    "EE01": {
        "case_id": "EE01",
        "device_type": JFET,
        "bias_type": FIXED_BIAS,
        "title": "JFET · Fixed Bias",
        "short_label": "EE01 · JFET Fixed Bias",
        "summary": "Gate bias directly sets VGS = VG while the source is grounded.",
        "inputs": ("idss_ma", "vp_v", "vdd_v", "rd_kohm", "vg_v"),
        "preset": {
            "idss_ma": 8.0,
            "vp_v": -4.0,
            "vdd_v": 15.0,
            "rd_kohm": 2.0,
            "vg_v": -2.0,
        },
        "preset_note": "Sensible default using the EE02 device and a fixed VGS = -2 V gate bias.",
    },
    "EE02": {
        "case_id": "EE02",
        "device_type": JFET,
        "bias_type": SELF_BIAS,
        "title": "JFET · Self-Bias",
        "short_label": "EE02 · JFET Self-Bias",
        "summary": "Gate is grounded (VG = 0 V, IG ≈ 0), so VGS = -ID·RS.",
        "inputs": ("idss_ma", "vp_v", "vdd_v", "rd_kohm", "rs_kohm"),
        "preset": {
            "idss_ma": 8.0,
            "vp_v": -4.0,
            "vdd_v": 15.0,
            "rd_kohm": 2.0,
            "rs_kohm": 1.0,
        },
    },
    "EE03": {
        "case_id": "EE03",
        "device_type": JFET,
        "bias_type": VOLTAGE_DIVIDER,
        "title": "JFET · Voltage-Divider Bias",
        "short_label": "EE03 · JFET Voltage Divider",
        "summary": "R1/R2 set VG; RS feeds back so VGS = VG - ID·RS and VG ≠ VGSQ.",
        "inputs": ("idss_ma", "vp_v", "vdd_v", "rd_kohm", "rs_kohm", "r1_kohm", "r2_kohm"),
        "preset": {
            "idss_ma": 8.0,
            "vp_v": -4.0,
            "vdd_v": 15.0,
            "rd_kohm": 1.0,
            "rs_kohm": 1.0,
            "r1_kohm": 400.0,
            "r2_kohm": 100.0,
        },
    },
    "EE04": {
        "case_id": "EE04",
        "device_type": D_MOSFET,
        "bias_type": FIXED_BIAS,
        "title": "d-MOSFET · Fixed Bias",
        "short_label": "EE04 · d-MOSFET Fixed Bias",
        "summary": "Fixed gate bias explores VGS negative, zero, or positive for a depletion MOSFET.",
        "inputs": ("idss_ma", "vp_v", "vdd_v", "rd_kohm", "vg_v"),
        "preset": {
            "idss_ma": 8.0,
            "vp_v": -4.0,
            "vdd_v": 15.0,
            "rd_kohm": 0.5,
            "vg_v": 1.0,
        },
    },
    "EE05": {
        "case_id": "EE05",
        "device_type": D_MOSFET,
        "bias_type": SELF_BIAS,
        "title": "d-MOSFET · Self-Bias",
        "short_label": "EE05 · d-MOSFET Self-Bias",
        "summary": "Gate is grounded and the source resistor feeds back VGS = -ID·RS.",
        "inputs": ("idss_ma", "vp_v", "vdd_v", "rd_kohm", "rs_kohm"),
        "preset": {
            "idss_ma": 8.0,
            "vp_v": -4.0,
            "vdd_v": 15.0,
            "rd_kohm": 2.0,
            "rs_kohm": 1.0,
        },
        "preset_note": "Sensible default using the EE02/EE06 depletion MOSFET parameters with RS = 1 kΩ.",
    },
    "EE06": {
        "case_id": "EE06",
        "device_type": D_MOSFET,
        "bias_type": VOLTAGE_DIVIDER,
        "title": "d-MOSFET · Voltage-Divider Bias",
        "short_label": "EE06 · d-MOSFET Voltage Divider",
        "summary": "Gate divider voltage and source drop together set VGS = VG - ID·RS.",
        "inputs": ("idss_ma", "vp_v", "vdd_v", "rd_kohm", "rs_kohm", "r1_kohm", "r2_kohm"),
        "preset": {
            "idss_ma": 8.0,
            "vp_v": -4.0,
            "vdd_v": 15.0,
            "rd_kohm": 0.5,
            "rs_kohm": 0.2,
            "r1_kohm": 400.0,
            "r2_kohm": 100.0,
        },
    },
    "EE07": {
        "case_id": "EE07",
        "device_type": E_MOSFET,
        "bias_type": FIXED_BIAS,
        "title": "e-MOSFET · Fixed Bias",
        "short_label": "EE07 · e-MOSFET Fixed Bias",
        "summary": "Gate bias must exceed VT to conduct; VGS ≤ VT gives cutoff.",
        "inputs": ("vt_v", "k_ma_v2", "vdd_v", "rd_kohm", "vg_v"),
        "preset": {
            "vt_v": 2.0,
            "k_ma_v2": 1.0,
            "vdd_v": 15.0,
            "rd_kohm": 2.0,
            "vg_v": 4.0,
        },
    },
    "EE08": {
        "case_id": "EE08",
        "device_type": E_MOSFET,
        "bias_type": VOLTAGE_DIVIDER,
        "title": "e-MOSFET · Voltage-Divider Bias",
        "short_label": "EE08 · e-MOSFET Voltage Divider",
        "summary": "VG must be high enough to turn on the device; RS then sets ID and VGS.",
        "inputs": ("vt_v", "k_ma_v2", "vdd_v", "rd_kohm", "rs_kohm", "r1_kohm", "r2_kohm"),
        "preset": {
            "vt_v": 2.0,
            "k_ma_v2": 0.5,
            "vdd_v": 15.0,
            "rd_kohm": 2.0,
            "rs_kohm": 0.5,
            "r1_kohm": 200.0,
            "r2_kohm": 100.0,
        },
    },
    "EE09": {
        "case_id": "EE09",
        "device_type": E_MOSFET,
        "bias_type": FEEDBACK_BIAS,
        "title": "e-MOSFET · Drain-to-Gate Feedback Bias",
        "short_label": "EE09 · e-MOSFET Drain Feedback",
        "summary": "RG connects drain to gate; with IG ≈ 0, VG ≈ VD and VGS = VDD - ID·RD.",
        "inputs": ("vt_v", "k_ma_v2", "vdd_v", "rd_kohm", "rg_kohm"),
        "preset": {
            "vt_v": 2.0,
            "k_ma_v2": 1.0,
            "vdd_v": 12.0,
            "rd_kohm": 2.0,
            "rg_kohm": 1000.0,
        },
    },
}

CASE_ORDER = tuple(CASES.keys())


@dataclass(frozen=True)
class Lab06Result:
    """One Lab 06 DC bias analysis result with engineering explanation."""

    case_id: str
    device_type: str
    bias_type: str
    inputs: dict[str, float]
    derived_parameters: dict[str, float]
    idq_ma: float | None
    vgsq_v: float | None
    vdsq_v: float | None
    vg_v: float | None
    vs_v: float | None
    vd_v: float | None
    status: str
    model_valid: bool
    saturated: bool
    region: str
    saturation_limit_v: float | None
    saturation_margin_v: float | None
    warning: str | None
    equations: dict[str, Any]
    root_note: str

    def to_dict(self) -> dict[str, Any]:
        meta = CASES[self.case_id]
        return {
            "mode": "lab6",
            "case_id": self.case_id,
            "case_title": meta["title"],
            "case_summary": meta["summary"],
            "device_type": self.device_type,
            "bias_type": self.bias_type,
            "inputs": dict(self.inputs),
            "derived_parameters": dict(self.derived_parameters),
            "q_point": {
                "idq_ma": self.idq_ma,
                "vgsq_v": self.vgsq_v,
                "vdsq_v": self.vdsq_v,
            },
            "nodes": {
                "vg_v": self.vg_v,
                "vs_v": self.vs_v,
                "vd_v": self.vd_v,
                "vds_v": self.vdsq_v,
            },
            "status": self.status,
            "model_valid": self.model_valid,
            "saturated": self.saturated,
            "region": self.region,
            "saturation_check": {
                "limit_v": self.saturation_limit_v,
                "margin_v": self.saturation_margin_v,
                "passed": self.saturated,
                "equation": self.equations.get("region_check", ""),
            },
            "warning": self.warning,
            "equations": self.equations,
            "root_note": self.root_note,
        }


def get_case_metadata(case_id: str) -> dict[str, Any]:
    """Return a copy of the metadata for a supported EE01-EE09 case."""

    normalized = normalize_case_id(case_id)
    meta = dict(CASES[normalized])
    meta["preset"] = dict(meta["preset"])
    return meta


def get_preset(case_id: str) -> dict[str, float]:
    """Return a fresh copy of the reference/default preset for a case."""

    return dict(CASES[normalize_case_id(case_id)]["preset"])


def list_cases() -> list[dict[str, Any]]:
    """Return serialisable case metadata in EE01-EE09 order."""

    return [get_case_metadata(case_id) for case_id in CASE_ORDER]


def normalize_case_id(case_id: Any) -> str:
    """Normalize a case identifier and validate that it is EE01-EE09."""

    if case_id is None:
        raise ValueError("Lab 06 case is required; choose one of EE01-EE09.")
    text = str(case_id).strip().upper()
    if text in CASES:
        return text
    raise ValueError(
        f"Unknown Lab 06 case '{case_id}'. Choose one of EE01-EE09."
    )


def _require_finite(value: float, name: str, unit: str) -> None:
    if not math.isfinite(value):
        raise ValueError(f"{name} ({unit}) must be a finite number.")


def _coerce_number(raw: Any, field_name: str) -> float:
    label, unit, _hint = FIELD_META[field_name]
    if isinstance(raw, bool):
        raise ValueError(f"{label} ({unit}) must be a number without unit text.")
    if isinstance(raw, (int, float)):
        value = float(raw)
    elif isinstance(raw, str):
        text = raw.strip()
        if text == "":
            raise ValueError(f"{label} ({unit}) is required; enter a numeric value.")
        try:
            value = float(text)
        except ValueError:
            raise ValueError(
                f"{label} ({unit}) must be a number without unit text."
            ) from None
    elif raw is None:
        raise ValueError(f"{label} ({unit}) is required; enter a numeric value.")
    else:
        raise ValueError(f"{label} ({unit}) must be a number without unit text.")
    _require_finite(value, label, unit)
    return value


def _canonical_inputs(case_id: str, params: Mapping[str, Any]) -> dict[str, float]:
    inputs: dict[str, float] = {}
    for field_name in CASES[case_id]["inputs"]:
        label, unit, _hint = FIELD_META[field_name]
        raw = None
        found = False
        for alias in _INPUT_ALIASES[field_name]:
            if alias in params and params[alias] not in (None, ""):
                raw = params[alias]
                found = True
                break
        if not found:
            raise ValueError(f"{label} ({unit}) is required; enter a numeric value.")
        inputs[field_name] = _coerce_number(raw, field_name)
    return inputs


def _validate_device(case_id: str, inputs: Mapping[str, float]) -> None:
    device = CASES[case_id]["device_type"]
    if device in (JFET, D_MOSFET):
        idss = inputs["idss_ma"]
        vp = inputs["vp_v"]
        if idss <= 0:
            raise ValueError(
                f"IDSS (mA) must be greater than 0; this input is outside {MODEL_SCOPE}."
            )
        if vp >= 0:
            raise ValueError(
                f"VP (V) must be less than 0; this input is outside {MODEL_SCOPE}."
            )
    else:
        vt = inputs["vt_v"]
        k = inputs["k_ma_v2"]
        if vt <= 0:
            raise ValueError(
                f"VT (V) must be greater than 0; this input is outside {MODEL_SCOPE}."
            )
        if k <= 0:
            raise ValueError(
                f"K (mA/V²) must be greater than 0; this input is outside {MODEL_SCOPE}."
            )


def _validate_circuit(case_id: str, inputs: Mapping[str, float]) -> None:
    vdd = inputs["vdd_v"]
    rd = inputs["rd_kohm"]
    if vdd < 0:
        raise ValueError("VDD (V) must be greater than or equal to 0.")
    if rd < 0:
        raise ValueError("RD (kΩ) must be greater than or equal to 0.")
    fields = CASES[case_id]["inputs"]
    if "rs_kohm" in fields and inputs["rs_kohm"] < 0:
        raise ValueError("RS (kΩ) must be greater than or equal to 0.")
    if "r1_kohm" in fields:
        r1 = inputs["r1_kohm"]
        r2 = inputs["r2_kohm"]
        if r1 < 0:
            raise ValueError("R1 (kΩ) must be greater than or equal to 0.")
        if r2 < 0:
            raise ValueError("R2 (kΩ) must be greater than or equal to 0.")
        if r1 + r2 <= 0:
            raise ValueError(
                "R1 (kΩ) + R2 (kΩ) must be greater than 0 for a voltage divider."
            )
    if "rg_kohm" in fields and inputs["rg_kohm"] < 0:
        raise ValueError("RG (kΩ) must be greater than or equal to 0.")
    if "vg_v" in fields:
        vg = inputs["vg_v"]
        if CASES[case_id]["device_type"] == JFET and vg > EPS:
            raise ValueError(
                f"VGS = VG (V) = {vg:.3f} V is outside {MODEL_SCOPE}; "
                "an N-channel JFET must have VGS <= 0 V (no forward-biased gate)."
            )


def device_current_ma(
    device_type: str,
    vgs_v: float,
    params: Mapping[str, Any],
) -> float:
    """Evaluate the device transfer equation for one VGS value (mA)."""

    if not math.isfinite(vgs_v):
        raise ValueError("VGS (V) must be a finite number.")
    if device_type in (JFET, D_MOSFET):
        idss = float(params["idss_ma"])
        vp = float(params["vp_v"])
        if device_type == JFET and vgs_v > EPS:
            raise ValueError(
                f"VGS (V) = {vgs_v:.3f} V is outside {MODEL_SCOPE}; "
                "an N-channel JFET must have VGS <= 0 V."
            )
        if vgs_v <= vp + EPS:
            return 0.0
        return max(0.0, idss * (1.0 - vgs_v / vp) ** 2)
    if device_type == E_MOSFET:
        vt = float(params["vt_v"])
        k = float(params["k_ma_v2"])
        if vgs_v <= vt + EPS:
            return 0.0
        return max(0.0, k * (vgs_v - vt) ** 2)
    raise ValueError(f"Unsupported device type: {device_type}")


def _bisect_root(func, low: float, high: float) -> float | None:
    """Find a root of a continuous function on [low, high] by bisection."""

    f_low = func(low)
    f_high = func(high)
    if abs(f_low) <= _BISECTION_TOL:
        return low
    if abs(f_high) <= _BISECTION_TOL:
        return high
    if f_low * f_high > 0.0:
        return None
    for _ in range(_MAX_BISECTION_ITERATIONS):
        mid = 0.5 * (low + high)
        if mid == low or mid == high or (high - low) <= _BISECTION_TOL:
            return 0.5 * (low + high)
        f_mid = func(mid)
        if abs(f_mid) <= _BISECTION_TOL:
            return mid
        if (f_low < 0.0 and f_mid < 0.0) or (f_low > 0.0 and f_mid > 0.0):
            low = mid
            f_low = f_mid
        else:
            high = mid
    return 0.5 * (low + high)

def _device_equation(device_type: str) -> str:
    if device_type in (JFET, D_MOSFET):
        return (
            "ID = IDSS (1 - VGS / VP)^2 for VGS > VP; "
            "ID = 0 for VGS <= VP (CUTOFF)"
        )
    return (
        "ID = K (VGS - VT)^2 for VGS > VT; "
        "ID = 0 for VGS <= VT (CUTOFF)"
    )


def _bias_equation(case_id: str, inputs: Mapping[str, float]) -> str:
    bias = CASES[case_id]["bias_type"]
    if bias == FIXED_BIAS:
        return "VGS = VG (gate bias supply referenced to ground; source grounded VS = 0 V)"
    if bias == SELF_BIAS:
        return "VG = 0 V, IG ≈ 0 -> VGS = -ID*RS"
    if bias == VOLTAGE_DIVIDER:
        return "VG = VDD*R2/(R1+R2); VGS = VG - ID*RS"
    return (
        "IG ≈ 0 -> VG ≈ VD (RG has no ideal DC voltage drop); "
        "VGS = VDD - ID*RD (source grounded)"
    )


def _bias_substitution(
    case_id: str,
    inputs: Mapping[str, float],
    idq: float,
    vgsq: float,
    vg: float,
) -> str:
    bias = CASES[case_id]["bias_type"]
    if bias == FIXED_BIAS:
        return f"VGSQ = VG = {vg:.3f} V"
    if bias == SELF_BIAS:
        return (
            f"VGSQ = -IDQ*RS = -({idq:.3f} mA)({inputs['rs_kohm']:.3f} kΩ) "
            f"= {vgsq:.3f} V"
        )
    if bias == VOLTAGE_DIVIDER:
        return (
            f"VG = VDD*R2/(R1+R2) = ({inputs['vdd_v']:.3f} V)"
            f"({inputs['r2_kohm']:.3f} kΩ)/({inputs['r1_kohm']:.3f} kΩ"
            f" + {inputs['r2_kohm']:.3f} kΩ) = {vg:.3f} V; "
            f"VGSQ = VG - IDQ*RS = {vg:.3f} V - ({idq:.3f} mA)"
            f"({inputs['rs_kohm']:.3f} kΩ) = {vgsq:.3f} V"
        )
    return (
        f"VGSQ = VG = VD = VDD - IDQ*RD = {inputs['vdd_v']:.3f} V - "
        f"({idq:.3f} mA)({inputs['rd_kohm']:.3f} kΩ) = {vgsq:.3f} V "
        f"(RG = {inputs['rg_kohm']:.3f} kΩ, IG ≈ 0)"
    )


def _node_equations(
    case_id: str,
    inputs: Mapping[str, float],
    idq: float,
    vgsq: float,
    vdsq: float,
    vg: float,
    vs: float,
    vd: float,
) -> list[str]:
    bias = CASES[case_id]["bias_type"]
    lines = []
    if bias == FEEDBACK_BIAS:
        lines.append(f"VG = VD (IG ≈ 0 across RG) = {vg:.3f} V")
    else:
        lines.append(f"VG = {vg:.3f} V")

    if bias in (SELF_BIAS, VOLTAGE_DIVIDER):
        lines.append(
            f"VS = IDQ*RS = ({idq:.3f} mA)({inputs['rs_kohm']:.3f} kΩ) "
            f"= {vs:.3f} V"
        )
    else:
        lines.append("VS = 0.000 V (source grounded)")

    lines.append(
        f"VD = VDD - IDQ*RD = {inputs['vdd_v']:.3f} V - "
        f"({idq:.3f} mA)({inputs['rd_kohm']:.3f} kΩ) = {vd:.3f} V"
    )
    total_rs = inputs.get("rs_kohm", 0.0) if bias in (SELF_BIAS, VOLTAGE_DIVIDER) else 0.0
    lines.append(
        f"VDSQ = VD - VS = {vd:.3f} V - {vs:.3f} V = {vdsq:.3f} V "
        f"(also VDD - IDQ*(RD + RS), with RD + RS = "
        f"{inputs['rd_kohm'] + total_rs:.3f} kΩ)"
    )
    lines.append(
        "Unit identity used for voltage drops: mA * kΩ = V; "
        "IDQ, VGSQ and VDSQ all come from this same input set."
    )
    return lines


def _root_note_for(
    case_id: str,
    cutoff: bool,
    no_root: bool = False,
) -> str:
    bias = CASES[case_id]["bias_type"]
    if no_root:
        return (
            "No physical root satisfies the device equation and bias relation "
            "within the model's valid VGS range; no Q-point is reported."
        )
    if cutoff:
        return (
            "The device is in cutoff (IDQ = 0 mA); the conducting square-law "
            "branch does not apply, so this is reported as CUTOFF, not MODEL_VALID."
        )
    if bias == FIXED_BIAS:
        return (
            "Fixed gate bias sets VGS = VG directly, so no quadratic root "
            "selection is needed; the result is still checked for saturation."
        )
    if bias == SELF_BIAS:
        return (
            "Bisection on VP <= VGS <= 0 V selects the unique physical root of "
            "the Shockley/self-bias equation; the other quadratic root lies "
            "outside the valid VGS range."
        )
    if bias == VOLTAGE_DIVIDER:
        return (
            "Bisection on the valid physical VGS bracket selects the root that "
            "satisfies both the device equation and VGS = VG - ID*RS; any other "
            "quadratic root lies outside the physically valid bias/model range."
        )
    return (
        "Bisection on VT <= VGS <= VDD selects the physical conducting root of "
        "the square-law/feedback equation; the other quadratic root lies below "
        "VT (cutoff/non-physical for the active branch)."
    )


def _make_result(
    case_id: str,
    inputs: Mapping[str, float],
    *,
    idq_ma: float,
    vgsq_v: float,
    vdsq_v: float,
    vg_v: float,
    vs_v: float,
    vd_v: float,
    cutoff: bool = False,
    derived_parameters: Mapping[str, float] | None = None,
) -> Lab06Result:
    meta = CASES[case_id]
    device = meta["device_type"]
    device_eq = _device_equation(device)
    bias_eq = _bias_equation(case_id, inputs)
    bias_sub = _bias_substitution(case_id, inputs, idq_ma, vgsq_v, vg_v)
    nodes = _node_equations(case_id, inputs, idq_ma, vgsq_v, vdsq_v, vg_v, vs_v, vd_v)
    derived = dict(derived_parameters or {})

    if cutoff:
        status = CUTOFF
        model_valid = False
        saturated = False
        region = "CUTOFF"
        limit: float | None = None
        margin: float | None = None
        ref_name = "VP" if device in (JFET, D_MOSFET) else "VT"
        ref_value = inputs["vp_v"] if device in (JFET, D_MOSFET) else inputs["vt_v"]
        device_sub = (
            f"VGSQ = {vgsq_v:.3f} V <= {ref_name} = {ref_value:.3f} V "
            "-> IDQ = 0.000 mA (CUTOFF)"
        )
        region_check = (
            f"Cutoff condition: VGSQ = {vgsq_v:.3f} V <= {ref_name} = "
            f"{ref_value:.3f} V -> CUTOFF (not MODEL_VALID)"
        )
        warning = (
            f"Device is in cutoff: VGSQ = {vgsq_v:.3f} V <= {ref_name} = "
            f"{ref_value:.3f} V; IDQ = 0.000 mA. Cutoff is reported as CUTOFF, "
            "not a MODEL_VALID conducting Q-point."
        )
        root_note = _root_note_for(case_id, cutoff=True)
    else:
        if device in (JFET, D_MOSFET):
            limit_name = "VGSQ - VP"
            limit = vgsq_v - inputs["vp_v"]
            device_sub = (
                f"IDQ = IDSS (1 - VGSQ/VP)^2 = ({inputs['idss_ma']:.3f} mA)"
                f"(1 - ({vgsq_v:.3f} V)/({inputs['vp_v']:.3f} V))^2 "
                f"= {idq_ma:.3f} mA"
            )
        else:
            limit_name = "VGSQ - VT"
            limit = vgsq_v - inputs["vt_v"]
            device_sub = (
                f"IDQ = K (VGSQ - VT)^2 = ({inputs['k_ma_v2']:.3f} mA/V²)"
                f"({vgsq_v:.3f} V - {inputs['vt_v']:.3f} V)^2 "
                f"= {idq_ma:.3f} mA"
            )
        margin = vdsq_v - limit
        saturated = margin >= -EPS
        if saturated:
            status = MODEL_VALID
            model_valid = True
            region = "SATURATED"
            warning = None
            region_check = (
                f"VDSQ = {vdsq_v:.3f} V >= {limit_name} = {limit:.3f} V "
                "-> SATURATED / MODEL_VALID"
            )
        else:
            status = SATURATION_WARNING
            model_valid = False
            region = "SATURATION_WARNING"
            region_check = (
                f"VDSQ = {vdsq_v:.3f} V < {limit_name} = {limit:.3f} V "
                "-> SATURATION_WARNING (not MODEL_VALID)"
            )
            model_name = "Shockley" if device in (JFET, D_MOSFET) else "e-MOSFET square-law"
            warning = (
                f"Operating-region check failed: VDSQ = {vdsq_v:.3f} V < "
                f"{limit_name} = {limit:.3f} V. The {model_name} saturation model "
                "is not valid at this operating point and is insufficient to "
                "confirm the actual Q-point; these trial values are not a valid "
                "saturated Q-point and are not MODEL_VALID."
            )
        root_note = _root_note_for(case_id, cutoff=False)

    return Lab06Result(
        case_id=case_id,
        device_type=device,
        bias_type=meta["bias_type"],
        inputs=dict(inputs),
        derived_parameters=derived,
        idq_ma=float(idq_ma),
        vgsq_v=float(vgsq_v),
        vdsq_v=float(vdsq_v),
        vg_v=float(vg_v),
        vs_v=float(vs_v),
        vd_v=float(vd_v),
        status=status,
        model_valid=model_valid,
        saturated=saturated,
        region=region,
        saturation_limit_v=limit,
        saturation_margin_v=margin,
        warning=warning,
        equations={
            "device_equation": device_eq,
            "bias_equation": bias_eq,
            "device_substitution": device_sub,
            "bias_substitution": bias_sub,
            "node_equations": nodes,
            "region_check": region_check,
            "physical_root": root_note,
        },
        root_note=root_note,
    )


def _make_no_root_result(
    case_id: str,
    inputs: Mapping[str, float],
    warning: str,
    derived_parameters: Mapping[str, float] | None = None,
) -> Lab06Result:
    meta = CASES[case_id]
    device = meta["device_type"]
    root_note = _root_note_for(case_id, cutoff=False, no_root=True)
    return Lab06Result(
        case_id=case_id,
        device_type=device,
        bias_type=meta["bias_type"],
        inputs=dict(inputs),
        derived_parameters=dict(derived_parameters or {}),
        idq_ma=None,
        vgsq_v=None,
        vdsq_v=None,
        vg_v=None,
        vs_v=None,
        vd_v=None,
        status=NO_PHYSICAL_ROOT,
        model_valid=False,
        saturated=False,
        region="NO PHYSICAL ROOT",
        saturation_limit_v=None,
        saturation_margin_v=None,
        warning=warning,
        equations={
            "device_equation": _device_equation(device),
            "bias_equation": _bias_equation(case_id, inputs),
            "device_substitution": "Not evaluated: no physical root exists in the allowed VGS range.",
            "bias_substitution": "Not applicable without a physical root.",
            "node_equations": ["Q-point and node voltages are not reported for NO_PHYSICAL_ROOT."],
            "region_check": "No physical root -> NO_PHYSICAL_ROOT (not MODEL_VALID)",
            "physical_root": root_note,
        },
        root_note=root_note,
    )

def _solve_fixed(case_id: str, inputs: Mapping[str, float]) -> Lab06Result:
    device = CASES[case_id]["device_type"]
    vdd = inputs["vdd_v"]
    rd = inputs["rd_kohm"]
    vg = inputs["vg_v"]
    vgsq = vg
    vs = 0.0
    cutoff = False
    if device in (JFET, D_MOSFET):
        cutoff = vgsq <= inputs["vp_v"] + EPS
    else:
        cutoff = vgsq <= inputs["vt_v"] + EPS
    if cutoff:
        idq = 0.0
    else:
        idq = device_current_ma(device, vgsq, inputs)
    vd = vdd - idq * rd
    vdsq = vd - vs
    return _make_result(
        case_id,
        inputs,
        idq_ma=idq,
        vgsq_v=vgsq,
        vdsq_v=vdsq,
        vg_v=vg,
        vs_v=vs,
        vd_v=vd,
        cutoff=cutoff,
    )


def _solve_self(case_id: str, inputs: Mapping[str, float]) -> Lab06Result:
    device = CASES[case_id]["device_type"]
    vdd = inputs["vdd_v"]
    rd = inputs["rd_kohm"]
    rs = inputs["rs_kohm"]
    vp = inputs["vp_v"]
    vg = 0.0

    if rs == 0.0:
        vgsq = 0.0
        idq = device_current_ma(device, vgsq, inputs)
    else:
        def residual(vgs: float) -> float:
            return device_current_ma(device, vgs, inputs) + vgs / rs

        root = _bisect_root(residual, vp, 0.0)
        if root is None or not math.isfinite(root):
            return _make_no_root_result(
                case_id,
                inputs,
                "No physical root was found for the self-bias equation within "
                "VP <= VGS <= 0 V.",
            )
        vgsq = max(vp, min(0.0, root))
        idq = device_current_ma(device, vgsq, inputs)
        if idq < -EPS or abs(residual(vgsq)) > 1e-7:
            return _make_no_root_result(
                case_id,
                inputs,
                "No physically valid self-bias root satisfied both the device "
                "equation and VGS = -ID*RS.",
            )
        idq = max(0.0, idq)

    vs = idq * rs
    vd = vdd - idq * rd
    vdsq = vd - vs
    return _make_result(
        case_id,
        inputs,
        idq_ma=idq,
        vgsq_v=vgsq,
        vdsq_v=vdsq,
        vg_v=vg,
        vs_v=vs,
        vd_v=vd,
    )


def _solve_divider(case_id: str, inputs: Mapping[str, float]) -> Lab06Result:
    device = CASES[case_id]["device_type"]
    vdd = inputs["vdd_v"]
    rd = inputs["rd_kohm"]
    rs = inputs["rs_kohm"]
    r1 = inputs["r1_kohm"]
    r2 = inputs["r2_kohm"]
    vg_divider = vdd * r2 / (r1 + r2)
    derived = {"divider_vg_v": vg_divider}

    cutoff = False
    if rs == 0.0:
        vgsq = vg_divider
        if device == JFET:
            if vgsq > EPS:
                return _make_no_root_result(
                    case_id,
                    inputs,
                    f"No physical root for this JFET voltage divider: VG = "
                    f"{vg_divider:.3f} V with RS = 0 kΩ gives VGS > 0 V and "
                    "forward-biases the gate-source junction. Increase RS or "
                    "reduce VG by adjusting R1/R2.",
                    derived,
                )
            if vgsq <= inputs["vp_v"] + EPS:
                cutoff = True
                idq = 0.0
            else:
                idq = device_current_ma(device, vgsq, inputs)
        elif device == D_MOSFET:
            if vgsq <= inputs["vp_v"] + EPS:
                cutoff = True
                idq = 0.0
            else:
                idq = device_current_ma(device, vgsq, inputs)
        else:
            if vgsq <= inputs["vt_v"] + EPS:
                cutoff = True
                idq = 0.0
            else:
                idq = device_current_ma(device, vgsq, inputs)
    elif device in (JFET, D_MOSFET) and vg_divider <= inputs["vp_v"] + EPS:
        cutoff = True
        vgsq = vg_divider
        idq = 0.0
    else:
        if device == JFET:
            low, high = inputs["vp_v"], 0.0

            def residual(vgs: float) -> float:
                return device_current_ma(device, vgs, inputs) - (
                    vg_divider - vgs
                ) / rs

            root = _bisect_root(residual, low, high)
            if root is None or not math.isfinite(root):
                return _make_no_root_result(
                    case_id,
                    inputs,
                    f"No physical root exists for the JFET voltage divider "
                    f"within VP <= VGS <= 0 V: VG = {vg_divider:.3f} V with "
                    f"RS = {rs:.3f} kΩ requires more current than the device "
                    "can conduct at VGS = 0 V, or would forward-bias the gate. "
                    "Adjust R1/R2 or RS.",
                    derived,
                )
            vgsq = max(inputs["vp_v"], min(0.0, root))
            idq = device_current_ma(device, vgsq, inputs)
            if vgsq > EPS or idq < -EPS or abs(residual(vgsq)) > 1e-7:
                return _make_no_root_result(
                    case_id,
                    inputs,
                    "No physically valid JFET voltage-divider root satisfied "
                    "VP <= VGS <= 0 V and VGS = VG - ID*RS.",
                    derived,
                )
            idq = max(0.0, idq)
        elif device == D_MOSFET:
            low, high = inputs["vp_v"], vg_divider

            def residual(vgs: float) -> float:
                return device_current_ma(device, vgs, inputs) - (
                    vg_divider - vgs
                ) / rs

            if high <= low:
                return _make_no_root_result(
                    case_id,
                    inputs,
                    "No physical d-MOSFET voltage-divider root exists because "
                    "the divider gate voltage does not exceed VP.",
                    derived,
                )
            root = _bisect_root(residual, low, high)
            if root is None or not math.isfinite(root):
                return _make_no_root_result(
                    case_id,
                    inputs,
                    "No physical d-MOSFET voltage-divider root satisfied the "
                    "device equation and VGS = VG - ID*RS.",
                    derived,
                )
            vgsq = max(low, min(high, root))
            idq = device_current_ma(device, vgsq, inputs)
            if idq < -EPS or abs(residual(vgsq)) > 1e-7:
                return _make_no_root_result(
                    case_id,
                    inputs,
                    "No physically valid d-MOSFET voltage-divider root satisfied "
                    "both the device equation and VGS = VG - ID*RS.",
                    derived,
                )
            idq = max(0.0, idq)
        else:
            vt = inputs["vt_v"]
            if vg_divider <= vt + EPS:
                cutoff = True
                vgsq = vg_divider
                idq = 0.0
            else:
                low, high = vt, vg_divider

                def residual(vgs: float) -> float:
                    return device_current_ma(device, vgs, inputs) - (
                        vg_divider - vgs
                    ) / rs

                root = _bisect_root(residual, low, high)
                if root is None or not math.isfinite(root):
                    return _make_no_root_result(
                        case_id,
                        inputs,
                        "No physical e-MOSFET voltage-divider root satisfied "
                        "the square law and VGS = VG - ID*RS.",
                        derived,
                    )
                vgsq = max(low, min(high, root))
                idq = device_current_ma(device, vgsq, inputs)
                if vgsq < vt - EPS or idq < -EPS or abs(residual(vgsq)) > 1e-7:
                    return _make_no_root_result(
                        case_id,
                        inputs,
                        "No physically valid e-MOSFET voltage-divider root "
                        "satisfied VGS > VT and VGS = VG - ID*RS.",
                        derived,
                    )
                idq = max(0.0, idq)

    vs = idq * rs
    vd = vdd - idq * rd
    vdsq = vd - vs
    return _make_result(
        case_id,
        inputs,
        idq_ma=idq,
        vgsq_v=vgsq,
        vdsq_v=vdsq,
        vg_v=vg_divider,
        vs_v=vs,
        vd_v=vd,
        cutoff=cutoff,
        derived_parameters=derived,
    )


def _solve_feedback(case_id: str, inputs: Mapping[str, float]) -> Lab06Result:
    vdd = inputs["vdd_v"]
    rd = inputs["rd_kohm"]
    vt = inputs["vt_v"]
    k = inputs["k_ma_v2"]
    vs = 0.0

    if vdd <= vt + EPS:
        vgsq = vdd
        idq = 0.0
        vd = vdd
        vg = vd
        return _make_result(
            case_id,
            inputs,
            idq_ma=idq,
            vgsq_v=vgsq,
            vdsq_v=vdd,
            vg_v=vg,
            vs_v=vs,
            vd_v=vd,
            cutoff=True,
        )

    if rd == 0.0:
        vgsq = vdd
        idq = k * (vdd - vt) ** 2
    else:
        def residual(vgs: float) -> float:
            return k * (vgs - vt) ** 2 - (vdd - vgs) / rd

        root = _bisect_root(residual, vt, vdd)
        if root is None or not math.isfinite(root):
            return _make_no_root_result(
                case_id,
                inputs,
                "No physical feedback-bias root was found on VT <= VGS <= VDD.",
            )
        vgsq = max(vt, min(vdd, root))
        idq = k * (vgsq - vt) ** 2
        if vgsq < vt - EPS or idq < -EPS or abs(residual(vgsq)) > 1e-7:
            return _make_no_root_result(
                case_id,
                inputs,
                "No physically valid e-MOSFET feedback-bias root satisfied "
                "VGS = VD = VDD - ID*RD above threshold.",
            )
        idq = max(0.0, idq)

    vd = vdd - idq * rd
    vg = vd
    vdsq = vd - vs
    return _make_result(
        case_id,
        inputs,
        idq_ma=idq,
        vgsq_v=vgsq,
        vdsq_v=vdsq,
        vg_v=vg,
        vs_v=vs,
        vd_v=vd,
    )


def solve_lab06(
    case_id: str,
    params: Mapping[str, Any] | None = None,
    **kwargs: Any,
) -> Lab06Result:
    """Solve one Lab 06 case (EE01-EE09) from fixed-unit inputs.

    ``params`` and keyword arguments are merged; keyword arguments win. Only
    fields relevant to the selected topology are read, so non-applicable form
    values are ignored. Invalid or out-of-scope values raise ``ValueError``.
    A valid input set with no physical root returns status
    ``NO_PHYSICAL_ROOT`` rather than claiming ``MODEL_VALID``.
    """

    normalized = normalize_case_id(case_id)
    raw: dict[str, Any] = {}
    if params is not None:
        if not isinstance(params, Mapping):
            raise ValueError("Lab 06 parameters must be a mapping of input values.")
        raw.update(params)
    raw.update(kwargs)

    inputs = _canonical_inputs(normalized, raw)
    _validate_device(normalized, inputs)
    _validate_circuit(normalized, inputs)

    bias = CASES[normalized]["bias_type"]
    if bias == FIXED_BIAS:
        return _solve_fixed(normalized, inputs)
    if bias == SELF_BIAS:
        return _solve_self(normalized, inputs)
    if bias == VOLTAGE_DIVIDER:
        return _solve_divider(normalized, inputs)
    if bias == FEEDBACK_BIAS:
        return _solve_feedback(normalized, inputs)
    raise ValueError(f"Unsupported Lab 06 bias method: {bias}")

