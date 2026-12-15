import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import matplotlib

matplotlib.use("Agg", force=True)
import matplotlib.figure
import matplotlib.pyplot as plt
from matplotlib.colors import to_hex

from jfet_analyzer.plot import (
    AXES_BACKGROUND,
    BEACON_CORE,
    CALLOUT_BACKGROUND,
    DEFAULT_TRANSFER_PLOT_PATH,
    FIGURE_BACKGROUND,
    MARKER_GOLD,
    PLOT_DPI,
    SUT_CREAM,
    SUT_GOLD,
    SUT_GOLD_LIGHT,
    SUT_ORANGE,
    build_transfer_figure,
    plot_transfer_curve,
    save_transfer_figure,
)
from jfet_analyzer.transfer import CUTOFF, SHOCKLEY, TransferPoint, calculate_transfer_curve
from src.self_bias import SATURATION_WARNING, SATURATED, solve_self_bias


def sample_points():
    return calculate_transfer_curve(8.0, -4.0)


def color_hex(color):
    return to_hex(color).upper()


def find_line(ax, label_prefix):
    for line in ax.lines:
        if line.get_label().startswith(label_prefix):
            return line
    raise AssertionError(f"Line starting with {label_prefix!r} not found")


class MatplotlibPlotTests(unittest.TestCase):
    def test_default_output_path_is_outputs_transfer_curve_png(self):
        self.assertEqual(DEFAULT_TRANSFER_PLOT_PATH, Path("outputs") / "transfer_curve.png")

    def test_figure_uses_midnight_arcane_background_and_sut_axis_theme(self):
        title = "N-Channel JFET Transfer Characteristic (IDSS = 8.000 mA, VP = -4.000 V)"
        fig, ax = build_transfer_figure(sample_points(), title=title)
        try:
            self.assertEqual(color_hex(fig.get_facecolor()), FIGURE_BACKGROUND.upper())
            self.assertEqual(color_hex(ax.get_facecolor()), AXES_BACKGROUND.upper())
            self.assertEqual(ax.get_xlabel(), "VGS (V)")
            self.assertEqual(ax.get_ylabel(), "ID (mA)")
            self.assertEqual(ax.get_title(), title)
            self.assertIn(
                color_hex(ax.title.get_color()),
                {SUT_GOLD.upper(), SUT_GOLD_LIGHT.upper(), SUT_CREAM.upper()},
            )
            self.assertEqual(color_hex(ax.xaxis.label.get_color()), SUT_CREAM.upper())
            self.assertEqual(color_hex(ax.yaxis.label.get_color()), SUT_CREAM.upper())
            self.assertTrue(
                all(
                    color_hex(label.get_color()) == SUT_CREAM.upper()
                    for label in ax.get_xticklabels() + ax.get_yticklabels()
                )
            )

            spine_colors = {color_hex(spine.get_edgecolor()) for spine in ax.spines.values()}
            self.assertIn(SUT_GOLD.upper(), spine_colors)
            self.assertIn(SUT_ORANGE.upper(), spine_colors)

            legend = ax.get_legend()
            self.assertIsNotNone(legend)
            legend_frame = legend.get_frame()
            self.assertEqual(color_hex(legend_frame.get_edgecolor()), SUT_GOLD.upper())
            self.assertEqual(color_hex(legend_frame.get_facecolor()), CALLOUT_BACKGROUND.upper())

            gridline = ax.xaxis.get_gridlines()[0]
            self.assertEqual(color_hex(gridline.get_color()), SUT_GOLD.upper())
            self.assertLess(gridline.get_alpha(), 0.5)
            self.assertNotEqual(gridline.get_linestyle(), "-")
        finally:
            plt.close(fig)

    def test_curve_has_glow_layers_gold_markers_and_gold_fill(self):
        fig, ax = build_transfer_figure(sample_points())
        try:
            curve = find_line(ax, "Shockley transfer curve")
            self.assertEqual(color_hex(curve.get_color()), SUT_ORANGE.upper())
            self.assertEqual(color_hex(curve.get_markerfacecolor()), MARKER_GOLD.upper())
            self.assertEqual(color_hex(curve.get_markeredgecolor()), SUT_ORANGE.upper())
            self.assertAlmostEqual(float(curve.get_xdata()[0]), -4.0, places=9)
            self.assertAlmostEqual(float(curve.get_xdata()[-1]), 0.0, places=9)
            self.assertAlmostEqual(float(curve.get_ydata()[0]), 0.0, places=9)
            self.assertAlmostEqual(float(curve.get_ydata()[-1]), 8.0, places=9)

            glow_lines = [
                line
                for line in ax.lines
                if line.get_label() == "_nolegend_"
                and line.get_marker() in ("", "None", None)
            ]
            self.assertGreaterEqual(len(glow_lines), 2)
            glow_colors = {color_hex(line.get_color()) for line in glow_lines}
            self.assertIn(SUT_ORANGE.upper(), glow_colors)
            self.assertIn(SUT_GOLD.upper(), glow_colors)
            for line in glow_lines:
                self.assertGreater(line.get_linewidth(), curve.get_linewidth())
                self.assertGreater(line.get_alpha(), 0.0)
                self.assertLess(line.get_alpha(), 1.0)

            fills = list(ax.collections)
            self.assertGreaterEqual(len(fills), 1)
            fill_colors = {
                color_hex(rgba)
                for collection in fills
                for rgba in collection.get_facecolor()
            }
            self.assertIn(SUT_GOLD.upper(), fill_colors)
            self.assertIn(SUT_GOLD_LIGHT.upper(), fill_colors)
            for collection in fills:
                for rgba in collection.get_facecolor():
                    self.assertLess(rgba[3], 1.0)
        finally:
            plt.close(fig)

    def test_optional_test_point_uses_arcane_beacon_and_styled_callout(self):
        test_point = TransferPoint(vgs_v=-2.0, id_ma=2.0, status=SHOCKLEY)
        fig, ax = build_transfer_figure(
            sample_points(),
            test_point=test_point,
            title="N-Channel JFET Transfer Characteristic",
        )
        try:
            core = find_line(ax, "Single test point")
            self.assertEqual(list(core.get_xdata()), [-2.0])
            self.assertEqual(list(core.get_ydata()), [2.0])
            self.assertEqual(core.get_marker(), "o")
            self.assertEqual(color_hex(core.get_markerfacecolor()), BEACON_CORE.upper())
            self.assertEqual(color_hex(core.get_markeredgecolor()), SUT_ORANGE.upper())
            self.assertIn("-2.000 V", core.get_label())
            self.assertIn("2.000 mA", core.get_label())

            halos = [
                line
                for line in ax.lines
                if line.get_label() == "_nolegend_"
                and line.get_marker() == "o"
                and line.get_linestyle() == "None"
            ]
            self.assertGreaterEqual(len(halos), 2)
            halo_colors = {
                color_hex(line.get_markerfacecolor()) for line in halos
            }
            self.assertIn(SUT_ORANGE.upper(), halo_colors)
            self.assertIn(SUT_GOLD.upper(), halo_colors)
            self.assertTrue(all(line.get_markersize() > core.get_markersize() for line in halos))
            self.assertTrue(all(0.0 < line.get_alpha() < 1.0 for line in halos))

            self.assertEqual(len(ax.texts), 1)
            annotation = ax.texts[0]
            self.assertIn("-2.000 V", annotation.get_text())
            self.assertIn("2.000 mA", annotation.get_text())
            bbox = annotation.get_bbox_patch()
            self.assertIsNotNone(bbox)
            self.assertEqual(color_hex(bbox.get_edgecolor()), SUT_GOLD.upper())
            self.assertEqual(color_hex(bbox.get_facecolor()), CALLOUT_BACKGROUND.upper())
            self.assertIsNotNone(annotation.arrow_patch)
            self.assertEqual(color_hex(annotation.arrow_patch.get_edgecolor()), SUT_ORANGE.upper())
        finally:
            plt.close(fig)

    def test_cutoff_test_point_is_highlighted_at_zero_current(self):
        test_point = TransferPoint(vgs_v=-5.0, id_ma=0.0, status=CUTOFF)
        fig, ax = build_transfer_figure(sample_points(), test_point=test_point)
        try:
            core = find_line(ax, "Single test point")
            self.assertEqual(list(core.get_xdata()), [-5.0])
            self.assertEqual(list(core.get_ydata()), [0.0])
            self.assertIn("CUTOFF", core.get_label())
        finally:
            plt.close(fig)

    def test_self_bias_overlay_adds_themed_load_line_and_q_point_beacon(self):
        result = solve_self_bias(8.0, -4.0, 15.0, 2.0, 1.0)
        fig, ax = build_transfer_figure(
            sample_points(),
            self_bias_result=result,
            title="N-Channel JFET Transfer Characteristic (IDSS = 8.000 mA, VP = -4.000 V)",
        )
        try:
            load_line = find_line(ax, "Self-bias line")
            self.assertEqual(color_hex(load_line.get_color()), SUT_GOLD_LIGHT.upper())
            self.assertNotEqual(load_line.get_linestyle(), "-")
            self.assertAlmostEqual(float(load_line.get_xdata()[0]), -4.0, places=9)
            self.assertAlmostEqual(float(load_line.get_xdata()[-1]), 0.0, places=9)
            self.assertAlmostEqual(float(load_line.get_ydata()[0]), 4.0, places=9)
            self.assertAlmostEqual(float(load_line.get_ydata()[-1]), 0.0, places=9)
            self.assertIn("RS = 1.000 kOhm", load_line.get_label())

            q_point = find_line(ax, "Q-point")
            self.assertEqual(q_point.get_marker(), "D")
            self.assertEqual(color_hex(q_point.get_markerfacecolor()), MARKER_GOLD.upper())
            self.assertEqual(color_hex(q_point.get_markeredgecolor()), SUT_ORANGE.upper())
            self.assertEqual(list(q_point.get_xdata()), [-2.0])
            self.assertEqual(list(q_point.get_ydata()), [2.0])
            self.assertIn(SATURATED, q_point.get_label())
            self.assertIn("VGSQ = -2.000 V", q_point.get_label())
            self.assertIn("IDQ = 2.000 mA", q_point.get_label())
            self.assertIn("VDSQ = 9.000 V", q_point.get_label())

            q_annotations = [text for text in ax.texts if "Q-point" in text.get_text()]
            self.assertEqual(len(q_annotations), 1)
            annotation = q_annotations[0]
            self.assertIn("VGSQ = -2.000 V", annotation.get_text())
            self.assertIn("IDQ = 2.000 mA", annotation.get_text())
            self.assertIn("VDSQ = 9.000 V", annotation.get_text())
            self.assertEqual(color_hex(annotation.get_bbox_patch().get_edgecolor()), SUT_GOLD.upper())

            self.assertEqual(ax.get_xlabel(), "VGS (V)")
            self.assertEqual(ax.get_ylabel(), "ID (mA)")
            self.assertEqual(color_hex(ax.get_facecolor()), AXES_BACKGROUND.upper())
            self.assertEqual(color_hex(fig.get_facecolor()), FIGURE_BACKGROUND.upper())
        finally:
            plt.close(fig)

    def test_saturation_warning_q_point_is_clearly_labeled_on_themed_plot(self):
        result = solve_self_bias(8.0, -4.0, 6.0, 2.0, 1.0)
        fig, ax = build_transfer_figure(sample_points(), self_bias_result=result)
        try:
            q_point = find_line(ax, "Q-point")
            self.assertIn(SATURATION_WARNING, q_point.get_label())
            self.assertIn("VDSQ = 0.000 V", q_point.get_label())
            q_annotations = [text for text in ax.texts if "Q-point" in text.get_text()]
            self.assertEqual(len(q_annotations), 1)
            annotation = q_annotations[0]
            self.assertIn(SATURATION_WARNING, annotation.get_text())
            self.assertIn("VDSQ = 0.000 V", annotation.get_text())
            self.assertEqual(color_hex(annotation.get_bbox_patch().get_edgecolor()), SUT_ORANGE.upper())
            self.assertEqual(color_hex(ax.get_facecolor()), AXES_BACKGROUND.upper())
        finally:
            plt.close(fig)

    def test_figure_requires_at_least_two_plottable_points(self):
        points = [
            TransferPoint(vgs_v=-4.0, id_ma=None, status=CUTOFF),
            TransferPoint(vgs_v=0.0, id_ma=8.0, status=SHOCKLEY),
        ]
        with self.assertRaisesRegex(ValueError, "At least two transfer points"):
            build_transfer_figure(points)

    def test_save_transfer_figure_requests_high_dpi_and_tight_bbox(self):
        fig, _ = build_transfer_figure(sample_points())
        try:
            with tempfile.TemporaryDirectory() as temp_dir:
                target = Path(temp_dir) / "outputs" / "transfer_curve.png"
                with patch.object(
                    matplotlib.figure.Figure, "savefig", autospec=True
                ) as save_mock:
                    result = save_transfer_figure(fig, target)

                self.assertEqual(result, target)
                save_mock.assert_called_once()
                kwargs = save_mock.call_args.kwargs
                self.assertEqual(kwargs["bbox_inches"], "tight")
                self.assertEqual(kwargs["dpi"], PLOT_DPI)
                self.assertGreaterEqual(PLOT_DPI, 150)
        finally:
            plt.close(fig)

    def test_plot_saves_png_and_calls_plt_show_once(self):
        test_point = TransferPoint(vgs_v=-2.0, id_ma=2.0, status=SHOCKLEY)
        with tempfile.TemporaryDirectory() as temp_dir:
            target = Path(temp_dir) / "outputs" / "transfer_curve.png"
            with patch("jfet_analyzer.plot.plt.show") as show_mock:
                result = plot_transfer_curve(
                    sample_points(),
                    output_path=target,
                    test_point=test_point,
                )

            self.assertEqual(result, target)
            show_mock.assert_called_once_with()
            self.assertTrue(target.is_file())
            data = target.read_bytes()
            self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
            self.assertGreater(len(data), 1000)

    def test_plot_with_show_false_saves_without_calling_show(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            target = Path(temp_dir) / "transfer_curve.png"
            with patch("jfet_analyzer.plot.plt.show") as show_mock:
                plot_transfer_curve(sample_points(), output_path=target, show=False)

            show_mock.assert_not_called()
            self.assertTrue(target.is_file())


if __name__ == "__main__":
    unittest.main()
