"""Matplotlib plot for the N-channel JFET transfer characteristic.

Styled with a vibrant Fantasy / Arcane-inspired SUT palette:
midnight backgrounds, SUT Orange (#F26522), and SUT Gold (#FDB913 / #FFE082).
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.patheffects as path_effects
import matplotlib.pyplot as plt

from .transfer import TransferPoint
from src.self_bias import SelfBiasResult

# SUT Fantasy / Arcane palette
FIGURE_BACKGROUND = "#120F1D"
AXES_BACKGROUND = "#1B162B"
CALLOUT_BACKGROUND = "#241B3A"
SUT_ORANGE = "#F26522"
SUT_GOLD = "#FDB913"
SUT_GOLD_LIGHT = "#FFE082"
SUT_CREAM = "#FFF8E7"
MARKER_GOLD = "#FFD166"
BEACON_CORE = "#FFF3B0"

DEFAULT_TRANSFER_PLOT_PATH = Path("outputs") / "transfer_curve.png"
PLOT_DPI = 200


def _plottable_points(points: list[TransferPoint]) -> list[TransferPoint]:
    return [point for point in points if point.id_ma is not None]


def build_transfer_figure(
    points: list[TransferPoint],
    test_point: TransferPoint | None = None,
    title: str | None = None,
    self_bias_result: SelfBiasResult | None = None,
):
    """Build the themed matplotlib figure for ID (mA) versus VGS (V).

    When ``self_bias_result`` is supplied, the self-bias line and Q-point
    beacon/callout are overlaid on the transfer characteristic.
    """

    plottable = _plottable_points(points)
    if len(plottable) < 2:
        raise ValueError("At least two transfer points are required to draw the plot.")
    if test_point is not None and test_point.id_ma is None:
        raise ValueError("The single test point has no drain current to plot.")

    fig, ax = plt.subplots(figsize=(9.0, 5.5))
    fig.patch.set_facecolor(FIGURE_BACKGROUND)
    ax.set_facecolor(AXES_BACKGROUND)

    x_values = [point.vgs_v for point in plottable]
    y_values = [float(point.id_ma) for point in plottable]

    # Translucent SUT Gold fill under the curve (layered for a soft glow gradient).
    ax.fill_between(
        x_values,
        y_values,
        0,
        color=SUT_GOLD,
        alpha=0.16,
        linewidth=0,
        zorder=0.9,
    )
    ax.fill_between(
        x_values,
        [0.52 * value for value in y_values],
        0,
        color=SUT_GOLD_LIGHT,
        alpha=0.13,
        linewidth=0,
        zorder=1.0,
    )

    # Multi-layer outer glow behind the crisp main curve.
    for width, color, alpha, zorder in (
        (10.0, SUT_GOLD, 0.10, 2.0),
        (6.5, SUT_ORANGE, 0.18, 2.1),
        (3.8, SUT_ORANGE, 0.26, 2.2),
    ):
        ax.plot(
            x_values,
            y_values,
            color=color,
            linewidth=width,
            alpha=alpha,
            solid_capstyle="round",
            solid_joinstyle="round",
            zorder=zorder,
            label="_nolegend_",
        )

    # Main Shockley curve with bright SUT Gold markers and SUT Orange edges.
    ax.plot(
        x_values,
        y_values,
        color=SUT_ORANGE,
        linewidth=2.2,
        marker="o",
        markersize=3.8,
        markerfacecolor=MARKER_GOLD,
        markeredgecolor=SUT_ORANGE,
        markeredgewidth=0.8,
        solid_capstyle="round",
        zorder=4,
        label="Shockley transfer curve (VDS not checked)",
    )

    if self_bias_result is not None:
        result = self_bias_result

        # Self-bias line VGS = -ID * RS, or ID = -VGS / RS (mA with V and kOhm).
        if result.rs_kohm > 0.0:
            line_x = [result.vp_v, 0.0]
            line_y = [-result.vp_v / result.rs_kohm, 0.0]
            ax.plot(
                line_x,
                line_y,
                color=SUT_GOLD,
                linewidth=5.0,
                alpha=0.10,
                zorder=2.9,
                label="_nolegend_",
            )
            ax.plot(
                line_x,
                line_y,
                color=SUT_GOLD_LIGHT,
                linewidth=1.6,
                linestyle=(0, (4, 3)),
                zorder=3.0,
                label=(
                    "Self-bias line: VGS = -ID * RS "
                    f"(RS = {result.rs_kohm:.3f} kOhm)"
                ),
            )

        # Q-point beacon: SUT Orange halo, SUT Gold inner glow, diamond core.
        q_vgs = float(result.vgsq_v)
        q_id = float(result.idq_ma)
        for marker_size, color, alpha, zorder in (
            (27.0, SUT_ORANGE, 0.16, 5.2),
            (17.0, SUT_GOLD, 0.30, 5.3),
        ):
            ax.plot(
                [q_vgs],
                [q_id],
                linestyle="None",
                marker="D",
                markersize=marker_size,
                markerfacecolor=color,
                markeredgecolor=color,
                markeredgewidth=0.0,
                alpha=alpha,
                zorder=zorder,
                label="_nolegend_",
            )
        q_label = (
            f"Q-point ({result.status}): "
            f"VGSQ = {result.vgsq_v:.3f} V, IDQ = {result.idq_ma:.3f} mA, "
            f"VDSQ = {result.vdsq_v:.3f} V"
        )
        ax.plot(
            [q_vgs],
            [q_id],
            linestyle="None",
            marker="D",
            markersize=8.5,
            markerfacecolor=MARKER_GOLD,
            markeredgecolor=SUT_ORANGE,
            markeredgewidth=1.8,
            zorder=6.2,
            label=q_label,
        )

        q_text = (
            f"Q-point ({result.status})\n"
            f"VGSQ = {result.vgsq_v:.3f} V, IDQ = {result.idq_ma:.3f} mA\n"
            f"VDSQ = {result.vdsq_v:.3f} V "
            f"(limit VGSQ - VP = {result.saturation_limit_v:.3f} V)"
        )
        max_id_for_offset = max(y_values) if y_values else 0.0
        if q_id < 0.25 * max_id_for_offset:
            q_offset = (20, 34)
        elif q_vgs > -0.25:
            q_offset = (-155, -48)
        else:
            q_offset = (20, -62)
        border_color = SUT_GOLD if result.saturated else SUT_ORANGE
        ax.annotate(
            q_text,
            xy=(q_vgs, q_id),
            xytext=q_offset,
            textcoords="offset points",
            color=SUT_CREAM,
            fontsize=9.0,
            fontweight="bold",
            bbox={
                "boxstyle": "round,pad=0.55",
                "facecolor": CALLOUT_BACKGROUND,
                "edgecolor": border_color,
                "linewidth": 1.6,
                "alpha": 0.96,
            },
            arrowprops={
                "arrowstyle": "-|>",
                "color": SUT_ORANGE,
                "linewidth": 1.6,
                "connectionstyle": "arc3,rad=-0.2",
                "shrinkA": 6,
                "shrinkB": 12,
            },
            zorder=7,
        )

    if test_point is not None:
        vgs_v = float(test_point.vgs_v)
        id_ma = float(test_point.id_ma)

        # Arcane beacon: SUT Orange halo, SUT Gold inner glow, warm cream core.
        ax.plot(
            [vgs_v],
            [id_ma],
            linestyle="None",
            marker="o",
            markersize=30.0,
            markerfacecolor=SUT_ORANGE,
            markeredgecolor=SUT_ORANGE,
            markeredgewidth=0.0,
            alpha=0.14,
            zorder=5.0,
            label="_nolegend_",
        )
        ax.plot(
            [vgs_v],
            [id_ma],
            linestyle="None",
            marker="o",
            markersize=19.0,
            markerfacecolor=SUT_GOLD,
            markeredgecolor=SUT_GOLD,
            markeredgewidth=0.0,
            alpha=0.28,
            zorder=5.1,
            label="_nolegend_",
        )
        ax.plot(
            [vgs_v],
            [id_ma],
            linestyle="None",
            marker="o",
            markersize=9.0,
            markerfacecolor=BEACON_CORE,
            markeredgecolor=SUT_ORANGE,
            markeredgewidth=1.8,
            zorder=6,
            label=(
                f"Single test point ({test_point.status}): "
                f"VGS = {vgs_v:.3f} V, ID = {id_ma:.3f} mA"
            ),
        )

        # Keep the callout inside the axes for points near the top-right corner.
        offset = (-125, -38) if vgs_v > -0.05 else (18, 26)
        ax.annotate(
            f"({vgs_v:.3f} V, {id_ma:.3f} mA)",
            xy=(vgs_v, id_ma),
            xytext=offset,
            textcoords="offset points",
            color=SUT_CREAM,
            fontsize=9.5,
            fontweight="bold",
            bbox={
                "boxstyle": "round,pad=0.55",
                "facecolor": CALLOUT_BACKGROUND,
                "edgecolor": SUT_GOLD,
                "linewidth": 1.6,
                "alpha": 0.96,
            },
            arrowprops={
                "arrowstyle": "-|>",
                "color": SUT_ORANGE,
                "linewidth": 1.6,
                "connectionstyle": "arc3,rad=0.25",
                "shrinkA": 6,
                "shrinkB": 12,
            },
            zorder=7,
        )

    ax.set_xlabel(
        "VGS (V)",
        color=SUT_CREAM,
        fontsize=12,
        fontweight="bold",
        labelpad=8,
    )
    ax.set_ylabel(
        "ID (mA)",
        color=SUT_CREAM,
        fontsize=12,
        fontweight="bold",
        labelpad=8,
    )
    title_artist = ax.set_title(
        title or "N-Channel JFET Transfer Characteristic (Shockley Model)",
        color=SUT_GOLD,
        fontsize=13.5,
        fontweight="bold",
        pad=14,
    )
    title_artist.set_path_effects(
        [
            path_effects.withStroke(
                linewidth=3.0,
                foreground=SUT_ORANGE,
                alpha=0.35,
            )
        ]
    )

    # Warm tick labels with gold tick marks.
    ax.tick_params(
        axis="both",
        which="major",
        color=SUT_GOLD_LIGHT,
        labelcolor=SUT_CREAM,
        labelsize=10,
        length=6,
        width=1.2,
        direction="out",
    )
    for label in ax.get_xticklabels() + ax.get_yticklabels():
        label.set_color(SUT_CREAM)

    # SUT Gold and SUT Orange frame accents.
    for side, spine in ax.spines.items():
        spine.set_linewidth(1.4)
        if side in ("left", "bottom"):
            spine.set_color(SUT_GOLD)
        else:
            spine.set_color(SUT_ORANGE)
            spine.set_alpha(0.78)

    # Subtle stardust-like dotted gridlines.
    ax.grid(
        True,
        which="major",
        color=SUT_GOLD,
        alpha=0.20,
        linestyle=(0, (1, 4)),
        linewidth=0.8,
    )
    ax.set_axisbelow(True)

    legend = ax.legend(
        loc="upper left",
        facecolor=CALLOUT_BACKGROUND,
        edgecolor=SUT_GOLD,
        framealpha=0.92,
        labelcolor=SUT_CREAM,
        fontsize=9,
        borderpad=0.7,
        handlelength=2.2,
    )
    legend.get_frame().set_linewidth(1.4)

    # Leave room for the title, callout box, and glowing curve without clipping.
    max_id = max(y_values) if y_values else 0.0
    ax.set_ylim(0.0, max_id * 1.14 if max_id > 0 else 1.0)
    ax.margins(x=0.05)
    fig.tight_layout(pad=1.4)
    return fig, ax


def save_transfer_figure(
    fig,
    output_path: str | Path = DEFAULT_TRANSFER_PLOT_PATH,
) -> Path:
    """Save the high-DPI plot to PNG with a tight bounding box."""

    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(
        target,
        dpi=PLOT_DPI,
        bbox_inches="tight",
        pad_inches=0.25,
    )
    return target


def show_transfer_figure(fig) -> None:
    """Open the separate matplotlib window and block until it is closed."""

    plt.show()


def close_transfer_figure(fig) -> None:
    """Release the matplotlib figure after saving/showing."""

    plt.close(fig)


def plot_transfer_curve(
    points: list[TransferPoint],
    output_path: str | Path = DEFAULT_TRANSFER_PLOT_PATH,
    test_point: TransferPoint | None = None,
    title: str | None = None,
    show: bool = True,
    self_bias_result: SelfBiasResult | None = None,
) -> Path:
    """Build, save, and (by default) show the transfer-characteristic plot."""

    fig, _ = build_transfer_figure(
        points,
        test_point=test_point,
        title=title,
        self_bias_result=self_bias_result,
    )
    try:
        target = save_transfer_figure(fig, output_path)
        if show:
            show_transfer_figure(fig)
    finally:
        close_transfer_figure(fig)
    return target
