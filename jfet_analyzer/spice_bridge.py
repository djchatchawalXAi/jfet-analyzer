"""Optional ngspice bridge for Lab 06 DC operating-point comparison.

The analytical solver in :mod:`jfet_analyzer.lab06_solver` is always
authoritative for the web UI. This module only:

* checks whether an ``ngspice`` executable is available,
* builds a DC netlist for any EE01-EE09 result,
* runs ngspice when available and compares the operating point, and
* returns a structured fallback result instead of raising when ngspice is
  missing, fails, or times out.

Set ``NGSPICE_PATH`` to an executable path to override PATH lookup.
"""

from __future__ import annotations

import math
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Mapping

NGSPICE_ENV_VAR = "NGSPICE_PATH"
DEFAULT_TIMEOUT_S = 5.0
MATCH = "MATCH"
MISMATCH = "MISMATCH"
UNAVAILABLE = "UNAVAILABLE"
ERROR = "ERROR"
SKIPPED = "SKIPPED"

_NODE_RE = re.compile(
    r"(?im)^\s*[(]?v\(([^)]+)\)[)]?\s*[:=]\s*([-+]?\d+(?:\.\d*)?(?:[eE][-+]?\d+)?)"
)
_CURRENT_RE = re.compile(
    r"(?im)^\s*[(]?i\(([^)]+)\)[)]?\s*[:=]\s*([-+]?\d+(?:\.\d*)?(?:[eE][-+]?\d+)?)"
)


def find_ngspice() -> str | None:
    """Return an ngspice executable path, or ``None`` when unavailable."""

    override = os.environ.get(NGSPICE_ENV_VAR, "").strip()
    if override:
        candidate = Path(override).expanduser()
        if candidate.is_file():
            return str(candidate)
        located = shutil.which(override)
        if located:
            return located
    return shutil.which("ngspice") or shutil.which("ngspice.exe")


def ngspice_status() -> dict[str, Any]:
    """Check ngspice availability without ever raising."""

    executable = find_ngspice()
    if not executable:
        return {
            "available": False,
            "executable": None,
            "version": None,
            "message": (
                "ngspice was not found on PATH; the analytical solver is used "
                "as the fallback backend."
            ),
        }
    try:
        completed = subprocess.run(
            [executable, "--version"],
            capture_output=True,
            text=True,
            timeout=3.0,
            check=False,
            encoding="utf-8",
            errors="replace",
        )
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        return {
            "available": False,
            "executable": executable,
            "version": None,
            "message": (
                f"ngspice could not be started ({exc}); using the analytical "
                "solver fallback."
            ),
        }
    output = ((completed.stdout or "") + "\n" + (completed.stderr or "")).strip()
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    version = lines[0] if lines else "ngspice (version string unavailable)"
    return {
        "available": True,
        "executable": executable,
        "version": version,
        "message": f"ngspice is available: {version}",
    }


def _num(value: Any) -> float:
    return float(value)


def _spice_number(value: float) -> str:
    return f"{value:.9g}"


def _model_card(result: Mapping[str, Any]) -> str:
    inputs = result["inputs"]
    device = result["device_type"]
    if device in ("JFET", "d-MOSFET"):
        idss_a = _num(inputs["idss_ma"]) / 1000.0
        vp = _num(inputs["vp_v"])
        beta = idss_a / (vp * vp)
        if device == "JFET":
            return (
                f".model JFETMOD NJF (VTO={_spice_number(vp)} "
                f"BETA={_spice_number(beta)} LAMBDA=0)"
            )
        # MOSFET LEVEL=1: ID = 0.5*KP*(W/L)*(VGS-VTO)^2, W/L = 1.
        kp = 2.0 * (idss_a / (vp * vp))
        return (
            f".model MOSMOD NMOS (LEVEL=1 VTO={_spice_number(vp)} "
            f"KP={_spice_number(kp)} LAMBDA=0)"
        )
    vt = _num(inputs["vt_v"])
    k_a = _num(inputs["k_ma_v2"]) / 1000.0
    return (
        f".model MOSMOD NMOS (LEVEL=1 VTO={_spice_number(vt)} "
        f"KP={_spice_number(2.0 * k_a)} LAMBDA=0)"
    )


