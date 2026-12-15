import math
import unittest

from src.self_bias import (
    EPS,
    SATURATED,
    SATURATION_WARNING,
    shockley_id_ma,
    solve_self_bias,
    validate_self_bias_parameters,
)


class SelfBiasSolverTests(unittest.TestCase):
    def test_verified_case_vdd_15_gives_valid_saturated_q_point(self):
        result = solve_self_bias(
            idss_ma=8.0,
            vp_v=-4.0,
            vdd_v=15.0,
            rd_kohm=2.0,
            rs_kohm=1.0,
        )

        self.assertAlmostEqual(result.idq_ma, 2.0, places=9)
        self.assertAlmostEqual(result.vgsq_v, -2.0, places=9)
        self.assertAlmostEqual(result.vdsq_v, 9.0, places=9)
        self.assertAlmostEqual(result.saturation_limit_v, 2.0, places=9)
        self.assertAlmostEqual(result.saturation_margin_v, 7.0, places=9)
        self.assertTrue(result.saturated)
        self.assertEqual(result.status, SATURATED)
        self.assertIsNone(result.warning)
        self.assertGreaterEqual(result.vgsq_v, result.vp_v)
        self.assertLessEqual(result.vgsq_v, 0.0)
        self.assertGreater(result.idq_ma, 0.0)
        self.assertLessEqual(result.idq_ma, result.idss_ma)

    def test_vdd_6_triggers_saturation_warning_not_valid_q_point(self):
        result = solve_self_bias(
            idss_ma=8.0,
            vp_v=-4.0,
            vdd_v=6.0,
            rd_kohm=2.0,
            rs_kohm=1.0,
        )

        self.assertAlmostEqual(result.idq_ma, 2.0, places=9)
        self.assertAlmostEqual(result.vgsq_v, -2.0, places=9)
        self.assertAlmostEqual(result.vdsq_v, 0.0, places=9)
        self.assertAlmostEqual(result.saturation_limit_v, 2.0, places=9)
        self.assertAlmostEqual(result.saturation_margin_v, -2.0, places=9)
        self.assertFalse(result.saturated)
        self.assertEqual(result.status, SATURATION_WARNING)
        self.assertIsNotNone(result.warning)
        self.assertIn("Saturation condition not met", result.warning)
        self.assertIn("not a valid saturated Q-point", result.warning)

    def test_solver_selects_physical_root_not_larger_invalid_root(self):
        # The quadratic roots are ID = 2 mA and ID = 8 mA; ID = 8 mA gives VGS = -8 V < VP.
        result = solve_self_bias(8.0, -4.0, 15.0, 2.0, 1.0)

        self.assertAlmostEqual(result.idq_ma, 2.0, places=9)
        self.assertAlmostEqual(result.vgsq_v, -2.0, places=9)
        self.assertNotAlmostEqual(result.idq_ma, 8.0, places=3)
        self.assertGreater(result.vgsq_v, result.vp_v)

    def test_saturation_equality_and_tolerance_count_as_saturated(self):
        # VDD = 8 V gives VDSQ = 2 V = VGSQ - VP exactly.
        at_boundary = solve_self_bias(8.0, -4.0, 8.0, 2.0, 1.0)
        within_tolerance = solve_self_bias(8.0, -4.0, 8.0 - 5e-10, 2.0, 1.0)
        below_tolerance = solve_self_bias(8.0, -4.0, 8.0 - 1e-6, 2.0, 1.0)

        self.assertTrue(at_boundary.saturated)
        self.assertEqual(at_boundary.status, SATURATED)
        self.assertTrue(within_tolerance.saturated)
        self.assertFalse(below_tolerance.saturated)
        self.assertEqual(below_tolerance.status, SATURATION_WARNING)
        self.assertLessEqual(abs(at_boundary.saturation_margin_v), EPS)

    def test_zero_source_resistance_gives_idss_at_zero_vgs(self):
        result = solve_self_bias(10.0, -4.0, 30.0, 2.0, 0.0)

        self.assertAlmostEqual(result.idq_ma, 10.0, places=9)
        self.assertAlmostEqual(result.vgsq_v, 0.0, places=9)
        self.assertAlmostEqual(result.vdsq_v, 10.0, places=9)
        self.assertAlmostEqual(result.saturation_limit_v, 4.0, places=9)
        self.assertAlmostEqual(result.saturation_margin_v, 6.0, places=9)
        self.assertTrue(result.saturated)
        self.assertEqual(result.status, SATURATED)

    def test_large_source_resistance_still_gives_model_valid_root(self):
        result = solve_self_bias(10.0, -4.0, 30.0, 2.0, 10.0)

        self.assertGreaterEqual(result.vgsq_v, result.vp_v - EPS)
        self.assertLessEqual(result.vgsq_v, EPS)
        self.assertGreaterEqual(result.idq_ma, 0.0)
        self.assertLessEqual(result.idq_ma, result.idss_ma)
        self.assertAlmostEqual(
            result.idq_ma,
            10.0 * (1.0 - result.vgsq_v / -4.0) ** 2,
            places=9,
        )
        self.assertAlmostEqual(result.vgsq_v, -result.idq_ma * 10.0, places=9)
        self.assertAlmostEqual(
            result.vdsq_v,
            30.0 - result.idq_ma * (2.0 + 10.0),
            places=9,
        )

    def test_zero_vdd_is_allowed_parameter_but_fails_saturation_and_physical_bounds(self):
        result = solve_self_bias(8.0, -4.0, 0.0, 2.0, 1.0)

        self.assertAlmostEqual(result.idq_ma, 2.0, places=9)
        self.assertAlmostEqual(result.vdsq_v, -6.0, places=9)
        self.assertFalse(result.saturated)
        self.assertEqual(result.status, SATURATION_WARNING)
        self.assertIn("Saturation condition not met", result.warning)

    def test_invalid_parameters_raise_clear_validation_errors(self):
        cases = [
            ((0.0, -4.0, 15.0, 2.0, 1.0), r"IDSS \(mA\).*greater than 0"),
            ((-1.0, -4.0, 15.0, 2.0, 1.0), r"IDSS \(mA\).*greater than 0"),
            ((8.0, 0.0, 15.0, 2.0, 1.0), r"VP \(V\).*less than 0"),
            ((8.0, 4.0, 15.0, 2.0, 1.0), r"VP \(V\).*less than 0"),
            ((8.0, -4.0, -0.1, 2.0, 1.0), r"VDD \(V\).*greater than or equal to 0"),
            ((8.0, -4.0, 15.0, -0.1, 1.0), r"RD \(kOhm\).*greater than or equal to 0"),
            ((8.0, -4.0, 15.0, 2.0, -0.1), r"RS \(kOhm\).*greater than or equal to 0"),
            ((math.nan, -4.0, 15.0, 2.0, 1.0), r"IDSS \(mA\).*finite"),
            ((8.0, -4.0, math.inf, 2.0, 1.0), r"VDD \(V\).*finite"),
        ]
        for args, pattern in cases:
            with self.subTest(args=args):
                with self.assertRaisesRegex(ValueError, pattern):
                    solve_self_bias(*args)
                with self.assertRaisesRegex(ValueError, pattern):
                    validate_self_bias_parameters(*args)


class ShockleyHelperTests(unittest.TestCase):
    def test_cutoff_and_shockley_regions(self):
        self.assertEqual(shockley_id_ma(-4.0, 8.0, -4.0), 0.0)
        self.assertEqual(shockley_id_ma(-5.0, 8.0, -4.0), 0.0)
        self.assertAlmostEqual(shockley_id_ma(-2.0, 8.0, -4.0), 2.0, places=9)
        self.assertAlmostEqual(shockley_id_ma(0.0, 8.0, -4.0), 8.0, places=9)

    def test_forward_bias_is_rejected(self):
        with self.assertRaisesRegex(
            ValueError,
            r"VGS \(V\).*outside the N-channel JFET Lab 05 model scope",
        ):
            shockley_id_ma(0.5, 8.0, -4.0)


if __name__ == "__main__":
    unittest.main()
