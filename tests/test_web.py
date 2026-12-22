import io
import json
import threading
import unittest
import urllib.request
from urllib.parse import urlencode
from wsgiref.util import setup_testing_defaults
from xml.etree import ElementTree

from jfet_analyzer.transfer import CUTOFF, SHOCKLEY
from jfet_analyzer.web import analyze_lab05, application, create_server
from src.self_bias import SATURATED, SATURATION_WARNING


def request_wsgi(method, path, payload=None, content_type=None):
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
    environ["PATH_INFO"] = path
    environ["QUERY_STRING"] = ""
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


class Lab05AnalysisTests(unittest.TestCase):
    def test_valid_inputs_return_real_transfer_curve_and_saturated_q_point(self):
        result = analyze_lab05(
            idss_ma=8.0,
            vp_v=-4.0,
            vdd_v=15.0,
            rd_kohm=2.0,
            rs_kohm=1.0,
            vgs_v=-2.0,
        )

        points = result["transfer"]["points"]
        self.assertEqual(len(points), 41)
        self.assertEqual(points[0]["vgs_v"], -4.0)
        self.assertEqual(points[0]["status"], CUTOFF)
        self.assertEqual(points[0]["id_ma"], 0.0)
        self.assertEqual(points[-1]["vgs_v"], 0.0)
        self.assertEqual(points[-1]["status"], SHOCKLEY)
        self.assertAlmostEqual(points[-1]["id_ma"], 8.0, places=9)
        self.assertEqual(result["transfer"]["point_count"], 41)
        self.assertEqual(result["transfer"]["step_v"], 0.1)

        test_point = result["test_point"]
        self.assertEqual(test_point["vgs_v"], -2.0)
        self.assertAlmostEqual(test_point["id_ma"], 2.0, places=9)
        self.assertEqual(test_point["status"], SHOCKLEY)

        bias = result["self_bias"]
        self.assertAlmostEqual(bias["idq_ma"], 2.0, places=9)
        self.assertAlmostEqual(bias["vgsq_v"], -2.0, places=9)
        self.assertAlmostEqual(bias["vdsq_v"], 9.0, places=9)
        self.assertAlmostEqual(bias["saturation_limit_v"], 2.0, places=9)
        self.assertTrue(bias["saturated"])
        self.assertEqual(bias["status"], SATURATED)
        self.assertIsNone(bias["warning"])

        load_line = result["load_line"]
        self.assertEqual(load_line["equation"], "VGS = -ID * RS")
        self.assertEqual(load_line["gate_voltage_v"], 0.0)
        self.assertAlmostEqual(load_line["id_at_vp_ma"], 4.0, places=9)
        self.assertEqual(load_line["id_at_zero_vgs_ma"], 0.0)

    def test_low_vdd_returns_saturation_warning_with_trial_values(self):
        result = analyze_lab05(
            idss_ma=8.0,
            vp_v=-4.0,
            vdd_v=6.0,
            rd_kohm=2.0,
            rs_kohm=1.0,
        )

        bias = result["self_bias"]
        self.assertAlmostEqual(bias["idq_ma"], 2.0, places=9)
        self.assertAlmostEqual(bias["vgsq_v"], -2.0, places=9)
        self.assertAlmostEqual(bias["vdsq_v"], 0.0, places=9)
        self.assertFalse(bias["saturated"])
        self.assertEqual(bias["status"], SATURATION_WARNING)
        self.assertIn("Saturation condition not met", bias["warning"])
        self.assertIn("not a valid saturated Q-point", bias["warning"])
        self.assertIsNone(result["test_point"])

    def test_invalid_and_out_of_scope_inputs_raise_clear_errors(self):
        cases = [
            ({"idss_ma": 0.0}, r"IDSS \(mA\).*greater than 0.*model scope"),
            ({"idss_ma": -1.0}, r"IDSS \(mA\).*greater than 0.*model scope"),
            ({"vp_v": 0.0}, r"VP \(V\).*less than 0.*model scope"),
            ({"vp_v": 4.0}, r"VP \(V\).*less than 0.*model scope"),
            ({"vgs_v": 1.0}, r"VGS \(V\).*outside.*model scope"),
            ({"vdd_v": -0.1}, r"VDD \(V\).*greater than or equal to 0"),
            ({"rd_kohm": -0.1}, r"RD \(kΩ\).*greater than or equal to 0"),
            ({"rs_kohm": -0.1}, r"RS \(kΩ\).*greater than or equal to 0"),
        ]
        base = {
            "idss_ma": 8.0,
            "vp_v": -4.0,
            "vdd_v": 15.0,
            "rd_kohm": 2.0,
            "rs_kohm": 1.0,
        }
        for overrides, pattern in cases:
            with self.subTest(overrides=overrides):
                args = dict(base)
                args.update(overrides)
                with self.assertRaisesRegex(ValueError, pattern):
                    analyze_lab05(**args)

    def test_same_input_is_deterministic_and_changed_device_changes_curve(self):
        first = analyze_lab05(8.0, -4.0, 15.0, 2.0, 1.0, -2.0)
        second = analyze_lab05(8.0, -4.0, 15.0, 2.0, 1.0, -2.0)
        changed = analyze_lab05(10.0, -4.0, 15.0, 2.0, 1.0, -2.0)

        self.assertEqual(first, second)
        self.assertNotEqual(first["transfer"], changed["transfer"])
        self.assertAlmostEqual(
            first["transfer"]["points"][-1]["id_ma"], 8.0, places=9
        )
        self.assertAlmostEqual(
            changed["transfer"]["points"][-1]["id_ma"], 10.0, places=9
        )