def build_dc_netlist(result: Mapping[str, Any]) -> str:
    """Build a DC operating-point netlist for a Lab 06 result dictionary."""

    case_id = result["case_id"]
    device = result["device_type"]
    bias = result["bias_type"]
    inputs = result["inputs"]

    vdd = _num(inputs["vdd_v"])
    rd = _num(inputs["rd_kohm"])
    rs = _num(inputs["rs_kohm"]) if "rs_kohm" in inputs else 0.0

    lines = [
        f"* ENG29 2121 Lab 06 {case_id}: {device} / {bias}",
        f"* Units: V, ohm, A; analytical Q-point reference only",
        f"Vsup vdd 0 DC {_spice_number(vdd)}",
        "Vsense vdd dsense DC 0",
    ]
    if rd > 0.0:
        lines.append(f"RD dsense d {_spice_number(rd * 1000.0)}")
    else:
        lines.append("Vrdshort dsense d DC 0")

    if bias == "Fixed Bias":
        lines.append(f"Vgate g 0 DC {_spice_number(_num(inputs['vg_v']))}")
        lines.append("Vsrc s 0 DC 0")
    elif bias == "Self-Bias":
        lines.append("Vgate g 0 DC 0")
        if rs > 0.0:
            lines.append(f"RS s 0 {_spice_number(rs * 1000.0)}")
        else:
            lines.append("Vsrc s 0 DC 0")
    elif bias == "Voltage-Divider Bias":
        r1 = _num(inputs["r1_kohm"]) * 1000.0
        r2 = _num(inputs["r2_kohm"]) * 1000.0
        lines.append(f"R1 vdd g {_spice_number(r1)}")
        lines.append(f"R2 g 0 {_spice_number(r2)}")
        if rs > 0.0:
            lines.append(f"RS s 0 {_spice_number(rs * 1000.0)}")
        else:
            lines.append("Vsrc s 0 DC 0")
    elif bias == "Drain-to-Gate Feedback Bias":
        rg = _num(inputs["rg_kohm"]) * 1000.0
        if rg > 0.0:
            lines.append(f"RG d g {_spice_number(rg)}")
        else:
            lines.append("Vfb d g DC 0")
        lines.append("Vsrc s 0 DC 0")
    else:
        raise ValueError(f"Unsupported bias type for netlist: {bias}")

    if device == "JFET":
        lines.append("J1 d g s JFETMOD")
    else:
        lines.append("M1 d g s s MOSMOD W=100u L=100u")

    lines.extend(
        [
            _model_card(result),
            ".op",
            ".control",
            "op",
            "print v(d) v(g) v(s) v(dsense) i(vsense)",
            "quit",
            ".endc",
            ".end",
        ]
    )
    return "\n".join(lines) + "\n"


def parse_ngspice_output(text: str) -> dict[str, float]:
    """Parse node voltages and source currents from ngspice text output."""

    values: dict[str, float] = {}
    for match in _NODE_RE.finditer(text or ""):
        try:
            values[match.group(1).strip().lower()] = float(match.group(2))
        except ValueError:
            continue
    for match in _CURRENT_RE.finditer(text or ""):
        try:
            values["i_" + match.group(1).strip().lower()] = float(match.group(2))
        except ValueError:
            continue
    return values


def run_ngspice(
    netlist: str,
    executable: str | None = None,
    timeout: float = DEFAULT_TIMEOUT_S,
) -> dict[str, Any]:
    """Run a netlist with ngspice in batch mode and parse its output safely."""

    exe = executable or find_ngspice()
    if not exe:
        return {
            "ok": False,
            "returncode": None,
            "output": "",
            "nodes": {},
            "error": "ngspice executable was not found.",
        }
    try:
        with tempfile.TemporaryDirectory(prefix="jfet_lab06_") as temp_dir:
            path = Path(temp_dir) / "lab06.cir"
            path.write_text(netlist, encoding="utf-8")
            completed = subprocess.run(
                [exe, "-b", str(path)],
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
                encoding="utf-8",
                errors="replace",
            )
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        return {
            "ok": False,
            "returncode": None,
            "output": "",
            "nodes": {},
            "error": f"ngspice run failed: {exc}",
        }

    output = ((completed.stdout or "") + "\n" + (completed.stderr or "")).strip()
    nodes = parse_ngspice_output(output)
    if completed.returncode != 0:
        tail = output.splitlines()[-3:] if output else []
        return {
            "ok": False,
            "returncode": completed.returncode,
            "output": output,
            "nodes": nodes,
            "error": (
                f"ngspice exited with code {completed.returncode}"
                + (": " + " | ".join(tail) if tail else "")
            ),
        }
    if "d" not in nodes:
        return {
            "ok": False,
            "returncode": completed.returncode,
            "output": output,
            "nodes": nodes,
            "error": "ngspice output did not include a drain voltage v(d).",
        }
    return {
        "ok": True,
        "returncode": completed.returncode,
        "output": output,
        "nodes": nodes,
        "error": None,
    }


