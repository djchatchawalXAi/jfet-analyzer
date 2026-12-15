import math
import unittest

from jfet_analyzer.transfer import (
    CUTOFF,
    DEFAULT_VGS_STEP,
    SHOCKLEY,
    build_auto_vgs_sweep,
    build_vgs_sweep,
    calculate_transfer_characteristic,
    calculate_transfer_curve,
    evaluate_transfer_point,
)


class TransferModelTests(unittest.TestCase):
    def test_vgs_zero_gives_idss_in_shockley_region(self):
        point = evaluate_transfer_point(0.0, 10.0, -4.0)

        self.assertEqual(point.status, SHOCKLEY)
        self.assertAlmostEqual(point.id_ma, 10.0, places=9)

    def test_midrange_vgs_gives_quarter_idss(self):
        point = evaluate_transfer_point(-2.0, 10.0, -4.0)

        self.assertEqual(point.status, SHOCKLEY)
        self.assertAlmostEqual(point.id_ma, 2.5, places=9)

    def test_vgs_at_vp_is_cutoff_with_zero_current(self):
        point = evaluate_transfer_point(-4.0, 10.0, -4.0)

        self.assertEqual(point.status, CUTOFF)
        self.assertEqual(point.id_ma, 0.0)

    def test_vgs_below_vp_is_cutoff_with_zero_current(self):
        point = evaluate_transfer_point(-5.0, 10.0, -4.0)

        self.assertEqual(point.status, CUTOFF)
        self.assertEqual(point.id_ma, 0.0)

    def test_forward_bias_is_rejected_as_outside_lab05_model_scope(self):
        with self.assertRaisesRegex(
            ValueError,
            r"VGS \(V\).*outside the N-channel JFET Lab 05 model scope",
        ):
            evaluate_transfer_point(0.5, 10.0, -4.0)

    def test_boundary_tolerance_keeps_vgs_zero_in_shockley_region(self):
        point = evaluate_transfer_point(5e-10, 10.0, -4.0)

        self.assertEqual(point.status, SHOCKLEY)
        self.assertAlmostEqual(point.id_ma, 10.0, places=6)

    def test_boundary_tolerance_keeps_vgs_near_vp_in_cutoff(self):
        point = evaluate_transfer_point(-4.0 + 5e-10, 10.0, -4.0)

        self.assertEqual(point.status, CUTOFF)
        self.assertEqual(point.id_ma, 0.0)

    def test_invalid_device_parameters_raise_outside_scope_errors(self):
        cases = [
            (0.0, -4.0, r"IDSS \(mA\).*greater than 0.*outside the N-channel JFET Lab 05 model scope"),
            (-1.0, -4.0, r"IDSS \(mA\).*greater than 0.*outside the N-channel JFET Lab 05 model scope"),
            (10.0, 0.0, r"VP \(V\).*less than 0.*outside the N-channel JFET Lab 05 model scope"),
            (10.0, 4.0, r"VP \(V\).*less than 0.*outside the N-channel JFET Lab 05 model scope"),
            (math.nan, -4.0, r"IDSS \(mA\).*finite"),
            (10.0, math.inf, r"VP \(V\).*finite"),
        ]
        for idss, vp, pattern in cases:
            with self.subTest(idss=idss, vp=vp):
                with self.assertRaisesRegex(ValueError, pattern):
                    evaluate_transfer_point(-1.0, idss, vp)

    def test_non_finite_vgs_raises_clear_error(self):
        with self.assertRaisesRegex(ValueError, r"VGS \(V\).*finite"):
            evaluate_transfer_point(math.nan, 10.0, -4.0)


class SweepTests(unittest.TestCase):
    def test_default_step_is_point_one_volt(self):
        self.assertEqual(DEFAULT_VGS_STEP, 0.1)

    def test_auto_sweep_runs_from_vp_to_zero_inclusive(self):
        points = build_auto_vgs_sweep(-4.0)

        self.assertEqual(len(points), 41)
        self.assertEqual(points[0], -4.0)
        self.assertAlmostEqual(points[20], -2.0, places=9)
        self.assertEqual(points[-1], 0.0)

    def test_auto_sweep_appends_zero_when_step_does_not_land_on_it(self):
        points = build_auto_vgs_sweep(-1.25)

        self.assertEqual(len(points), 14)
        self.assertEqual(points[0], -1.25)
        self.assertEqual(points[-1], 0.0)
        self.assertAlmostEqual(points[-2], -0.05, places=9)

    def test_auto_sweep_rejects_non_negative_vp_as_outside_scope(self):
        for vp in (0.0, 4.0):
            with self.subTest(vp=vp):
                with self.assertRaisesRegex(
                    ValueError,
                    r"VP \(V\).*outside the N-channel JFET Lab 05 model scope",
                ):
                    build_auto_vgs_sweep(vp)

    def test_sweep_includes_both_endpoints(self):
        points = build_vgs_sweep(-4.0, 0.0, 1.0)

        self.assertEqual(points, [-4.0, -3.0, -2.0, -1.0, 0.0])

    def test_step_larger_than_span_returns_start_and_stop(self):
        self.assertEqual(build_vgs_sweep(-4.0, 0.0, 10.0), [-4.0, 0.0])

    def test_sweep_accepts_exactly_1000_points(self):
        points = build_vgs_sweep(-999.0, 0.0, 1.0)

        self.assertEqual(len(points), 1000)

    def test_invalid_sweeps_raise_clear_errors(self):
        cases = [
            (0.0, -4.0, 1.0, "VGS_start.*<=.*VGS_stop"),
            (-4.0, 0.0, 0.0, "VGS_step.*greater than 0"),
            (-4.0, 0.0, -1.0, "VGS_step.*greater than 0"),
            (-4.0, 0.0, math.nan, "VGS_step.*finite"),
            (-4.0, -4.0, 1.0, "between 2 and 1000"),
            (-1000.0, 0.0, 1.0, "between 2 and 1000"),
        ]
        for start, stop, step, pattern in cases:
            with self.subTest(start=start, stop=stop, step=step):
                with self.assertRaisesRegex(ValueError, pattern):
                    build_vgs_sweep(start, stop, step)

    def test_auto_transfer_curve_for_idss_8_and_vp_minus_4(self):
        points = calculate_transfer_curve(8.0, -4.0)
        by_vgs = {round(point.vgs_v, 9): point for point in points}

        self.assertEqual(len(points), 41)
        self.assertEqual(by_vgs[-4.0].status, CUTOFF)
        self.assertEqual(by_vgs[-4.0].id_ma, 0.0)
        self.assertEqual(by_vgs[-2.0].status, SHOCKLEY)
        self.assertAlmostEqual(by_vgs[-2.0].id_ma, 2.0, places=9)
        self.assertEqual(by_vgs[0.0].status, SHOCKLEY)
        self.assertAlmostEqual(by_vgs[0.0].id_ma, 8.0, places=9)

    def test_generic_transfer_characteristic_end_to_end(self):
        points = calculate_transfer_characteristic(10.0, -4.0, -4.0, 0.0, 1.0)

        self.assertEqual(
            [point.status for point in points],
            [CUTOFF, SHOCKLEY, SHOCKLEY, SHOCKLEY, SHOCKLEY],
        )
        self.assertEqual(
            [round(point.id_ma, 9) for point in points],
            [0.0, 0.625, 2.5, 5.625, 10.0],
        )


if __name__ == "__main__":
    unittest.main()
