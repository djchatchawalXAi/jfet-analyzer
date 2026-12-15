"""Shockley-model transfer characteristic for an N-channel JFET (Lab 05)."""

from __future__ import annotations

import math
from dataclasses import dataclass

EPS = 1e-9
CUTOFF = "CUTOFF"
SHOCKLEY = "SHOCKLEY"
DEFAULT_VGS_STEP = 0.1
MIN_SWEEP_POINTS = 2
MAX_SWEEP_POINTS = 1000
MODEL_SCOPE = "the N-channel JFET Lab 05 model scope"


@dataclass(frozen=True)
class TransferPoint:
    """One point of the transfer characteristic."""

    vgs_v: float
    id_ma: float | None
    status: str


def _require_finite(value: float, name: str, unit: str) -> None:
    if not math.isfinite(value):
        raise ValueError(f"{name} ({unit}) must be a finite number.")


def validate_device_parameters(idss_ma: float, vp_v: float) -> None:
    """Validate the fixed-unit N-channel JFET parameters for Lab 05."""

    _require_finite(idss_ma, "IDSS", "mA")
    _require_finite(vp_v, "VP", "V")
    if idss_ma <= 0:
        raise ValueError(
            f"IDSS (mA) must be greater than 0; this input is outside {MODEL_SCOPE}."
        )
    if vp_v >= 0:
        raise ValueError(
            f"VP (V) must be less than 0; this input is outside {MODEL_SCOPE}."
        )


def evaluate_transfer_point(vgs_v: float, idss_ma: float, vp_v: float) -> TransferPoint:
    """Classify one VGS value and calculate ID (mA) when the Lab 05 model applies."""

    validate_device_parameters(idss_ma, vp_v)
    _require_finite(vgs_v, "VGS", "V")

    if vgs_v > EPS:
        raise ValueError(
            f"VGS (V) = {vgs_v:.3f} V is outside {MODEL_SCOPE}; "
            "VGS must be <= 0 V."
        )
    if vgs_v <= vp_v + EPS:
        return TransferPoint(vgs_v=vgs_v, id_ma=0.0, status=CUTOFF)

    id_ma = idss_ma * (1.0 - vgs_v / vp_v) ** 2
    return TransferPoint(vgs_v=vgs_v, id_ma=id_ma, status=SHOCKLEY)


def build_vgs_sweep(start_v: float, stop_v: float, step_v: float) -> list[float]:
    """Build an increasing VGS sweep that always includes start and stop."""

    _require_finite(start_v, "VGS_start", "V")
    _require_finite(stop_v, "VGS_stop", "V")
    _require_finite(step_v, "VGS_step", "V")

    if start_v > stop_v:
        raise ValueError("VGS_start (V) must be <= VGS_stop (V).")
    if step_v <= 0:
        raise ValueError("VGS_step (V) must be greater than 0.")

    points: list[float] = []
    index = 0
    while True:
        value = start_v + index * step_v
        if value > stop_v + EPS:
            break
        if abs(value - stop_v) <= EPS:
            value = stop_v
        points.append(value)
        if len(points) > MAX_SWEEP_POINTS:
            raise ValueError(
                "Sweep must produce between 2 and 1000 points; "
                "reduce the VGS range or increase VGS_step (V)."
            )
        index += 1

    if not points or abs(points[-1] - stop_v) > EPS:
        points.append(stop_v)

    if not MIN_SWEEP_POINTS <= len(points) <= MAX_SWEEP_POINTS:
        raise ValueError(
            "Sweep must produce between 2 and 1000 points; "
            "check VGS_start (V), VGS_stop (V), and VGS_step (V)."
        )
    return points


def build_auto_vgs_sweep(vp_v: float) -> list[float]:
    """Sweep automatically from VP to 0 V with the Lab 05 default step."""

    _require_finite(vp_v, "VP", "V")
    if vp_v >= 0:
        raise ValueError(
            f"VP (V) must be less than 0; this input is outside {MODEL_SCOPE}."
        )
    return build_vgs_sweep(vp_v, 0.0, DEFAULT_VGS_STEP)


def calculate_transfer_curve(idss_ma: float, vp_v: float) -> list[TransferPoint]:
    """Calculate the automatic VP-to-0 V transfer characteristic."""

    validate_device_parameters(idss_ma, vp_v)
    sweep = build_auto_vgs_sweep(vp_v)
    return [evaluate_transfer_point(vgs_v, idss_ma, vp_v) for vgs_v in sweep]


def calculate_transfer_characteristic(
    idss_ma: float,
    vp_v: float,
    start_v: float,
    stop_v: float,
    step_v: float,
) -> list[TransferPoint]:
    """Calculate transfer points for a caller-supplied VGS sweep."""

    validate_device_parameters(idss_ma, vp_v)
    sweep = build_vgs_sweep(start_v, stop_v, step_v)
    return [evaluate_transfer_point(vgs_v, idss_ma, vp_v) for vgs_v in sweep]
