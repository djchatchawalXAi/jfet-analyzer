import math
import unittest

from jfet_analyzer.lab06_solver import (
    CASE_ORDER,
    CUTOFF,
    MODEL_VALID,
    NO_PHYSICAL_ROOT,
    SATURATION_WARNING,
    device_current_ma,
    get_case_metadata,
    get_preset,
    list_cases,
    normalize_case_id,
    solve_lab06,
)
from jfet_analyzer.transfer import CUTOFF as TRANSFER_CUTOFF


class Lab06SolverReferenceTests(unittest.TestCase):
    def test_all_nine_cases_are_listed_with_device_and_topology(self):
        cases = list_cases()
        self.assertEqual([c["case_id"] for c in cases], list(CASE_ORDER))
        self.assertEqual(
            list(CASE_ORDER),
            ["EE01", "EE02", "EE03", "EE04", "EE05", "EE06", "EE07", "EE08", "EE09"],
        )
        self.assertEqual(
            [(c["device_type"], c["bias_type"]) for c in cases],
            [
                ("JFET", "Fixed Bias"),
                ("JFET", "Self-Bias"),
                ("JFET", "Voltage-Divider Bias"),
                ("d-MOSFET", "Fixed Bias"),
                ("d-MOSFET", "Self-Bias"),
                ("d-MOSFET", "Voltage-Divider Bias"),
                ("e-MOSFET", "Fixed Bias"),
                ("e-MOSFET", "Voltage-Divider Bias"),
                ("e-MOSFET", "Drain-to-Gate Feedback Bias"),
            ],
        )
        for meta in cases:
            self.assertIn("preset", meta)
            self.assertTrue(meta["preset"])
            self.assertEqual(meta["case_id"], normalize_case_id(meta["case_id"].lower()))

    def test_ee01_jfet_fixed_bias(self):
        r = solve_lab06("EE01", get_preset("EE01"))
        self.assertEqual(r.status, MODEL_VALID)
        self.assertTrue(r.model_valid)
        self.assertTrue(r.saturated)
        self.assertAlmostEqual(r.idq_ma, 2.0, places=9)
        self.assertAlmostEqual(r.vgsq_v, -2.0, places=9)
        self.assertAlmostEqual(r.vdsq_v, 11.0, places=9)
        self.assertEqual(r.vg_v, -2.0)
        self.assertEqual(r.vs_v, 0.0)
        self.assertAlmostEqual(r.vd_v, 11.0, places=9)
        self.assertIsNone(r.warning)

    def test_ee02_jfet_self_bias_reference_q_point(self):
        r = solve_lab06("EE02", get_preset("EE02"))
        self.assertEqual(r.status, MODEL_VALID)
        self.assertAlmostEqual(r.idq_ma, 2.0, places=9)
        self.assertAlmostEqual(r.vgsq_v, -2.0, places=9)
        self.assertAlmostEqual(r.vdsq_v, 9.0, places=9)
        self.assertAlmostEqual(r.vg_v, 0.0, places=9)
        self.assertAlmostEqual(r.vs_v, 2.0, places=9)
        self.assertAlmostEqual(r.vd_v, 11.0, places=9)
        self.assertAlmostEqual(r.saturation_limit_v, 2.0, places=9)
        self.assertAlmostEqual(r.saturation_margin_v, 7.0, places=9)

    def test_ee03_jfet_voltage_divider_uses_divider_vg_and_physical_root(self):
        r = solve_lab06("EE03", get_preset("EE03"))
        self.assertEqual(r.status, MODEL_VALID)
        self.assertAlmostEqual(r.vg_v, 3.0, places=9)
        self.assertAlmostEqual(r.derived_parameters["divider_vg_v"], 3.0, places=9)
        # Physical root must satisfy both Shockley and VGS = VG - ID*RS.
        self.assertAlmostEqual(r.idq_ma, 8.0 * (1.0 - r.vgsq_v / -4.0) ** 2, places=6)
        self.assertAlmostEqual(r.vgsq_v, r.vg_v - r.idq_ma * 1.0, places=6)
        self.assertAlmostEqual(r.vdsq_v, 15.0 - r.idq_ma * (1.0 + 1.0), places=6)
        self.assertNotAlmostEqual(r.vgsq_v, r.vg_v, places=3)
        self.assertLessEqual(r.vgsq_v, 0.0)
        self.assertGreater(r.vgsq_v, -4.0)
        self.assertTrue(r.saturated)

    def test_ee04_dmosfet_fixed_accepts_positive_zero_and_negative_vgs(self):
        positive = solve_lab06("EE04", get_preset("EE04"))
        self.assertEqual(positive.status, MODEL_VALID)
        self.assertAlmostEqual(positive.vgsq_v, 1.0, places=9)
        self.assertAlmostEqual(positive.idq_ma, 12.5, places=9)
        self.assertAlmostEqual(positive.vdsq_v, 8.75, places=9)

        zero = solve_lab06("EE04", get_preset("EE04"), vg_v=0.0)
        self.assertEqual(zero.status, MODEL_VALID)
        self.assertAlmostEqual(zero.idq_ma, 8.0, places=9)
        self.assertAlmostEqual(zero.vdsq_v, 11.0, places=9)

        negative = solve_lab06("EE04", get_preset("EE04"), vg_v=-2.0)
        self.assertEqual(negative.status, MODEL_VALID)
        self.assertAlmostEqual(negative.idq_ma, 2.0, places=9)
        self.assertAlmostEqual(negative.vdsq_v, 14.0, places=9)

    def test_ee05_dmosfet_self_bias_default(self):
        r = solve_lab06("EE05", get_preset("EE05"))
        self.assertEqual(r.status, MODEL_VALID)
        self.assertAlmostEqual(r.idq_ma, 2.0, places=9)
        self.assertAlmostEqual(r.vgsq_v, -2.0, places=9)
        self.assertAlmostEqual(r.vdsq_v, 9.0, places=9)

    def test_ee06_dmosfet_divider_positive_physical_root(self):
        r = solve_lab06("EE06", get_preset("EE06"))
        self.assertEqual(r.status, MODEL_VALID)
        self.assertAlmostEqual(r.vg_v, 3.0, places=9)
        self.assertGreater(r.vgsq_v, 0.0)
        self.assertAlmostEqual(
            r.idq_ma, 8.0 * (1.0 - r.vgsq_v / -4.0) ** 2, places=6
        )
        self.assertAlmostEqual(r.vgsq_v, r.vg_v - r.idq_ma * 0.2, places=6)
        self.assertAlmostEqual(r.idq_ma, 11.266028275955, places=6)
        self.assertAlmostEqual(r.vgsq_v, 0.746794344809, places=6)
        self.assertAlmostEqual(r.vdsq_v, 15.0 - r.idq_ma * 0.7, places=6)

    def test_ee07_emosfet_fixed_bias_and_cutoff(self):
        r = solve_lab06("EE07", get_preset("EE07"))
        self.assertEqual(r.status, MODEL_VALID)
        self.assertAlmostEqual(r.idq_ma, 4.0, places=9)
        self.assertAlmostEqual(r.vgsq_v, 4.0, places=9)
        self.assertAlmostEqual(r.vdsq_v, 7.0, places=9)
        self.assertTrue(r.saturated)

        cutoff = solve_lab06("EE07", get_preset("EE07"), vg_v=2.0)
        self.assertEqual(cutoff.status, CUTOFF)
        self.assertFalse(cutoff.model_valid)
        self.assertFalse(cutoff.saturated)
        self.assertEqual(cutoff.region, "CUTOFF")
        self.assertEqual(cutoff.idq_ma, 0.0)
        self.assertAlmostEqual(cutoff.vgsq_v, 2.0, places=9)
        self.assertAlmostEqual(cutoff.vdsq_v, 15.0, places=9)
        self.assertIsNone(cutoff.saturation_limit_v)
        self.assertIn("CUTOFF", cutoff.root_note)

        below = solve_lab06("EE07", get_preset("EE07"), vg_v=0.5)
        self.assertEqual(below.status, CUTOFF)
        self.assertEqual(below.idq_ma, 0.0)

    def test_ee08_emosfet_divider_reference(self):
        r = solve_lab06("EE08", get_preset("EE08"))
        self.assertEqual(r.status, MODEL_VALID)
        self.assertAlmostEqual(r.vg_v, 5.0, places=9)
        self.assertAlmostEqual(r.idq_ma, 2.0, places=9)
        self.assertAlmostEqual(r.vgsq_v, 4.0, places=9)
        self.assertAlmostEqual(r.vdsq_v, 10.0, places=9)
        self.assertAlmostEqual(r.vs_v, 1.0, places=9)
        self.assertAlmostEqual(r.vd_v, 11.0, places=9)

    def test_ee09_feedback_bias_accepts_rg_and_reports_vg_equals_vd(self):
        r = solve_lab06("EE09", get_preset("EE09"))
        self.assertEqual(r.status, MODEL_VALID)
        self.assertEqual(r.inputs["rg_kohm"], 1000.0)
        self.assertAlmostEqual(r.idq_ma, 4.0, places=9)
        self.assertAlmostEqual(r.vgsq_v, 4.0, places=9)
        self.assertAlmostEqual(r.vdsq_v, 4.0, places=9)
        self.assertAlmostEqual(r.vg_v, r.vd_v, places=9)
        self.assertAlmostEqual(r.vd_v, 4.0, places=9)
        self.assertIn("VG = VD", r.equations["node_equations"][0])
        self.assertIn("RG", r.equations["bias_substitution"])