class WebRouteTests(unittest.TestCase):
    def test_get_index_has_lab05_form_with_explicit_units_and_no_results(self):
        status, headers, body = request_wsgi("GET", "/")

        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "text/html; charset=utf-8")
        self.assertEqual(headers.get("Cache-Control"), "no-store")
        self.assertIn("<form", body)
        self.assertIn('action="/analyze"', body)
        self.assertIn("IDSS (mA)", body)
        self.assertIn("VP = VGS(off) (V)", body)
        self.assertIn("VGS (V)", body)
        self.assertIn("VDD (V)", body)
        self.assertIn("RD (kΩ)", body)
        self.assertIn("RS (kΩ)", body)
        self.assertIn("IG ≈ 0", body)
        self.assertNotIn('data-series="transfer-curve"', body)
        self.assertNotIn("Status: SATURATED", body)

    def test_post_analyze_form_renders_solver_results_and_svg_curve(self):
        status, headers, body = request_wsgi(
            "POST",
            "/analyze",
            {
                "idss_ma": "8",
                "vp_v": "-4",
                "vgs_v": "-2",
                "vdd_v": "15",
                "rd_kohm": "2",
                "rs_kohm": "1",
            },
        )

        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "text/html; charset=utf-8")
        self.assertIn("IDQ = 2.000 mA", body)
        self.assertIn("VGSQ = -2.000 V", body)
        self.assertIn("VDSQ = 9.000 V", body)
        self.assertIn("Saturation limit VGSQ - VP = 2.000 V", body)
        self.assertIn("Status: SATURATED", body)
        self.assertNotIn("SATURATION_WARNING", body)
        self.assertIn("VGS = -2.000 V", body)
        self.assertIn("ID = 2.000 mA", body)
        self.assertIn("SHOCKLEY", body)
        self.assertIn("VGS = -ID * RS", body)
        self.assertIn("RS = 1.000 kΩ", body)
        self.assertIn('data-series="transfer-curve"', body)
        self.assertIn('data-series="self-bias-line"', body)
        self.assertIn('data-series="q-point"', body)
        self.assertIn("VGS (V)", body)
        self.assertIn("ID (mA)", body)

    def test_post_analyze_form_low_vdd_renders_saturation_warning(self):
        status, _, body = request_wsgi(
            "POST",
            "/analyze",
            {
                "idss_ma": "8",
                "vp_v": "-4",
                "vdd_v": "6",
                "rd_kohm": "2",
                "rs_kohm": "1",
            },
        )

        self.assertEqual(status, 200)
        self.assertIn("IDQ = 2.000 mA", body)
        self.assertIn("VGSQ = -2.000 V", body)
        self.assertIn("VDSQ = 0.000 V", body)
        self.assertIn("Status: SATURATION_WARNING", body)
        self.assertIn("Saturation condition not met", body)
        self.assertIn("not a valid saturated Q-point", body)
        self.assertNotIn("Status: SATURATED", body)

    def test_post_analyze_form_rejects_invalid_inputs_without_results(self):
        cases = [
            ({"idss_ma": "0"}, r"IDSS \(mA\).*greater than 0.*model scope"),
            ({"vp_v": "4"}, r"VP \(V\).*less than 0.*model scope"),
            ({"vgs_v": "1"}, r"VGS \(V\).*outside.*model scope"),
            ({"vdd_v": "-1"}, r"VDD \(V\).*greater than or equal to 0"),
            ({"rd_kohm": "-1"}, r"RD \(kΩ\).*greater than or equal to 0"),
            ({"rs_kohm": "-1"}, r"RS \(kΩ\).*greater than or equal to 0"),
            ({"idss_ma": "abc"}, r"IDSS \(mA\).*number"),
            ({"idss_ma": "nan"}, r"IDSS \(mA\).*finite"),
            ({"idss_ma": ""}, r"IDSS \(mA\).*required"),
        ]
        base = {
            "idss_ma": "8",
            "vp_v": "-4",
            "vgs_v": "",
            "vdd_v": "15",
            "rd_kohm": "2",
            "rs_kohm": "1",
        }
        for overrides, pattern in cases:
            with self.subTest(overrides=overrides):
                payload = dict(base)
                payload.update(overrides)
                status, headers, body = request_wsgi("POST", "/analyze", payload)

                self.assertEqual(status, 400)
                self.assertEqual(
                    headers["Content-Type"], "text/html; charset=utf-8"
                )
                self.assertRegex(body, pattern)
                self.assertIn("Error", body)
                self.assertNotIn('data-series="transfer-curve"', body)
                self.assertNotIn('data-series="q-point"', body)
                self.assertNotIn("IDQ =", body)

    def test_html_errors_escape_preserved_input_values(self):
        status, _, body = request_wsgi(
            "POST",
            "/analyze",
            {
                "idss_ma": "<script>alert(1)</script>",
                "vp_v": "-4",
                "vdd_v": "15",
                "rd_kohm": "2",
                "rs_kohm": "1",
            },
        )

        self.assertEqual(status, 400)
        self.assertNotIn("<script>alert(1)</script>", body)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", body)

    def test_api_analyze_returns_json_from_solver(self):
        payload = {
            "idss_ma": 8,
            "vp_v": -4,
            "vgs_v": -2,
            "vdd_v": 15,
            "rd_kohm": 2,
            "rs_kohm": 1,
        }
        status, headers, body = request_wsgi(
            "POST", "/api/analyze", payload, "application/json"
        )

        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "application/json; charset=utf-8")
        data = json.loads(body)
        self.assertEqual(data["self_bias"]["status"], SATURATED)
        self.assertAlmostEqual(data["self_bias"]["idq_ma"], 2.0, places=9)
        self.assertAlmostEqual(data["self_bias"]["vgsq_v"], -2.0, places=9)
        self.assertAlmostEqual(data["self_bias"]["vdsq_v"], 9.0, places=9)
        self.assertEqual(data["transfer"]["point_count"], 41)
        self.assertEqual(data["test_point"]["status"], SHOCKLEY)

    def test_api_analyze_rejects_invalid_inputs_with_json_error(self):
        payload = {
            "idss_ma": 8,
            "vp_v": -4,
            "vgs_v": 1,
            "vdd_v": 15,
            "rd_kohm": 2,
            "rs_kohm": 1,
        }
        status, headers, body = request_wsgi(
            "POST", "/api/analyze", payload, "application/json"
        )

        self.assertEqual(status, 400)
        self.assertEqual(headers["Content-Type"], "application/json; charset=utf-8")
        data = json.loads(body)
        self.assertIn("error", data)
        self.assertRegex(data["error"], r"VGS \(V\).*outside.*model scope")
        self.assertNotIn("self_bias", data)

    def test_api_rejects_malformed_json_and_unsupported_content_type(self):
        status, _, body = request_wsgi(
            "POST", "/api/analyze", "{not json", "application/json"
        )
        self.assertEqual(status, 400)
        self.assertIn("valid JSON", json.loads(body)["error"])

        status, _, body = request_wsgi(
            "POST", "/api/analyze", "idss=8", "text/plain"
        )
        self.assertEqual(status, 400)
        self.assertIn("Unsupported Content-Type", json.loads(body)["error"])

    def test_routes_do_not_cache_or_leak_previous_results(self):
        valid_payload = {
            "idss_ma": "8",
            "vp_v": "-4",
            "vdd_v": "15",
            "rd_kohm": "2",
            "rs_kohm": "1",
        }
        first_status, first_headers, first_body = request_wsgi(
            "POST", "/analyze", valid_payload
        )
        second_status, second_headers, second_body = request_wsgi(
            "POST", "/analyze", valid_payload
        )
        self.assertEqual(first_status, 200)
        self.assertEqual(second_status, 200)
        self.assertEqual(first_headers.get("Cache-Control"), "no-store")
        self.assertEqual(second_headers.get("Cache-Control"), "no-store")
        self.assertEqual(first_body, second_body)

        changed_status, _, changed_body = request_wsgi(
            "POST",
            "/analyze",
            {
                "idss_ma": "10",
                "vp_v": "-4",
                "vgs_v": "-2",
                "vdd_v": "15",
                "rd_kohm": "2",
                "rs_kohm": "1",
            },
        )
        self.assertEqual(changed_status, 200)
        self.assertNotEqual(first_body, changed_body)
        self.assertIn("IDSS = 10.000 mA", changed_body)
        self.assertIn("ID = 2.500 mA", changed_body)

        invalid_status, _, invalid_body = request_wsgi(
            "POST",
            "/analyze",
            dict(valid_payload, vp_v="4"),
        )
        self.assertEqual(invalid_status, 400)
        self.assertNotIn("IDQ =", invalid_body)
        self.assertNotIn('data-series="q-point"', invalid_body)

    def test_unknown_routes_and_methods_return_clear_status_codes(self):
        status, _, body = request_wsgi("GET", "/missing")
        self.assertEqual(status, 404)
        self.assertIn("Not found", body)

        status, headers, body = request_wsgi("GET", "/analyze")
        self.assertEqual(status, 405)
        self.assertIn("POST", headers.get("Allow", ""))
        self.assertIn("Method not allowed", body)

        status, headers, body = request_wsgi("GET", "/api/analyze")
        self.assertEqual(status, 405)
        self.assertIn("POST", headers.get("Allow", ""))

        status, _, body = request_wsgi("POST", "/api/unknown", {})
        self.assertEqual(status, 404)

    def test_svg_is_valid_xml_and_drawn_from_solver_data(self):
        result = analyze_lab05(
            idss_ma=8.0,
            vp_v=-4.0,
            vdd_v=15.0,
            rd_kohm=2.0,
            rs_kohm=1.0,
            vgs_v=-2.0,
        )
        _, _, body = request_wsgi(
            "POST",
            "/analyze",
            {
                "idss_ma": "8",
                "vp_v": "-4",
                "vgs_v": "-2",
                "vdd_v": "15",
                "rd_kohm": "2",
                "rs_kohm": "1",
            },
        )
        start = body.index("<svg")
        end = body.index("</svg>") + len("</svg>")
        svg_root = ElementTree.fromstring(body[start:end])

        ns = {"svg": "http://www.w3.org/2000/svg"}
        curve = svg_root.find('.//svg:polyline[@data-series="transfer-curve"]', ns)
        self.assertIsNotNone(curve)
        coordinates = curve.attrib["points"].split()
        self.assertEqual(len(coordinates), len(result["transfer"]["points"]))
        self.assertEqual(len(coordinates), 41)

        q_point = svg_root.find('.//svg:polygon[@data-series="q-point"]', ns)
        self.assertIsNotNone(q_point)
        self.assertIn(SATURATED, q_point.attrib.get("aria-label", ""))

        load_line = svg_root.find(
            './/svg:line[@data-series="self-bias-line"]', ns
        )
        self.assertIsNotNone(load_line)
        self.assertIn("RS = 1.000", load_line.attrib.get("aria-label", ""))

        test_point = svg_root.find('.//svg:circle[@data-series="test-point"]', ns)
        self.assertIsNotNone(test_point)

        self.assertIn("VGS (V)", body)
        self.assertIn("ID (mA)", body)

    def test_live_server_factory_serves_health_and_api_requests(self):
        server = create_server("127.0.0.1", 0, quiet=True)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base_url = f"http://127.0.0.1:{server.server_address[1]}"
            with urllib.request.urlopen(base_url + "/api/health", timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                health = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(health["status"], "ok")
                self.assertEqual(health["lab"], "Lab 05")

            payload = json.dumps(
                {
                    "idss_ma": 8,
                    "vp_v": -4,
                    "vdd_v": 6,
                    "rd_kohm": 2,
                    "rs_kohm": 1,
                }
            ).encode("utf-8")
            request = urllib.request.Request(
                base_url + "/api/analyze",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                data = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(data["self_bias"]["status"], SATURATION_WARNING)
                self.assertAlmostEqual(data["self_bias"]["vdsq_v"], 0.0, places=9)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
