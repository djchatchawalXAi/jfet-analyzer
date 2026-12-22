import io
import json
import re
import unittest
from urllib.parse import urlencode, urlparse
from wsgiref.util import setup_testing_defaults
from xml.etree import ElementTree

from jfet_analyzer.lab06_solver import CASE_ORDER, get_preset
from jfet_analyzer.web import application


def request_wsgi(method, path, payload=None, content_type=None):
    parsed = urlparse(path)
    body = b""
    if payload is not None:
        if isinstance(payload, dict) and content_type == "application/json":
            body = json.dumps(payload).encode("utf-8")
        elif isinstance(payload, dict):
            body = urlencode(payload).encode("utf-8")
            content_type = content_type or "application/x-www-form-urlencoded"
        elif isinstance(payload, str):
            body = payload.encode("utf-8")
        else:
            body = payload

    environ = {}
    setup_testing_defaults(environ)
    environ["REQUEST_METHOD"] = method
    environ["PATH_INFO"] = parsed.path
    environ["QUERY_STRING"] = parsed.query
    environ["wsgi.input"] = io.BytesIO(body)
    environ["CONTENT_LENGTH"] = str(len(body))
    if content_type:
        environ["CONTENT_TYPE"] = content_type

    captured = {}

    def start_response(status, headers, exc_info=None):
        captured["status"] = status
        captured["headers"] = headers
        captured["headers_dict"] = dict(headers)

    chunks = application(environ, start_response)
    data = b"".join(chunks)
    status_code = int(captured["status"].split()[0])
    return status_code, captured["headers_dict"], data.decode("utf-8")


def lab06_form(case_id, **overrides):
    payload = {"mode": "lab6", "case_id": case_id}
    for key, value in get_preset(case_id).items():
        payload[key] = value
    payload.update(overrides)
    return payload


def extract_svgs(html):
    return re.findall(r"<svg\b.*?</svg>", html, re.S)