def compare_operating_points(
    analytical: Mapping[str, Any],
    spice: Mapping[str, Any],
    *,
    abs_tol: float = 0.05,
    rel_tol: float = 0.01,
) -> dict[str, Any]:
    """Compare IDQ/VGSQ/VDSQ values from two backends with tolerances."""

    keys = ("idq_ma", "vgsq_v", "vdsq_v")
    differences: dict[str, float] = {}
    tolerances: dict[str, float] = {}
    for key in keys:
        reference = float(analytical[key])
        measured = float(spice[key])
        differences[key] = measured - reference
        tolerances[key] = max(abs_tol, rel_tol * abs(reference))
    passed = all(
        abs(differences[key]) <= tolerances[key] + 1e-12 for key in keys
    )
    return {
        "status": MATCH if passed else MISMATCH,
        "passed": passed,
        "differences": differences,
        "tolerances": tolerances,
    }


def _extract_spice_q_point(
    result: Mapping[str, Any], nodes: Mapping[str, float]
) -> dict[str, float]:
    inputs = result["inputs"]
    vd = float(nodes["d"])
    vg = float(nodes.get("g", 0.0))
    vs = float(nodes.get("s", 0.0))
    dsense = float(nodes.get("dsense", inputs["vdd_v"]))
    rd = float(inputs["rd_kohm"])
    rs = float(inputs["rs_kohm"]) if "rs_kohm" in inputs else 0.0
    if rd > 0.0:
        id_ma = (dsense - vd) / rd
    elif rs > 0.0:
        id_ma = vs / rs
    else:
        id_ma = abs(float(nodes.get("i_vsense", 0.0))) * 1000.0
    return {
        "idq_ma": id_ma,
        "vgsq_v": vg - vs,
        "vdsq_v": vd - vs,
    }


def compare_with_ngspice(
    result: Mapping[str, Any],
    *,
    executable: str | None = None,
    timeout: float = DEFAULT_TIMEOUT_S,
) -> dict[str, Any]:
    """Run ngspice if available and compare its Q-point to the solver result.

    This function never raises for missing ngspice, a failed subprocess, a
    timeout, or malformed output; it reports an explanatory fallback status.
    """

    analytical = {
        "idq_ma": result["q_point"]["idq_ma"],
        "vgsq_v": result["q_point"]["vgsq_v"],
        "vdsq_v": result["q_point"]["vdsq_v"],
    }
    netlist = build_dc_netlist(result)
    if any(analytical[key] is None for key in analytical):
        return {
            "available": bool(find_ngspice()),
            "backend": "analytical_fallback",
            "status": SKIPPED,
            "message": "No analytical Q-point is available to compare with ngspice.",
            "analytical": analytical,
            "spice": None,
            "differences": None,
            "tolerances": None,
            "netlist": netlist,
        }

    status = ngspice_status()
    if not status["available"]:
        return {
            "available": False,
            "backend": "analytical_fallback",
            "status": UNAVAILABLE,
            "message": status["message"],
            "executable": status.get("executable"),
            "version": status.get("version"),
            "analytical": analytical,
            "spice": None,
            "differences": None,
            "tolerances": None,
            "netlist": netlist,
        }

    run = run_ngspice(
        netlist,
        executable=executable or status.get("executable"),
        timeout=timeout,
    )
    if not run["ok"]:
        return {
            "available": True,
            "backend": "analytical_fallback",
            "status": ERROR,
            "message": f"{run['error']}; the analytical solver remains the fallback.",
            "executable": status.get("executable"),
            "version": status.get("version"),
            "analytical": analytical,
            "spice": None,
            "differences": None,
            "tolerances": None,
            "netlist": netlist,
            "output": run["output"],
        }

    try:
        spice_op = _extract_spice_q_point(result, run["nodes"])
        if not all(math.isfinite(value) for value in spice_op.values()):
            raise ValueError("non-finite SPICE operating point")
        comparison = compare_operating_points(analytical, spice_op)
    except (KeyError, TypeError, ValueError) as exc:
        return {
            "available": True,
            "backend": "analytical_fallback",
            "status": ERROR,
            "message": (
                f"ngspice output could not be interpreted ({exc}); the "
                "analytical solver remains the fallback."
            ),
            "executable": status.get("executable"),
            "version": status.get("version"),
            "analytical": analytical,
            "spice": None,
            "differences": None,
            "tolerances": None,
            "netlist": netlist,
            "output": run["output"],
        }

    if comparison["status"] == MATCH:
        message = "ngspice operating point matches the analytical solver within tolerance."
    else:
        message = (
            "ngspice operating point differs from the analytical solver beyond "
            "tolerance; inspect the netlist and model parameters."
        )
    return {
        "available": True,
        "backend": "ngspice",
        "status": comparison["status"],
        "message": message,
        "executable": status.get("executable"),
        "version": status.get("version"),
        "analytical": analytical,
        "spice": spice_op,
        "differences": comparison["differences"],
        "tolerances": comparison["tolerances"],
        "netlist": netlist,
        "output": run["output"],
    }