class Lab06SolverGuardrailTests(unittest.TestCase):
    def test_jfet_fixed_positive_vg_is_rejected_not_model_valid(self):
        with self.assertRaisesRegex(ValueError, "VGS <= 0"):
            solve_lab06("EE01", get_preset("EE01"), vg_v=1.0)
        with self.assertRaisesRegex(ValueError, "VGS <= 0"):
            solve_lab06("EE01", get_preset("EE01"), vg_v=0.25)

    def test_dmosfet_fixed_below_vp_reports_cutoff(self):
        r = solve_lab06("EE04", get_preset("EE04"), vg_v=-5.0)
        self.assertEqual(r.status, CUTOFF)
        self.assertFalse(r.model_valid)
        self.assertFalse(r.saturated)
        self.assertEqual(r.idq_ma, 0.0)
        self.assertAlmostEqual(r.vgsq_v, -5.0, places=9)
        self.assertAlmostEqual(r.vdsq_v, 15.0, places=9)

    def test_jfet_divider_rejects_forward_bias_and_zero_supply_warns(self):
        valid = solve_lab06(
            "EE03", get_preset("EE03"), vdd_v=10.0, r1_kohm=900.0, r2_kohm=100.0
        )
        # VG = 1 V with RS = 1 kOhm still has a physical root with VGS <= 0 V.
        self.assertEqual(valid.status, MODEL_VALID)
        self.assertLessEqual(valid.vgsq_v, 0.0)
        self.assertAlmostEqual(valid.vgsq_v, valid.vg_v - valid.idq_ma, places=6)

        no_root = solve_lab06(
            "EE03", get_preset("EE03"), vdd_v=15.0, r1_kohm=100.0, r2_kohm=400.0
        )
        # VG = 12 V cannot be supported with VGS <= 0 across RS = 1 kOhm -> no root.
        self.assertEqual(no_root.status, NO_PHYSICAL_ROOT)
        self.assertFalse(no_root.model_valid)
        self.assertIsNone(no_root.idq_ma)
        self.assertIsNone(no_root.vgsq_v)
        self.assertIn("No physical", no_root.warning)

        low_supply = solve_lab06("EE03", get_preset("EE03"), vdd_v=0.0)
        # VDD = 0 still has the self-bias solution VGS = -2 V, ID = 2 mA,
        # but VDSQ = -4 V fails saturation and must never be MODEL_VALID.
        self.assertEqual(low_supply.status, SATURATION_WARNING)
        self.assertFalse(low_supply.model_valid)
        self.assertAlmostEqual(low_supply.idq_ma, 2.0, places=6)
        self.assertAlmostEqual(low_supply.vdsq_v, -4.0, places=6)

    def test_emosfet_divider_cutoff_when_vg_below_vt(self):
        r = solve_lab06("EE08", get_preset("EE08"), vdd_v=6.0)
        # VG = 6 * 100 / 300 = 2 V = VT -> cutoff.
        self.assertEqual(r.status, CUTOFF)
        self.assertEqual(r.idq_ma, 0.0)
        self.assertAlmostEqual(r.vg_v, 2.0, places=9)
        self.assertAlmostEqual(r.vdsq_v, 6.0, places=9)
        self.assertFalse(r.model_valid)

    def test_emosfet_feedback_cutoff_when_vdd_not_above_vt(self):
        r = solve_lab06("EE09", get_preset("EE09"), vdd_v=2.0)
        self.assertEqual(r.status, CUTOFF)
        self.assertFalse(r.model_valid)
        self.assertEqual(r.idq_ma, 0.0)
        self.assertAlmostEqual(r.vgsq_v, 2.0, places=9)
        self.assertAlmostEqual(r.vdsq_v, 2.0, places=9)

    def test_low_vdd_reports_saturation_warning_not_model_valid(self):
        r = solve_lab06("EE02", get_preset("EE02"), vdd_v=6.0)
        # IDQ = 2 mA, VGSQ = -2 V, VDSQ = 6 - 2*(3) = 0 V < VGS - VP = 2 V.
        self.assertEqual(r.status, SATURATION_WARNING)
        self.assertFalse(r.model_valid)
        self.assertFalse(r.saturated)
        self.assertAlmostEqual(r.idq_ma, 2.0, places=9)
        self.assertAlmostEqual(r.vdsq_v, 0.0, places=9)
        self.assertAlmostEqual(r.saturation_limit_v, 2.0, places=9)
        self.assertAlmostEqual(r.saturation_margin_v, -2.0, places=9)
        self.assertEqual(r.region, "SATURATION_WARNING")
        self.assertIn("not MODEL_VALID", r.warning)
        self.assertIn(
            "insufficient to confirm the actual Q-point", r.warning
        )

    def test_emosfet_low_vdd_saturation_warning(self):
        r = solve_lab06("EE07", get_preset("EE07"), vdd_v=4.0)
        # IDQ = 4 mA, VDSQ = 4 - 8 = -4 V < VGS - VT = 2 V.
        self.assertEqual(r.status, SATURATION_WARNING)
        self.assertFalse(r.model_valid)
        self.assertAlmostEqual(r.idq_ma, 4.0, places=9)
        self.assertAlmostEqual(r.saturation_limit_v, 2.0, places=9)
        self.assertLess(r.saturation_margin_v, 0.0)

    def test_er01_live_recompute_changes_with_each_relevant_input(self):
        base = solve_lab06("EE02", get_preset("EE02"))
        changed = solve_lab06("EE02", get_preset("EE02"), rd_kohm=1.5)
        self.assertAlmostEqual(base.idq_ma, changed.idq_ma, places=9)
        self.assertAlmostEqual(base.vgsq_v, changed.vgsq_v, places=9)
        self.assertNotAlmostEqual(base.vdsq_v, changed.vdsq_v, places=9)
        self.assertAlmostEqual(changed.vdsq_v, 15.0 - 2.0 * (1.5 + 1.0), places=9)

        rs_changed = solve_lab06("EE02", get_preset("EE02"), rs_kohm=2.0)
        self.assertNotAlmostEqual(rs_changed.idq_ma, base.idq_ma, places=3)
        self.assertNotAlmostEqual(rs_changed.vgsq_v, base.vgsq_v, places=3)

        idss_changed = solve_lab06("EE02", get_preset("EE02"), idss_ma=4.0)
        self.assertNotAlmostEqual(idss_changed.idq_ma, base.idq_ma, places=3)

        vp_changed = solve_lab06("EE02", get_preset("EE02"), vp_v=-6.0)
        self.assertNotAlmostEqual(vp_changed.idq_ma, base.idq_ma, places=3)

    def test_er01_non_applicable_inputs_are_ignored(self):
        r = solve_lab06(
            "EE01",
            {
                **get_preset("EE01"),
                "rs_kohm": 999.0,
                "r1_kohm": 1.0,
                "r2_kohm": 1.0,
                "rg_kohm": 5.0,
                "vt_v": 99.0,
                "k_ma_v2": 99.0,
            },
        )
        self.assertEqual(r.status, MODEL_VALID)
        self.assertNotIn("rs_kohm", r.inputs)
        self.assertNotIn("r1_kohm", r.inputs)
        self.assertNotIn("rg_kohm", r.inputs)
        self.assertAlmostEqual(r.idq_ma, 2.0, places=9)

    def test_er02_invalid_inputs_raise_clear_errors(self):
        bad_cases = [
            ("EE02", {"idss_ma": 0.0}, "IDSS"),
            ("EE02", {"idss_ma": -1.0}, "IDSS"),
            ("EE02", {"vp_v": 0.0}, "VP"),
            ("EE02", {"vp_v": 2.0}, "VP"),
            ("EE02", {"vdd_v": -1.0}, "VDD"),
            ("EE02", {"rd_kohm": -1.0}, "RD"),
            ("EE02", {"rs_kohm": -1.0}, "RS"),
            ("EE07", {"vt_v": 0.0}, "VT"),
            ("EE07", {"vt_v": -2.0}, "VT"),
            ("EE07", {"k_ma_v2": 0.0}, "K"),
            ("EE03", {"r1_kohm": 0.0, "r2_kohm": 0.0}, "R1"),
            ("EE03", {"r1_kohm": -1.0}, "R1"),
            ("EE03", {"r2_kohm": -1.0}, "R2"),
            ("EE09", {"rg_kohm": -1.0}, "RG"),
            ("EE02", {"idss_ma": "8 mA"}, "number"),
            ("EE02", {"vdd_v": ""}, "required"),
            ("EE02", {"rd_kohm": "NaN"}, "finite"),
            ("EE02", {"rs_kohm": float("inf")}, "finite"),
        ]
        for case_id, overrides, expected in bad_cases:
            with self.subTest(case_id=case_id, overrides=overrides):
                params = {**get_preset(case_id), **overrides}
                with self.assertRaisesRegex(ValueError, expected):
                    solve_lab06(case_id, params)

    def test_unknown_case_and_missing_required_field_raise(self):
        with self.assertRaisesRegex(ValueError, "Unknown Lab 06 case"):
            solve_lab06("EE10", get_preset("EE02"))
        with self.assertRaisesRegex(ValueError, "required"):
            solve_lab06("EE02", {"idss_ma": 8.0})
        self.assertEqual(get_case_metadata("ee02")["case_id"], "EE02")

    def test_device_current_helpers_match_equations(self):
        params = get_preset("EE02")
        self.assertAlmostEqual(device_current_ma("JFET", -2.0, params), 2.0)
        self.assertEqual(device_current_ma("JFET", -4.0, params), 0.0)
        self.assertAlmostEqual(device_current_ma("d-MOSFET", 2.0, params), 18.0)
        emos = get_preset("EE07")
        self.assertEqual(device_current_ma("e-MOSFET", 2.0, emos), 0.0)
        self.assertAlmostEqual(device_current_ma("e-MOSFET", 4.0, emos), 4.0)
        with self.assertRaises(ValueError):
            device_current_ma("JFET", 0.1, params)
        with self.assertRaises(ValueError):
            device_current_ma("unknown", 0.0, params)

    def test_output_values_are_finite_and_internal_identical(self):
        for case_id in CASE_ORDER:
            with self.subTest(case_id=case_id):
                r = solve_lab06(case_id, get_preset(case_id))
                data = r.to_dict()
                self.assertEqual(data["mode"], "lab6")
                self.assertEqual(data["case_id"], case_id)
                self.assertTrue(all(math.isfinite(v) for v in r.inputs.values()))
                self.assertIn("equations", data)
                self.assertIn("region_check", data["equations"])
                self.assertIn("physical_root", data["equations"])
                self.assertIn("node_equations", data["equations"])
                if r.status == MODEL_VALID:
                    self.assertAlmostEqual(
                        r.vdsq_v, self._vds(r), places=9
                    )
                    self.assertAlmostEqual(
                        r.vgsq_v, self._vgs(r), places=9
                    )
                    self.assertAlmostEqual(r.vg_v - r.vs_v, r.vgsq_v, places=9)

    @staticmethod
    def _vds(r):
        rs = r.inputs.get("rs_kohm", 0.0) if r.bias_type in ("Self-Bias", "Voltage-Divider Bias") else 0.0
        return r.inputs["vdd_v"] - r.idq_ma * (r.inputs["rd_kohm"] + rs)

    @staticmethod
    def _vgs(r):
        if r.bias_type == "Fixed Bias":
            return r.inputs["vg_v"]
        if r.bias_type == "Self-Bias":
            return -r.idq_ma * r.inputs["rs_kohm"]
        if r.bias_type == "Voltage-Divider Bias":
            return r.vg_v - r.idq_ma * r.inputs["rs_kohm"]
        return r.inputs["vdd_v"] - r.idq_ma * r.inputs["rd_kohm"]


if __name__ == "__main__":
    unittest.main()