class Lab06PageTests(unittest.TestCase):
    def test_lab5_default_and_mode_switcher_still_present(self):
        status, headers, body = request_wsgi("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn('data-mode="lab5"', body)
        self.assertIn("Lab 05", body)
        self.assertIn('data-mode-link="lab6"', body)
        self.assertIn('href="/?mode=lab6"', body)
        self.assertEqual(headers.get("Cache-Control"), "no-store")

    def test_lab6_index_shows_form_presets_guardrails_and_qa(self):
        status, headers, body = request_wsgi("GET", "/?mode=lab6")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("Cache-Control"), "no-store")
        self.assertIn('data-mode="lab6"', body)
        self.assertNotIn("data-theme=", body)
        self.assertIn("--bg: #0d0a16;", body)
        self.assertIn("--gold: #fdb913;", body)
        self.assertIn("FET Bias &amp; Q-Point Analyzer", body)
        self.assertIn('data-mode-link="lab5"', body)
        self.assertIn('data-mode-link="lab6"', body)
        self.assertIn('aria-current="page"', body)
        self.assertNotIn("data-svg=", body)
        for case_id in CASE_ORDER:
            self.assertIn(f'data-preset="{case_id}"', body)
            self.assertIn(f'<option value="{case_id}"', body)
        # Default Lab 6 case is EE02, with its reference preset values.
        self.assertIn('name="case_id" value="EE02"', body)
        self.assertIn('name="idss_ma"', body)
        self.assertIn('value="8"', body)
        self.assertIn("Lab 06 Guardrails", body)
        self.assertIn("ER-01", body)
        self.assertIn("ER-02", body)
        self.assertIn('id="learning-qa"', body)
        self.assertEqual(body.count('data-qa="'), 5)
        self.assertIn("จุดตัด", body)
        self.assertIn("intersection", body)

    def test_lab6_index_preset_can_be_selected_by_query_and_path_alias(self):
        status, _headers, body = request_wsgi("GET", "/?mode=lab6&case=EE07")
        self.assertEqual(status, 200)
        self.assertIn('name="case_id" value="EE07"', body)
        self.assertIn('id="lab06-vt_v"', body)
        self.assertNotIn('id="lab06-idss_ma"', body)

        alias_status, _headers, alias_body = request_wsgi("GET", "/lab6?case=EE09")
        self.assertEqual(alias_status, 200)
        self.assertIn('name="case_id" value="EE09"', alias_body)
        self.assertIn('id="lab06-rg_kohm"', alias_body)

        bad_status, _headers, bad_body = request_wsgi("GET", "/?mode=lab6&case=EE10")
        self.assertEqual(bad_status, 200)
        self.assertIn('name="case_id" value="EE02"', bad_body)

    def test_unknown_query_mode_is_rejected(self):
        status, _headers, body = request_wsgi("GET", "/?mode=lab99")
        self.assertEqual(status, 400)
        self.assertIn("Unknown mode", body)

    def test_lab6_index_only_shows_topology_relevant_fields(self):
        expected_fields = {
            "EE01": {"idss_ma", "vp_v", "vdd_v", "rd_kohm", "vg_v"},
            "EE02": {"idss_ma", "vp_v", "vdd_v", "rd_kohm", "rs_kohm"},
            "EE03": {
                "idss_ma", "vp_v", "vdd_v", "rd_kohm", "rs_kohm", "r1_kohm", "r2_kohm"
            },
            "EE04": {"idss_ma", "vp_v", "vdd_v", "rd_kohm", "vg_v"},
            "EE05": {"idss_ma", "vp_v", "vdd_v", "rd_kohm", "rs_kohm"},
            "EE06": {
                "idss_ma", "vp_v", "vdd_v", "rd_kohm", "rs_kohm", "r1_kohm", "r2_kohm"
            },
            "EE07": {"vt_v", "k_ma_v2", "vdd_v", "rd_kohm", "vg_v"},
            "EE08": {
                "vt_v", "k_ma_v2", "vdd_v", "rd_kohm", "rs_kohm", "r1_kohm", "r2_kohm"
            },
            "EE09": {"vt_v", "k_ma_v2", "vdd_v", "rd_kohm", "rg_kohm"},
        }
        for case_id, fields in expected_fields.items():
            with self.subTest(case_id=case_id):
                status, _headers, body = request_wsgi(
                    "GET", f"/?mode=lab6&case={case_id}"
                )
                self.assertEqual(status, 200)
                found = set(
                    re.findall(r'<input id="lab06-([a-z0-9_]+)"', body)
                )
                self.assertEqual(found, fields)
                for field in fields:
                    self.assertIn(f'name="{field}"', body)


