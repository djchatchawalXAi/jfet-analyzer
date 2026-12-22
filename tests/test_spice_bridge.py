import os
import unittest
from unittest.mock import patch

from jfet_analyzer.lab06_solver import CASE_ORDER, get_preset, solve_lab06
from jfet_analyzer.spice_bridge import (
    ERROR,
    MATCH,
    MISMATCH,
    SKIPPED,
    UNAVAILABLE,
    build_dc_netlist,
    compare_operating_points,
    compare_with_ngspice,
    find_ngspice,
    ngspice_status,
    parse_ngspice_output,
    run_ngspice,
)


def make_result(case_id):
    return solve_lab06(case_id, get_preset(case_id)).to_dict()


class SpiceNetlistTests(unittest.TestCase):
    def test_netlists_cover_all_cases_and_bias_topologies(self):
        for case_id in CASE_ORDER:
            with self.subTest(case_id=case_id):
                result = make_result(case_id)
                netlist = build_dc_netlist(result)
                self.assertIn(f"Lab 06 {case_id}", netlist)
                self.assertIn("Vsup vdd 0 DC", netlist)
                self.assertIn("Vsense vdd dsense DC 0", netlist)
                self.assertIn("RD dsense d", netlist)
                self.assertIn(".op", netlist)
                self.assertIn(".control", netlist)
                self.assertIn("print v(d) v(g) v(s) v(dsense) i(vsense)", netlist)
                self.assertTrue(netlist.rstrip().endswith(".end"))
                if result["device_type"] == "JFET":
                    self.assertIn("J1 d g s JFETMOD", netlist)
                    self.assertIn(".model JFETMOD NJF", netlist)
                    self.assertIn("BETA=", netlist)
                else:
                    self.assertIn("M1 d g s s MOSMOD W=100u L=100u", netlist)
                    self.assertIn(".model MOSMOD NMOS (LEVEL=1", netlist)
                    self.assertIn("KP=", netlist)

    def test_netlist_model_parameters_match_solver_equations(self):
        jfet = build_dc_netlist(make_result("EE02"))
        # BETA = 8 mA / (-4 V)^2 = 0.008 / 16 = 0.0005 A/V^2.
        self.assertIn("VTO=-4", jfet)
        self.assertIn("BETA=0.0005", jfet)

        dmos = build_dc_netlist(make_result("EE06"))
        # KP = 2 * IDSS / VP^2 = 2 * 8e-3 / 16 = 0.001.
        self.assertIn("VTO=-4", dmos)
        self.assertIn("KP=0.001", dmos)

        emos = build_dc_netlist(make_result("EE07"))
        # KP = 2 * K = 2 * 1 mA/V^2 = 0.002 A/V^2.
        self.assertIn("VTO=2", emos)
        self.assertIn("KP=0.002", emos)

        feedback = build_dc_netlist(make_result("EE09"))
        self.assertIn("RG d g 1000000", feedback)
        self.assertIn("Vgate", build_dc_netlist(make_result("EE01")))
        divider = build_dc_netlist(make_result("EE08"))
        self.assertIn("R1 vdd g 200000", divider)
        self.assertIn("R2 g 0 100000", divider)
        self.assertIn("RS s 0 500", divider)

    def test_unsupported_netlist_bias_raises(self):
        result = make_result("EE02")
        result["bias_type"] = "Unknown Bias"
        with self.assertRaisesRegex(ValueError, "Unsupported bias"):
            build_dc_netlist(result)


class SpiceParsingTests(unittest.TestCase):
    def test_parse_print_output(self):
        output = """
v(d) = 1.100000e+01
v(g) = 0.000000e+00
v(s) = 2.000000e+00
v(dsense) = 1.500000e+01
i(vsense) = -2.000000e-03
"""
        nodes = parse_ngspice_output(output)
        self.assertAlmostEqual(nodes["d"], 11.0)
        self.assertAlmostEqual(nodes["g"], 0.0)
        self.assertAlmostEqual(nodes["s"], 2.0)
        self.assertAlmostEqual(nodes["dsense"], 15.0)
        self.assertAlmostEqual(nodes["i_vsense"], -0.002)

    def test_parse_handles_colon_style_and_missing_parens(self):
        output = "v(d): 7.5\n(v(g)): 4.0\njunk\nv(x) = bad\n"
        nodes = parse_ngspice_output(output)
        self.assertEqual(nodes["d"], 7.5)
        self.assertEqual(nodes["g"], 4.0)
        self.assertNotIn("x", nodes)

    def test_compare_operating_points_match_and_mismatch(self):
        analytical = {"idq_ma": 2.0, "vgsq_v": -2.0, "vdsq_v": 9.0}
        matched = compare_operating_points(
            analytical,
            {"idq_ma": 2.01, "vgsq_v": -1.99, "vdsq_v": 8.99},
        )
        self.assertEqual(matched["status"], MATCH)
        self.assertTrue(matched["passed"])
        self.assertAlmostEqual(matched["differences"]["idq_ma"], 0.01)

        mismatched = compare_operating_points(
            analytical,
            {"idq_ma": 2.5, "vgsq_v": -2.0, "vdsq_v": 9.0},
        )
        self.assertEqual(mismatched["status"], MISMATCH)
        self.assertFalse(mismatched["passed"])
        self.assertAlmostEqual(mismatched["differences"]["idq_ma"], 0.5)


