"""N-channel JFET DC self-bias Q-point solver (ENG29 2121 Lab 05).

Units used throughout:
- IDSS, IDQ: mA
- VP, VGS, VGSQ, VDD, VDSQ: V
- RD, RS: kOhm

Voltage drops use the consistent identity mA * kOhm = V.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

EPS = 1e-9
SATURATED = "SATURATED"
SATURATION_WARNING = "SATURATION_WARNING"
MODEL_SCOPE = "the N-channel JFET Lab 05 model scope"
_BISECTION_TOL = 1e-13
_MAX_BISECTION_ITERATIONS = 200


@dataclass(frozen=True)
class SelfBiasResult:
    """Result of the ideal DC self-bias Q-point calculation."""

    idss_ma: float
    vp_v: float
    vdd_v: float
    rd_kohm: float
    rs_kohm: float
    idq_ma: float
    vgsq_v: float
    vdsq_v: float
    saturation_limit_v: float
    saturation_margin_v: float
    saturated: bool
    status: str
    warning: str | None


def _require_finite(value: float, name: str, unit: str) -> None:
    if not math.isfinite(value):
        raise ValueError(f"{name} ({unit}) must be a finite number.")


def _validate_device_parameters(idss_ma: float, vp_v: float) -> None:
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


def validate_self_bias_parameters(
    idss_ma: float,
    vp_v: float,
    vdd_v: float,
    rd_kohm: float,
    rs_kohm: float,
) -> None:
    """Validate fixed-unit N-channel JFET self-bias parameters."""

    _validate_device_parameters(idss_ma, vp_v)
    _require_finite(vdd_v, "VDD", "V")
    _require_finite(rd_kohm, "RD", "kOhm")
    _require_finite(rs_kohm, "RS", "kOhm")
    if vdd_v < 0:
        raise ValueError("VDD (V) must be greater than or equal to 0.")
    if rd_kohm < 0:
        raise ValueError("RD (kOhm) must be greater than or equal to 0.")
    if rs_kohm < 0:
        raise ValueError("RS (kOhm) must be greater than or equal to 0.")


def shockley_id_ma(vgs_v: float, idss_ma: float, vp_v: float) -> float:
    """Return ID (mA) for the Lab 05 Shockley/cutoff transfer rules."""

    _validate_device_parameters(idss_ma, vp_v)
    _require_finite(vgs_v, "VGS", "V")
    if vgs_v > EPS:
        raise ValueError(
            f"VGS (V) = {vgs_v:.3f} V is outside {MODEL_SCOPE}; VGS must be <= 0 V."
        )
    if vgs_v <= vp_v + EPS:
        return 0.0
    return idss_ma * (1.0 - vgs_v / vp_v) ** 2


def _solve_vgs_bisection(idss_ma: float, vp_v: float, rs_kohm: float) -> float:
    """Solve IDSS*(1 - VGS/VP)^2 + VGS/RS = 0 on the physically valid bracket [VP, 0]."""

    def residual(vgs_v: float) -> float:
        return shockley_id_ma(vgs_v, idss_ma, vp_v) + vgs_v / rs_kohm

    low = vp_v
    high = 0.0
    f_low = residual(low)
    f_high = residual(high)
    if not (f_low < 0.0 < f_high):
        raise ValueError(
            "No physically valid self-bias solution was found within VP <= VGS <= 0 V."
        )

    for _ in range(_MAX_BISECTION_ITERATIONS):
        mid = 0.5 * (low + high)
        if mid == low or mid == high:
            break
        f_mid = residual(mid)
        if abs(f_mid) <= _BISECTION_TOL or (high - low) <= _BISECTION_TOL:
            low = high = mid
            break
        if f_mid < 0.0:
            low = mid
        else:
            high = mid

    return 0.5 * (low + high)


def solve_self_bias(
    idss_ma: float,
    vp_v: float,
    vdd_v: float,
    rd_kohm: float,
    rs_kohm: float,
) -> SelfBiasResult:
    """Solve the coupled self-bias equations and check saturation validity.

    Gate is grounded (VG = 0 V, IG = 0), so VGS = -ID * RS. For RS > 0, the
    Shockley/self-bias intersection is solved by bisection on VGS in [VP, 0],
    which brackets the unique physical root and excludes the non-physical
    quadratic root with VGS < VP. The final root is checked against
    VP <= VGS <= 0 and 0 <= ID <= IDSS before VDS and saturation are evaluated.
    """

    validate_self_bias_parameters(idss_ma, vp_v, vdd_v, rd_kohm, rs_kohm)

    if rs_kohm == 0.0:
        idq_ma = float(idss_ma)
        vgsq_v = 0.0
    else:
        vgsq_v = _solve_vgs_bisection(idss_ma, vp_v, rs_kohm)
        idq_ma = shockley_id_ma(vgsq_v, idss_ma, vp_v)

        if not (
            vp_v - EPS <= vgsq_v <= EPS
            and -EPS <= idq_ma <= idss_ma + EPS
        ):
            raise ValueError(
                "No physically valid self-bias solution was found within "
                "VP <= VGS <= 0 V and 0 <= ID <= IDSS."
            )
        vgsq_v = max(vp_v, min(0.0, vgsq_v))
        idq_ma = max(0.0, min(idss_ma, idq_ma))

    vdsq_v = vdd_v - idq_ma * (rd_kohm + rs_kohm)
    saturation_limit_v = vgsq_v - vp_v
    saturation_margin_v = vdsq_v - saturation_limit_v
    saturated = saturation_margin_v >= -EPS and vdsq_v >= -EPS

    if saturated:
        status = SATURATED
        warning = None
    else:
        status = SATURATION_WARNING
        warning = (
            f"Saturation condition not met: VDSQ = {vdsq_v:.3f} V "
            f"< VGSQ - VP = {saturation_limit_v:.3f} V. "
            "The Shockley saturation model is not verified at this operating point; "
            "these trial values are not a valid saturated Q-point."
        )

    return SelfBiasResult(
        idss_ma=idss_ma,
        vp_v=vp_v,
        vdd_v=vdd_v,
        rd_kohm=rd_kohm,
        rs_kohm=rs_kohm,
        idq_ma=idq_ma,
        vgsq_v=vgsq_v,
        vdsq_v=vdsq_v,
        saturation_limit_v=saturation_limit_v,
        saturation_margin_v=saturation_margin_v,
        saturated=saturated,
        status=status,
        warning=warning,
    )