class Lab06FormAndApiTests(unittest.TestCase):
    def test_html_analysis_ee02_has_q_point_plots_schematic_equations_and_qa(self):
        status, headers, body = request_wsgi(
            "POST", "/analyze", lab06_form("EE02")
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("Cache-Control"), "no-store")
        self.assertIn('data-result-case="EE02"', body)
        self.assertIn('<span class="status-pill">MODEL_VALID</span>', body)
        self.assertIn("MODEL_VALID = YES", body)
        self.assertIn("2.000", body)
        self.assertIn("-2.000", body)
        self.assertIn("9.000", body)
        self.assertIn("Equation Breakdown", body)
        self.assertIn("Node-voltage checks", body)
        self.assertIn("Physical-root selection", body)
        self.assertIn("mA/V²", body)
        self.assertIn("Section 10", body)
        self.assertEqual(body.count('data-qa="'), 5)
        self.assertIn("จุดตัด", body)
        self.assertIn("intersection", body)
        self.assertIn('data-spice-status=', body)

        svgs = extract_svgs(body)
        self.assertEqual(len(svgs), 3)
        parsed = []
        for svg in svgs:
            root = ElementTree.fromstring(svg)
            parsed.append(root)
        plot_a = next(
            root for root in parsed if root.attrib.get("data-svg") == "plot-transfer"
        )
        plot_b = next(
            root for root in parsed if root.attrib.get("data-svg") == "plot-load-line"
        )
        schematic = next(
            root for root in parsed if root.attrib.get("data-schematic") == "true"
        )
        self.assertEqual(plot_a.attrib["data-plot"], "transfer")
        self.assertEqual(plot_b.attrib["data-plot"], "drain-load")
        self.assertEqual(schematic.attrib["data-device"], "JFET")
        self.assertEqual(schematic.attrib["data-topology"], "Self-Bias")
        self.assertEqual(schematic.attrib["data-status"], "MODEL_VALID")
        self.assertIn("Plot A", body)
        self.assertIn("Plot B", body)
        plot_a_text = " ".join(
            node.text or "" for node in plot_a.findall(".//{*}text")
        )
        plot_b_text = " ".join(
            node.text or "" for node in plot_b.findall(".//{*}text")
        )
        self.assertIn("VGS (V)", plot_a_text)
        self.assertIn("VDS (V)", plot_b_text)
        self.assertNotIn("VDS (V)", plot_a_text)
        # Both plots carry Q-point series in their own planes; the curves are separate.
        transfer_q = next(
            node
            for node in plot_a.iter()
            if node.attrib.get("data-series") == "q-point"
            and node.attrib.get("data-plot") == "transfer"
        )
        load_q = next(
            node
            for node in plot_b.iter()
            if node.attrib.get("data-series") == "q-point"
            and node.attrib.get("data-plot") == "drain-load"
        )
        self.assertIsNotNone(transfer_q)
        self.assertIsNotNone(load_q)
        self.assertNotEqual(transfer_q.attrib["points"], load_q.attrib["points"])
        self.assertIsNotNone(plot_a.find(".//*[@data-series='bias-line']"))
        self.assertIsNotNone(plot_a.find(".//*[@data-series='transfer-curve']"))
        self.assertIsNotNone(plot_b.find(".//*[@data-series='drain-load-line']"))
        self.assertIsNone(plot_b.find(".//*[@data-series='transfer-curve']"))

    def test_every_case_returns_valid_svg_plots_and_device_accurate_schematic(self):
        for case_id in CASE_ORDER:
            with self.subTest(case_id=case_id):
                payload = lab06_form(case_id)
                status, _headers, body = request_wsgi("POST", "/analyze", payload)
                self.assertEqual(status, 200)
                svgs = extract_svgs(body)
                self.assertEqual(len(svgs), 3)
                roots = [ElementTree.fromstring(svg) for svg in svgs]
                schematic = next(
                    root
                    for root in roots
                    if root.attrib.get("data-schematic") == "true"
                )
                device = schematic.attrib["data-device"]
                self.assertIn(f'data-device-symbol="{device}"', body)
                notes = {
                    "JFET": "N-channel JFET",
                    "d-MOSFET": "N-channel d-MOSFET",
                    "e-MOSFET": "N-channel e-MOSFET",
                }
                self.assertIn(notes[device], body)
                if case_id in ("EE01", "EE02", "EE03"):
                    self.assertEqual(device, "JFET")
                elif case_id in ("EE04", "EE05", "EE06"):
                    self.assertEqual(device, "d-MOSFET")
                else:
                    self.assertEqual(device, "e-MOSFET")
                self.assertEqual(
                    schematic.attrib.get("data-case"), case_id
                )

    def test_jfet_dmosfet_emosfet_schematics_are_distinct(self):
        bodies = {}
        for case_id in ("EE02", "EE05", "EE07"):
            status, _headers, body = request_wsgi(
                "POST", "/analyze", lab06_form(case_id)
            )
            self.assertEqual(status, 200)
            bodies[case_id] = extract_svgs(body)[2]
        self.assertIn("gate arrow points toward", bodies["EE02"])
        self.assertIn("depletion: solid channel", bodies["EE05"])
        self.assertIn("enhancement: broken channel", bodies["EE07"])
        self.assertNotEqual(bodies["EE02"], bodies["EE05"])
        self.assertNotEqual(bodies["EE05"], bodies["EE07"])
        # MOSFETs use an insulated gate plate and body arrow, JFET does not.
        self.assertNotIn("body tied to source", bodies["EE02"].lower())
        self.assertIn("body tied to source", bodies["EE05"].lower())
        self.assertIn("body tied to source", bodies["EE07"].lower())

    def test_topology_specific_wiring_appears_in_schematic(self):
        status, _headers, body = request_wsgi(
            "POST", "/analyze", lab06_form("EE03")
        )
        self.assertEqual(status, 200)
        self.assertIn('data-component="R1"', body)
        self.assertIn('data-component="R2"', body)
        self.assertIn('data-component="RD"', body)
        self.assertIn('data-component="RS"', body)
        self.assertIn("R1/R2 set VG", body)

        status, _headers, body = request_wsgi(
            "POST", "/analyze", lab06_form("EE09")
        )
        self.assertEqual(status, 200)
        self.assertIn('data-component="RG"', body)
        self.assertIn("RG = feedback", body)
        self.assertIn("VG ≈ VD", body)

    def test_api_lab6_analyze_returns_structured_result(self):
        status, headers, body = request_wsgi(
            "POST", "/api/lab6/analyze", lab06_form("EE08"), "application/json"
        )
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["mode"], "lab6")
        self.assertEqual(data["case_id"], "EE08")
        self.assertEqual(data["status"], "MODEL_VALID")
        self.assertTrue(data["model_valid"])
        self.assertAlmostEqual(data["q_point"]["idq_ma"], 2.0, places=9)
        self.assertAlmostEqual(data["q_point"]["vgsq_v"], 4.0, places=9)
        self.assertAlmostEqual(data["q_point"]["vdsq_v"], 10.0, places=9)
        self.assertAlmostEqual(data["nodes"]["vg_v"], 5.0, places=9)
        self.assertAlmostEqual(data["nodes"]["vs_v"], 1.0, places=9)
        self.assertAlmostEqual(data["nodes"]["vd_v"], 11.0, places=9)
        self.assertAlmostEqual(data["nodes"]["vds_v"], 10.0, places=9)
        self.assertIn("equations", data)
        self.assertIn("spice", data)
        self.assertNotIn("transfer", data)  # not the Lab 05 payload shape
        self.assertEqual(headers.get("Cache-Control"), "no-store")

    def test_payload_case_keys_dispatch_to_lab6_through_shared_api(self):
        # Hidden mode field is not required if a Lab 6 case key is present.
        payload = lab06_form("EE04")
        payload.pop("mode")
        status, _headers, body = request_wsgi(
            "POST", "/api/analyze", payload, "application/json"
        )
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["case_id"], "EE04")
        self.assertEqual(data["device_type"], "d-MOSFET")
        self.assertAlmostEqual(data["q_point"]["idq_ma"], 12.5, places=9)

        payload = {"topology": "EE07", **get_preset("EE07")}
        status, _headers, body = request_wsgi(
            "POST", "/api/analyze", payload, "application/json"
        )
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["case_id"], "EE07")
        self.assertEqual(data["status"], "MODEL_VALID")

        # Form post to shared /analyze with mode=lab6 also works.
        status, _headers, body = request_wsgi("POST", "/analyze", lab06_form("EE09"))
        self.assertEqual(status, 200)
        self.assertIn('data-result-case="EE09"', body)

    def test_lab6_alias_post_and_presets_endpoint(self):
        status, _headers, body = request_wsgi(
            "POST", "/lab6/analyze", lab06_form("EE01")
        )
        self.assertEqual(status, 200)
        self.assertIn('data-result-case="EE01"', body)

        status, _headers, body = request_wsgi("GET", "/api/lab6/presets")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["lab"], "Lab 06")
        self.assertEqual([c["case_id"] for c in data["cases"]], list(CASE_ORDER))
        for case in data["cases"]:
            self.assertEqual(set(case["preset"]), set(case["inputs"]))
            self.assertIn(case["device_type"], ("JFET", "d-MOSFET", "e-MOSFET"))

    def test_lab5_routes_and_api_remain_backward_compatible(self):
        lab5_payload = {
            "idss_ma": 8,
            "vp_v": -4,
            "vgs_v": -2,
            "vdd_v": 15,
            "rd_kohm": 2,
            "rs_kohm": 1,
        }
        status, _headers, body = request_wsgi(
            "POST", "/api/analyze", lab5_payload, "application/json"
        )
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertIn("self_bias", data)
        self.assertEqual(data["self_bias"]["status"], "SATURATED")
        self.assertAlmostEqual(data["self_bias"]["idq_ma"], 2.0, places=9)

        status, _headers, body = request_wsgi("POST", "/analyze", lab5_payload)
        self.assertEqual(status, 200)
        self.assertIn("SUT Arcane JFET Analyzer", body)
        self.assertIn("Self-Bias Q-Point", body)
        self.assertNotIn('data-mode="lab6"', body)

        status, _headers, body = request_wsgi("GET", "/api/health")
        data = json.loads(body)
        self.assertEqual(data["lab"], "Lab 05")
        self.assertIn("lab6", data["modes"])
        self.assertIn("ngspice", data)
        self.assertIn("available", data["ngspice"])