class SpiceAvailabilityTests(unittest.TestCase):
    def test_override_path_can_point_to_existing_file(self):
        with patch.dict(os.environ, {"NGSPICE_PATH": __file__}):
            self.assertEqual(find_ngspice(), __file__)

    def test_no_ngspice_falls_back_without_raising(self):
        with patch.dict(os.environ, {"NGSPICE_PATH": ""}, clear=False), patch(
            "jfet_analyzer.spice_bridge.shutil.which", return_value=None
        ):
            self.assertIsNone(find_ngspice())
            status = ngspice_status()
            self.assertFalse(status["available"])
            self.assertIn("fallback", status["message"])
            result = make_result("EE02")
            comparison = compare_with_ngspice(result)
            self.assertFalse(comparison["available"])
            self.assertEqual(comparison["backend"], "analytical_fallback")
            self.assertEqual(comparison["status"], UNAVAILABLE)
            self.assertEqual(comparison["analytical"]["idq_ma"], 2.0)
            self.assertIsNone(comparison["spice"])
            self.assertIn(".op", comparison["netlist"])

    def test_starting_broken_executable_reports_unavailable(self):
        with patch(
            "jfet_analyzer.spice_bridge.find_ngspice",
            return_value=r"C:\definitely\missing\ngspice.exe",
        ):
            status = ngspice_status()
            self.assertFalse(status["available"])
            self.assertIn("could not be started", status["message"])

    def test_run_ngspice_missing_executable(self):
        with patch(
            "jfet_analyzer.spice_bridge.find_ngspice", return_value=None
        ):
            result = run_ngspice("netlist")
        self.assertFalse(result["ok"])
        self.assertIn("not found", result["error"])

    def test_run_ngspice_success_and_error_paths_with_mocked_subprocess(self):
        completed = type(
            "Completed",
            (),
            {
                "returncode": 0,
                "stdout": "v(d) = 1.1e+01\nv(g) = 0\nv(s) = 2\nv(dsense) = 15\n",
                "stderr": "",
            },
        )()
        with patch(
            "jfet_analyzer.spice_bridge.subprocess.run", return_value=completed
        ) as mocked:
            result = run_ngspice("dummy netlist", executable="fake-ngspice")
        self.assertTrue(result["ok"])
        self.assertAlmostEqual(result["nodes"]["d"], 11.0)
        mocked.assert_called_once()
        self.assertEqual(mocked.call_args.args[0][0], "fake-ngspice")

        failed = type(
            "Completed",
            (),
            {"returncode": 1, "stdout": "fatal\nbad model", "stderr": "err"},
        )()
        with patch(
            "jfet_analyzer.spice_bridge.subprocess.run", return_value=failed
        ):
            result = run_ngspice("dummy netlist", executable="fake-ngspice")
        self.assertFalse(result["ok"])
        self.assertIn("exited with code 1", result["error"])

        no_drain = type(
            "Completed", (), {"returncode": 0, "stdout": "v(g) = 0", "stderr": ""}
        )()
        with patch(
            "jfet_analyzer.spice_bridge.subprocess.run", return_value=no_drain
        ):
            result = run_ngspice("dummy netlist", executable="fake-ngspice")
        self.assertFalse(result["ok"])
        self.assertIn("v(d)", result["error"])

        with patch(
            "jfet_analyzer.spice_bridge.subprocess.run",
            side_effect=OSError("cannot start"),
        ):
            result = run_ngspice("dummy netlist", executable="fake-ngspice")
        self.assertFalse(result["ok"])
        self.assertIn("run failed", result["error"])


