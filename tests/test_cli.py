import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import matplotlib

matplotlib.use("Agg", force=True)

from jfet_analyzer.cli import DEFAULT_TRANSFER_PLOT_PATH, run_transfer_cli


class TtyStringIO(io.StringIO):
    def isatty(self):
        return True


def run_cli(input_text: str, plot_path: Path):
    stdin = io.StringIO(input_text)
    stdout = io.StringIO()
    stderr = io.StringIO()
    with patch("jfet_analyzer.plot.plt.show") as show_mock:
        exit_code = run_transfer_cli(stdin, stdout, stderr, plot_path=plot_path)
    return exit_code, stdout.getvalue(), stderr.getvalue(), show_mock


class Lab05CliTests(unittest.TestCase):
    def test_default_output_path_is_outputs_transfer_curve_png(self):
        self.assertEqual(
            DEFAULT_TRANSFER_PLOT_PATH,
            Path("outputs") / "transfer_curve.png",
        )

    def test_valid_run_prints_transfer_saturated_q_point_saves_png_and_shows_window(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            plot_path = Path(temp_dir) / "outputs" / "transfer_curve.png"

            code, out, err, show_mock = run_cli("8\n-4\n\n15\n2\n1\n", plot_path)

            self.assertEqual(code, 0)
            self.assertEqual(err, "")
            self.assertNotIn("\x1b[", out)
            show_mock.assert_called_once_with()
            self.assertIn("IDSS = 8.000 mA", out)
            self.assertIn("VP = -4.000 V", out)
            self.assertIn("VGS sweep: -4.000 V to 0.000 V", out)
            self.assertIn("step = 0.100 V", out)
            self.assertIn("41 points", out)
            self.assertIn("Single VGS test point: skipped", out)
            self.assertIn("VDD = 15.000 V", out)
            self.assertIn("RD = 2.000 kOhm", out)
            self.assertIn("RS = 1.000 kOhm", out)
            self.assertNotIn("VGS_start", out)
            self.assertNotIn("VGS_stop", out)
            self.assertNotIn("VGS_step", out)
            self.assertRegex(out, r"-4\.000\s+0\.000\s+CUTOFF")
            self.assertRegex(out, r"-2\.000\s+2\.000\s+SHOCKLEY")
            self.assertRegex(out, r"0\.000\s+8\.000\s+SHOCKLEY")
            self.assertIn("IDQ = 2.000 mA", out)
            self.assertIn("VGSQ = -2.000 V", out)
            self.assertIn("VDSQ = 9.000 V", out)
            self.assertIn("Saturation limit VGSQ - VP = 2.000 V", out)
            self.assertIn("Status: SATURATED", out)
            self.assertNotIn("WARNING:", out)
            self.assertIn(f"Plot saved to: {plot_path}", out)
            self.assertIn("Opening matplotlib plot window", out)
            self.assertTrue(plot_path.is_file())
            self.assertTrue(plot_path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))

    def test_low_vdd_triggers_saturation_warning_and_model_not_verified_notice(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            plot_path = Path(temp_dir) / "outputs" / "transfer_curve.png"

            code, out, err, show_mock = run_cli("8\n-4\n\n6\n2\n1\n", plot_path)

            self.assertEqual(code, 0)
            self.assertEqual(err, "")
            show_mock.assert_called_once_with()
            self.assertIn("IDQ = 2.000 mA", out)
            self.assertIn("VGSQ = -2.000 V", out)
            self.assertIn("VDSQ = 0.000 V", out)
            self.assertIn("Saturation limit VGSQ - VP = 2.000 V", out)
            self.assertIn("Status: SATURATION_WARNING", out)
            self.assertNotIn("Status: SATURATED", out)
            self.assertIn(
                "WARNING: Saturation condition not met: VDSQ = 0.000 V "
                "< VGSQ - VP = 2.000 V",
                out,
            )
            self.assertIn("not verified", out)
            self.assertIn("not a valid saturated Q-point", out)
            self.assertTrue(plot_path.is_file())
            self.assertTrue(plot_path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))

    def test_optional_vgs_entered_prints_result_and_highlights_plot(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            plot_path = Path(temp_dir) / "outputs" / "transfer_curve.png"

            code, out, err, show_mock = run_cli("8\n-4\n-2\n15\n2\n1\n", plot_path)

            self.assertEqual(code, 0)
            self.assertEqual(err, "")
            show_mock.assert_called_once_with()
            self.assertIn("Single VGS test point:", out)
            self.assertIn("VGS = -2.000 V", out)
            self.assertIn("ID = 2.000 mA", out)
            self.assertIn("SHOCKLEY", out)
            self.assertIn("Highlighted on the transfer curve.", out)
            self.assertIn("Status: SATURATED", out)
            self.assertTrue(plot_path.is_file())

    def test_optional_vgs_cutoff_is_allowed(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            plot_path = Path(temp_dir) / "transfer_curve.png"

            code, out, err, show_mock = run_cli("8\n-4\n-5\n15\n2\n1\n", plot_path)

            self.assertEqual(code, 0)
            self.assertEqual(err, "")
            show_mock.assert_called_once_with()
            self.assertIn("VGS = -5.000 V", out)
            self.assertIn("ID = 0.000 mA", out)
            self.assertIn("CUTOFF", out)
            self.assertTrue(plot_path.is_file())

    def test_invalid_model_scope_inputs_exit_2_without_results_or_plot(self):
        cases = [
            ("0\n-4\n\n15\n2\n1\n", r"IDSS \(mA\).*greater than 0.*outside the N-channel JFET Lab 05 model scope"),
            ("8\n4\n\n15\n2\n1\n", r"VP \(V\).*less than 0.*outside the N-channel JFET Lab 05 model scope"),
            ("8\n-4\n1\n15\n2\n1\n", r"VGS \(V\).*outside the N-channel JFET Lab 05 model scope"),
        ]
        for input_text, pattern in cases:
            with self.subTest(input_text=input_text):
                with tempfile.TemporaryDirectory() as temp_dir:
                    plot_path = Path(temp_dir) / "transfer_curve.png"

                    code, out, err, show_mock = run_cli(input_text, plot_path)

                    self.assertEqual(code, 2)
                    self.assertRegex(err, pattern)
                    show_mock.assert_not_called()
                    self.assertNotIn("CUTOFF", out)
                    self.assertNotIn("SHOCKLEY", out)
                    self.assertFalse(plot_path.exists())

    def test_invalid_self_bias_parameters_exit_2_without_plot(self):
        cases = [
            ("-0.1\n2\n1\n", r"VDD \(V\).*greater than or equal to 0"),
            ("15\n-0.1\n1\n", r"RD \(kOhm\).*greater than or equal to 0"),
            ("15\n2\n-0.1\n", r"RS \(kOhm\).*greater than or equal to 0"),
        ]
        for tail, pattern in cases:
            with self.subTest(tail=tail):
                with tempfile.TemporaryDirectory() as temp_dir:
                    plot_path = Path(temp_dir) / "transfer_curve.png"

                    code, out, err, show_mock = run_cli(
                        "8\n-4\n\n" + tail, plot_path
                    )

                    self.assertEqual(code, 2)
                    self.assertRegex(err, pattern)
                    show_mock.assert_not_called()
                    self.assertNotIn("CUTOFF", out)
                    self.assertNotIn("SHOCKLEY", out)
                    self.assertFalse(plot_path.exists())

    def test_invalid_non_numeric_and_non_finite_inputs_exit_2_without_plot(self):
        cases = [
            ("abc\n-4\n\n15\n2\n1\n", r"IDSS \(mA\).*number"),
            ("8\nabc\n\n15\n2\n1\n", r"VP \(V\).*number"),
            ("8\n-4\nabc\n15\n2\n1\n", r"VGS \(V\).*number"),
            ("8\n-4\n\nabc\n2\n1\n", r"VDD \(V\).*number"),
            ("nan\n-4\n\n15\n2\n1\n", r"IDSS \(mA\).*finite"),
        ]
        for input_text, pattern in cases:
            with self.subTest(input_text=input_text):
                with tempfile.TemporaryDirectory() as temp_dir:
                    plot_path = Path(temp_dir) / "transfer_curve.png"

                    code, out, err, show_mock = run_cli(input_text, plot_path)

                    self.assertEqual(code, 2)
                    self.assertRegex(err, pattern)
                    show_mock.assert_not_called()
                    self.assertFalse(plot_path.exists())

    def test_tty_output_uses_arcane_sut_ansi_theme_and_keeps_engineering_text(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            plot_path = Path(temp_dir) / "outputs" / "transfer_curve.png"
            stdin = io.StringIO("8\n-4\n-2\n15\n2\n1\n")
            stdout = TtyStringIO()
            stderr = TtyStringIO()
            with patch("jfet_analyzer.plot.plt.show") as show_mock:
                code = run_transfer_cli(stdin, stdout, stderr, plot_path=plot_path)

            out = stdout.getvalue()
            err = stderr.getvalue()
            self.assertEqual(code, 0)
            self.assertEqual(err, "")
            show_mock.assert_called_once_with()
            self.assertIn("\x1b[", out)
            self.assertIn("38;2;242;101;34", out)  # SUT Orange #F26522
            self.assertIn("38;2;253;185;19", out)  # SUT Gold #FDB913
            self.assertIn("SUT ARCANE", out)
            self.assertIn("IDSS = 8.000 mA", out)
            self.assertIn("VP = -4.000 V", out)
            self.assertIn("VGS = -2.000 V", out)
            self.assertIn("ID = 2.000 mA", out)
            self.assertIn("IDQ = 2.000 mA", out)
            self.assertIn("VGSQ = -2.000 V", out)
            self.assertIn("VDSQ = 9.000 V", out)
            self.assertIn("VGS (V)", out)
            self.assertIn("ID (mA)", out)
            self.assertIn("Plot saved to:", out)
            self.assertTrue(plot_path.is_file())

    def test_tty_error_output_is_themed_and_keeps_scope_message(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            plot_path = Path(temp_dir) / "transfer_curve.png"
            stdin = io.StringIO("0\n-4\n\n15\n2\n1\n")
            stdout = TtyStringIO()
            stderr = TtyStringIO()
            with patch("jfet_analyzer.plot.plt.show") as show_mock:
                code = run_transfer_cli(stdin, stdout, stderr, plot_path=plot_path)

            err = stderr.getvalue()
            self.assertEqual(code, 2)
            show_mock.assert_not_called()
            self.assertIn("\x1b[", err)
            self.assertIn("38;2;242;101;34", err)
            self.assertIn(
                "outside the N-channel JFET Lab 05 model scope",
                err,
            )
            self.assertNotIn("CUTOFF", stdout.getvalue())
            self.assertFalse(plot_path.exists())

    def test_sweep_too_large_exits_2_without_plot(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            plot_path = Path(temp_dir) / "transfer_curve.png"

            code, out, err, show_mock = run_cli("8\n-100\n\n15\n2\n1\n", plot_path)

            self.assertEqual(code, 2)
            self.assertIn("between 2 and 1000", err)
            show_mock.assert_not_called()
            self.assertFalse(plot_path.exists())


if __name__ == "__main__":
    unittest.main()
