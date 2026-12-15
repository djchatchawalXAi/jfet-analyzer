"""Prompt-based CLI for the N-channel JFET Lab 05 transfer + self-bias workflow.

The terminal presentation uses the SUT Fantasy palette with ANSI truecolour
when stdout/stderr is attached to a terminal; piped or redirected output stays
plain text for clean logs and tests.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Callable, TextIO

from .plot import (
    DEFAULT_TRANSFER_PLOT_PATH,
    SUT_CREAM,
    SUT_GOLD,
    SUT_GOLD_LIGHT,
    SUT_ORANGE,
    build_transfer_figure,
    close_transfer_figure,
    save_transfer_figure,
    show_transfer_figure,
)
from .transfer import (
    DEFAULT_VGS_STEP,
    SHOCKLEY,
    TransferPoint,
    calculate_transfer_curve,
    evaluate_transfer_point,
)
from src.self_bias import SATURATED, SelfBiasResult, solve_self_bias

Paint = Callable[[str, str, bool], str]


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    value = hex_color.lstrip("#")
    return tuple(int(value[index : index + 2], 16) for index in (0, 2, 4))


def _supports_color(stream: TextIO) -> bool:
    try:
        return bool(stream.isatty())
    except (AttributeError, OSError, ValueError):
        return False


def _make_painter(enabled: bool) -> Paint:
    def paint(text: str, color: str, bold: bool = False) -> str:
        if not enabled:
            return text
        red, green, blue = _hex_to_rgb(color)
        weight = "1" if bold else "0"
        return f"\x1b[{weight};38;2;{red};{green};{blue}m{text}\x1b[0m"

    return paint


def _read_number(
    stdin: TextIO,
    stdout: TextIO,
    name: str,
    unit: str,
    paint: Paint,
) -> float:
    stdout.write(paint(f"{name} ({unit})", SUT_GOLD, True) + paint(": ", SUT_ORANGE))
    stdout.flush()
    line = stdin.readline()
    if line == "":
        raise ValueError(f"{name} ({unit}) is missing; enter a numeric value.")
    text = line.strip()
    if not text:
        raise ValueError(f"{name} ({unit}) is empty; enter a numeric value.")
    try:
        return float(text)
    except ValueError:
        raise ValueError(
            f"{name} ({unit}) must be a number without unit text."
        ) from None


def _read_optional_number(
    stdin: TextIO,
    stdout: TextIO,
    name: str,
    unit: str,
    paint: Paint,
) -> float | None:
    hint = "[optional single test point; press Enter to skip]"
    stdout.write(
        paint(f"{name} ({unit})", SUT_GOLD, True)
        + " "
        + paint(hint, SUT_GOLD_LIGHT)
        + paint(": ", SUT_ORANGE)
    )
    stdout.flush()
    line = stdin.readline()
    if line == "" or not line.strip():
        return None
    try:
        return float(line.strip())
    except ValueError:
        raise ValueError(
            f"{name} ({unit}) must be a number without unit text."
        ) from None


def _format_table(points: list[TransferPoint], paint: Paint) -> str:
    lines = [
        paint(
            "Transfer Characteristic (Shockley model; SHOCKLEY values assume saturation, VDS not checked)",
            SUT_GOLD_LIGHT,
            True,
        ),
        paint(f"{'VGS (V)':>10}", SUT_GOLD, True)
        + "  "
        + paint(f"{'ID (mA)':>10}", SUT_GOLD, True)
        + "  "
        + paint(f"{'Status':<10}", SUT_GOLD, True),
        paint(f"{'-' * 10}  {'-' * 10}  {'-' * 10}", SUT_ORANGE),
    ]
    for point in points:
        id_text = "--" if point.id_ma is None else f"{point.id_ma:.3f}"
        status_color = SUT_ORANGE if point.status == SHOCKLEY else SUT_GOLD_LIGHT
        lines.append(
            paint(f"{point.vgs_v:>10.3f}", SUT_CREAM)
            + "  "
            + paint(f"{id_text:>10}", SUT_CREAM)
            + "  "
            + paint(f"{point.status:<10}", status_color, True)
        )
    return "\n".join(lines)


def _format_test_point(test_point: TransferPoint, paint: Paint) -> str:
    id_ma = 0.0 if test_point.id_ma is None else test_point.id_ma
    status_color = SUT_ORANGE if test_point.status == SHOCKLEY else SUT_GOLD_LIGHT
    return "\n".join(
        [
            paint("Single VGS test point:", SUT_GOLD, True),
            paint(f"  VGS = {test_point.vgs_v:.3f} V", SUT_CREAM),
            paint(f"  ID = {id_ma:.3f} mA", SUT_CREAM),
            paint(f"  Status: {test_point.status}", status_color, True),
            paint("  Highlighted on the transfer curve.", SUT_GOLD_LIGHT),
        ]
    )


def _format_self_bias(result: SelfBiasResult, paint: Paint) -> str:
    comparison = ">=" if result.saturated else "<"
    status_color = SUT_GOLD if result.saturated else SUT_ORANGE
    lines = [
        paint(
            "Self-Bias Q-Point (Gate grounded: VG = 0 V, IG = 0):",
            SUT_GOLD,
            True,
        ),
        paint(f"  IDQ = {result.idq_ma:.3f} mA", SUT_CREAM),
        paint(f"  VGSQ = {result.vgsq_v:.3f} V", SUT_CREAM),
        paint(f"  VDSQ = {result.vdsq_v:.3f} V", SUT_CREAM),
        paint(
            f"  Saturation limit VGSQ - VP = {result.saturation_limit_v:.3f} V",
            SUT_GOLD_LIGHT,
        ),
        paint(
            f"  Saturation check: VDSQ = {result.vdsq_v:.3f} V {comparison} "
            f"VGSQ - VP = {result.saturation_limit_v:.3f} V",
            SUT_GOLD_LIGHT,
        ),
        paint(f"  Status: {result.status}", status_color, True),
    ]
    if result.warning:
        lines.append(paint(f"  WARNING: {result.warning}", SUT_ORANGE, True))
    return "\n".join(lines)


def run_transfer_cli(
    stdin: TextIO,
    stdout: TextIO,
    stderr: TextIO,
    plot_path: str | Path = DEFAULT_TRANSFER_PLOT_PATH,
    show_plot: bool = True,
) -> int:
    """Run the Lab 05 transfer + self-bias workflow and return exit status."""

    paint_out = _make_painter(_supports_color(stdout))
    paint_err = _make_painter(_supports_color(stderr))

    stdout.write(paint_out("=" * 80, SUT_ORANGE) + "\n")
    stdout.write(
        paint_out("  SUT ARCANE JFET ANALYZER", SUT_GOLD, True)
        + paint_out("  |  N-Channel JFET Transfer + Self-Bias - Lab 05", SUT_CREAM)
        + "\n"
    )
    stdout.write(paint_out("=" * 80, SUT_ORANGE) + "\n")
    stdout.write(
        paint_out(
            "Transfer Characteristic + DC Self-Bias Q-Point (Shockley model)",
            SUT_GOLD_LIGHT,
        )
        + "\n\n"
    )
    stdout.flush()

    try:
        idss_ma = _read_number(stdin, stdout, "IDSS", "mA", paint_out)
        vp_v = _read_number(stdin, stdout, "VP", "V", paint_out)
        single_vgs_v = _read_optional_number(
            stdin, stdout, "VGS", "V", paint_out
        )
        vdd_v = _read_number(stdin, stdout, "VDD", "V", paint_out)
        rd_kohm = _read_number(stdin, stdout, "RD", "kOhm", paint_out)
        rs_kohm = _read_number(stdin, stdout, "RS", "kOhm", paint_out)

        points = calculate_transfer_curve(idss_ma, vp_v)
        test_point = (
            evaluate_transfer_point(single_vgs_v, idss_ma, vp_v)
            if single_vgs_v is not None
            else None
        )
        self_bias_result = solve_self_bias(
            idss_ma,
            vp_v,
            vdd_v,
            rd_kohm,
            rs_kohm,
        )
    except ValueError as exc:
        stderr.write(paint_err(f"Error: {exc}", SUT_ORANGE, True) + "\n")
        return 2

    stdout.write("\n")
    stdout.write(paint_out("Inputs:", SUT_GOLD, True) + "\n")
    stdout.write(paint_out(f"  IDSS = {idss_ma:.3f} mA", SUT_CREAM) + "\n")
    stdout.write(paint_out(f"  VP = {vp_v:.3f} V", SUT_CREAM) + "\n")
    stdout.write(
        paint_out(
            "  VGS sweep: "
            f"{points[0].vgs_v:.3f} V to {points[-1].vgs_v:.3f} V "
            f"(auto, step = {DEFAULT_VGS_STEP:.3f} V, {len(points)} points)",
            SUT_GOLD_LIGHT,
        )
        + "\n"
    )
    if test_point is None:
        stdout.write(
            paint_out(
                "  Single VGS test point: skipped (full sweep only)",
                SUT_CREAM,
            )
            + "\n"
        )
    else:
        stdout.write(
            paint_out(
                f"  Single VGS test point: {test_point.vgs_v:.3f} V",
                SUT_CREAM,
            )
            + "\n"
        )
    stdout.write(paint_out(f"  VDD = {vdd_v:.3f} V", SUT_CREAM) + "\n")
    stdout.write(paint_out(f"  RD = {rd_kohm:.3f} kOhm", SUT_CREAM) + "\n")
    stdout.write(paint_out(f"  RS = {rs_kohm:.3f} kOhm", SUT_CREAM) + "\n\n")

    stdout.write(_format_table(points, paint_out))
    stdout.write("\n")

    if test_point is not None:
        stdout.write("\n")
        stdout.write(_format_test_point(test_point, paint_out))
        stdout.write("\n")

    stdout.write("\n")
    stdout.write(_format_self_bias(self_bias_result, paint_out))
    stdout.write("\n")

    title = (
        "N-Channel JFET Transfer Characteristic "
        f"(IDSS = {idss_ma:.3f} mA, VP = {vp_v:.3f} V)"
    )
    fig, _ = build_transfer_figure(
        points,
        test_point=test_point,
        title=title,
        self_bias_result=self_bias_result,
    )
    try:
        target = save_transfer_figure(fig, plot_path)
        stdout.write("\n")
        stdout.write(paint_out(f"Plot saved to: {target}", SUT_GOLD, True) + "\n")
        if show_plot:
            stdout.write(
                paint_out(
                    "Opening matplotlib plot window (close the window to finish)...",
                    SUT_ORANGE,
                    True,
                )
                + "\n"
            )
        stdout.flush()
        if show_plot:
            show_transfer_figure(fig)
    finally:
        close_transfer_figure(fig)

    return 0


def main() -> None:
    raise SystemExit(run_transfer_cli(sys.stdin, sys.stdout, sys.stderr))