class SpiceComparisonTests(unittest.TestCase):
    def test_compare_with_fake_successful_ngspice_match(self):
        result = make_result("EE02")
        fake_status = {
            "available": True,
            "executable": "ngspice",
            "version": "ngspice-99",
            "message": "ok",
        }
        fake_run = {
            "ok": True,
            "returncode": 0,
            "output": "",
            "nodes": {
                "d": 11.0,
                "g": 0.0,
                "s": 2.0,
                "dsense": 15.0,
                "i_vsense": -0.002,
            },
            "error": None,
        }
        with patch(
            "jfet_analyzer.spice_bridge.ngspice_status", return_value=fake_status
        ), patch(
            "jfet_analyzer.spice_bridge.run_ngspice", return_value=fake_run
        ) as mocked_run:
            comparison = compare_with_ngspice(result, timeout=1.5)
        self.assertEqual(comparison["status"], MATCH)
        self.assertEqual(comparison["backend"], "ngspice")
        self.assertTrue(comparison["available"])
        self.assertAlmostEqual(comparison["spice"]["idq_ma"], 2.0)
        self.assertAlmostEqual(comparison["spice"]["vgsq_v"], -2.0)
        self.assertAlmostEqual(comparison["spice"]["vdsq_v"], 9.0)
        self.assertAlmostEqual(comparison["differences"]["idq_ma"], 0.0)
        mocked_run.assert_called_once()
        self.assertEqual(mocked_run.call_args.kwargs["timeout"], 1.5)

    def test_compare_with_fake_mismatch(self):
        result = make_result("EE02")
        fake_status = {"available": True, "executable": "ngspice", "version": "x"}
        fake_run = {
            "ok": True,
            "returncode": 0,
            "output": "",
            "nodes": {"d": 10.0, "g": 0.0, "s": 2.0, "dsense": 15.0},
            "error": None,
        }
        with patch(
            "jfet_analyzer.spice_bridge.ngspice_status", return_value=fake_status
        ), patch(
            "jfet_analyzer.spice_bridge.run_ngspice", return_value=fake_run
        ):
            comparison = compare_with_ngspice(result)
        self.assertEqual(comparison["status"], MISMATCH)
        self.assertEqual(comparison["backend"], "ngspice")
        self.assertFalse(comparison["passed"] if "passed" in comparison else False)
        self.assertNotAlmostEqual(
            comparison["spice"]["vdsq_v"], comparison["analytical"]["vdsq_v"]
        )

    def test_compare_with_failed_run_falls_back(self):
        result = make_result("EE02")
        fake_status = {"available": True, "executable": "ngspice", "version": "x"}
        fake_run = {
            "ok": False,
            "returncode": 1,
            "output": "fatal error",
            "nodes": {},
            "error": "ngspice exited with code 1",
        }
        with patch(
            "jfet_analyzer.spice_bridge.ngspice_status", return_value=fake_status
        ), patch(
            "jfet_analyzer.spice_bridge.run_ngspice", return_value=fake_run
        ):
            comparison = compare_with_ngspice(result)
        self.assertEqual(comparison["status"], ERROR)
        self.assertEqual(comparison["backend"], "analytical_fallback")
        self.assertIn("fallback", comparison["message"])
        self.assertEqual(comparison["analytical"]["idq_ma"], 2.0)
        self.assertIsNone(comparison["spice"])

    def test_compare_with_unparseable_output_falls_back(self):
        result = make_result("EE02")
        fake_status = {"available": True, "executable": "ngspice", "version": "x"}
        fake_run = {
            "ok": True,
            "returncode": 0,
            "output": "v(d) = ???",
            "nodes": {},
            "error": None,
        }
        with patch(
            "jfet_analyzer.spice_bridge.ngspice_status", return_value=fake_status
        ), patch(
            "jfet_analyzer.spice_bridge.run_ngspice", return_value=fake_run
        ):
            comparison = compare_with_ngspice(result)
        self.assertEqual(comparison["status"], ERROR)
        self.assertIn("could not be interpreted", comparison["message"])

    def test_no_root_result_skips_comparison(self):
        result = solve_lab06(
            "EE03", get_preset("EE03"), vdd_v=15.0, r1_kohm=100.0, r2_kohm=400.0
        ).to_dict()
        comparison = compare_with_ngspice(result)
        self.assertEqual(comparison["status"], SKIPPED)
        self.assertEqual(comparison["backend"], "analytical_fallback")
        self.assertIn("No analytical Q-point", comparison["message"])


if __name__ == "__main__":
    unittest.main()