class Lab06WebGuardrailTests(unittest.TestCase):
    def test_er01_live_recompute_is_never_cached(self):
        first_status, _headers, first = request_wsgi(
            "POST", "/api/lab6/analyze", lab06_form("EE02"), "application/json"
        )
        second_status, _headers, second = request_wsgi(
            "POST",
            "/api/lab6/analyze",
            lab06_form("EE02", vdd_v=10.0),
            "application/json",
        )
        self.assertEqual(first_status, 200)
        self.assertEqual(second_status, 200)
        first_data = json.loads(first)
        second_data = json.loads(second)
        self.assertAlmostEqual(first_data["q_point"]["vdsq_v"], 9.0, places=9)
        self.assertAlmostEqual(second_data["q_point"]["vdsq_v"], 4.0, places=9)
        self.assertEqual(first_data["inputs"]["vdd_v"], 15.0)
        self.assertEqual(second_data["inputs"]["vdd_v"], 10.0)

        html_status, _headers, html_body = request_wsgi(
            "POST", "/analyze", lab06_form("EE02", rd_kohm=1.0)
        )
        self.assertEqual(html_status, 200)
        # RD = 1 kOhm -> VDSQ = 15 - 2*(1+1) = 11 V and VD = 15 - 2*1 = 13 V.
        self.assertIn("11.000", html_body)
        self.assertIn("13.000", html_body)

    def test_low_vdd_html_and_api_report_saturation_warning(self):
        status, _headers, body = request_wsgi(
            "POST", "/api/lab6/analyze", lab06_form("EE02", vdd_v=6.0), "application/json"
        )
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["status"], "SATURATION_WARNING")
        self.assertFalse(data["model_valid"])
        self.assertFalse(data["saturated"])
        self.assertIn("not MODEL_VALID", data["warning"])

        status, _headers, body = request_wsgi(
            "POST", "/analyze", lab06_form("EE02", vdd_v=6.0)
        )
        self.assertEqual(status, 200)
        self.assertIn(
            '<span class="status-pill">SATURATION_WARNING</span>', body
        )
        self.assertIn("MODEL_VALID = NO", body)
        self.assertIn("not MODEL_VALID", body)
        svgs = [ElementTree.fromstring(svg) for svg in extract_svgs(body)]
        self.assertTrue(all(root.tag.endswith("svg") for root in svgs))

    def test_cutoff_case_never_claims_model_valid(self):
        status, _headers, body = request_wsgi(
            "POST",
            "/api/lab6/analyze",
            lab06_form("EE07", vg_v=1.0),
            "application/json",
        )
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["status"], "CUTOFF")
        self.assertFalse(data["model_valid"])
        self.assertEqual(data["q_point"]["idq_ma"], 0.0)
        self.assertAlmostEqual(data["q_point"]["vdsq_v"], 15.0, places=9)

        status, _headers, body = request_wsgi(
            "POST", "/analyze", lab06_form("EE07", vg_v=1.0)
        )
        self.assertEqual(status, 200)
        self.assertIn('<span class="status-pill">CUTOFF</span>', body)
        self.assertIn("MODEL_VALID = NO", body)
        self.assertIn("Q (CUTOFF)", extract_svgs(body)[0])
        self.assertNotIn('<span class="status-pill">MODEL_VALID</span>', body)

    def test_no_physical_root_renders_gracefully(self):
        bad = lab06_form("EE03", vdd_v=15.0, r1_kohm=100.0, r2_kohm=400.0)
        status, _headers, body = request_wsgi(
            "POST", "/api/lab6/analyze", bad, "application/json"
        )
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertEqual(data["status"], "NO_PHYSICAL_ROOT")
        self.assertFalse(data["model_valid"])
        self.assertIsNone(data["q_point"]["idq_ma"])
        self.assertIsNone(data["q_point"]["vgsq_v"])
        self.assertIsNone(data["q_point"]["vdsq_v"])
        self.assertIsNone(data["nodes"]["vg_v"])

        status, _headers, body = request_wsgi("POST", "/analyze", bad)
        self.assertEqual(status, 200)
        self.assertIn('<span class="status-pill">NO_PHYSICAL_ROOT</span>', body)
        self.assertIn("MODEL_VALID = NO", body)
        svgs = extract_svgs(body)
        self.assertEqual(len(svgs), 3)
        for svg in svgs:
            ElementTree.fromstring(svg)
        self.assertIn("No Q-point plotted: NO_PHYSICAL_ROOT", svgs[0])
        self.assertIn("No Q-point plotted: NO_PHYSICAL_ROOT", svgs[1])

    def test_invalid_inputs_return_400_on_html_and_api(self):
        bad = lab06_form("EE01", vg_v=2.0)
        status, _headers, body = request_wsgi("POST", "/api/lab6/analyze", bad, "application/json")
        self.assertEqual(status, 400)
        data = json.loads(body)
        self.assertIn("VGS <= 0", data["error"])
        self.assertNotIn("status", data)

        status, _headers, body = request_wsgi("POST", "/analyze", bad)
        self.assertEqual(status, 400)
        self.assertIn('class="alert alert-error"', body)
        self.assertIn("Input error", body)
        self.assertNotIn("data-result-case=", body)

        missing = lab06_form("EE02")
        missing.pop("idss_ma")
        status, _headers, body = request_wsgi(
            "POST", "/api/lab6/analyze", missing, "application/json"
        )
        self.assertEqual(status, 400)
        self.assertIn("required", json.loads(body)["error"])

        status, _headers, body = request_wsgi(
            "POST", "/api/lab6/analyze", lab06_form("EE02", idss_ma="8 mA"), "application/json"
        )
        self.assertEqual(status, 400)
        self.assertIn("number without unit text", json.loads(body)["error"])

        status, _headers, body = request_wsgi(
            "POST", "/api/lab6/analyze", {"mode": "lab6", "case_id": "EE99"}, "application/json"
        )
        self.assertEqual(status, 400)
        self.assertIn("Unknown Lab 06 case", json.loads(body)["error"])

    def test_error_page_escapes_user_input(self):
        bad = lab06_form("EE02", idss_ma="<script>alert(1)</script>")
        status, _headers, body = request_wsgi("POST", "/analyze", bad)
        self.assertEqual(status, 400)
        self.assertNotIn("<script>alert(1)</script>", body)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", body)
        self.assertIn('data-preset="EE02"', body)

    def test_ngspice_fallback_badge_does_not_break_page(self):
        status, _headers, body = request_wsgi(
            "POST", "/analyze", lab06_form("EE02")
        )
        self.assertEqual(status, 200)
        self.assertIn("ngspice Comparison", body)
        self.assertIn("Analytical solver", body)
        self.assertTrue(
            "ngspice unavailable" in body
            or "ngspice · MATCH" in body
            or "ngspice · MISMATCH" in body
            or "ngspice error" in body
        )
        # No crash even if ngspice is absent; netlist remains inspectable.
        self.assertIn(".op", body)


class Lab06MethodTests(unittest.TestCase):
    def test_wrong_methods_return_405_with_allow(self):
        for method, path in (
            ("POST", "/?mode=lab6"),
            ("POST", "/lab6"),
            ("GET", "/analyze"),
            ("GET", "/lab6/analyze"),
            ("GET", "/api/lab6/analyze"),
            ("POST", "/api/lab6/presets"),
        ):
            with self.subTest(method=method, path=path):
                status, headers, _body = request_wsgi(method, path)
                self.assertEqual(status, 405)
                self.assertIn("Allow", headers)

    def test_unknown_lab6_api_route_is_404_json(self):
        status, _headers, body = request_wsgi("GET", "/api/lab6/unknown")
        self.assertEqual(status, 404)
        self.assertEqual(json.loads(body), {"error": "Not found."})


if __name__ == "__main__":
    unittest.main()
