import math
import unittest

from app.db import ACTIVITIES
from app.services.calculation_audit import build_cpm_audit, build_pert_audit
from app.services.cpm import analyze_cpm
from app.services.graph_validation import GraphValidationError, topological_order
from app.services.network import network_layout
from app.services.pert import activity_estimate, analyze_pert, normal_cdf
from app.services.simulation import compare_results, effective_activities
from app.services.visualization import normal_distribution_chart
from app.units import (
    activity_finish_date, activity_start_date, default_target_duration,
    project_finish_date, project_target_duration,
)


def example_activities():
    return [
        {
            "id": code,
            "activity_code": code,
            "name": name,
            "predecessors": predecessors,
            "cpm_duration": cpm,
            "optimistic_a": a,
            "most_likely_m": m,
            "pessimistic_b": b,
            "sort_order": order,
        }
        for order, (code, name, predecessors, cpm, a, m, b) in enumerate(ACTIVITIES, 1)
    ]


class GraphAndCpmTests(unittest.TestCase):
    def test_forward_backward_pass_and_baseline_slack(self):
        result = analyze_cpm(example_activities())
        self.assertEqual(result["duration"], 30)
        expected = {
            "A": (0, 2, 0, 2, 0), "B": (2, 4, 3, 5, 1),
            "C": (2, 4, 2, 4, 0), "D": (2, 3, 8, 9, 6),
            "E": (4, 7, 4, 7, 0), "F": (4, 6, 5, 7, 1),
            "G": (7, 9, 7, 9, 0), "H": (9, 12, 9, 12, 0),
            "I": (9, 12, 9, 12, 0), "J": (12, 14, 12, 14, 0),
            "K": (14, 19, 14, 19, 0), "L": (14, 17, 16, 19, 2),
            "M": (19, 23, 19, 23, 0), "N": (17, 20, 19, 22, 2),
            "O": (23, 25, 23, 25, 0), "P": (20, 23, 22, 25, 2),
            "Q": (25, 27, 25, 27, 0), "R": (27, 29, 27, 29, 0),
            "S": (29, 30, 29, 30, 0),
        }
        for code, timing in expected.items():
            self.assertEqual(
                tuple(result["timings"][code][key] for key in ("es", "ef", "ls", "lf", "slack")),
                timing, code,
            )

    def test_all_critical_paths(self):
        result = analyze_cpm(example_activities())
        self.assertEqual(
            result["critical_paths"],
            [
                ["A", "C", "E", "G", "H", "J", "K", "M", "O", "Q", "R", "S"],
                ["A", "C", "E", "G", "I", "J", "K", "M", "O", "Q", "R", "S"],
            ],
        )

    def test_critical_path_durations_match_project_duration(self):
        result = analyze_cpm(example_activities())
        details = result["critical_path_details"]
        self.assertEqual(
            [detail["activities"] for detail in details], result["critical_paths"]
        )
        self.assertTrue(details)
        for detail in details:
            self.assertAlmostEqual(detail["duration"], result["duration"])
            self.assertTrue(detail["matches_project"])
        self.assertTrue(result["all_paths_match_project"])

    def test_cpm_audit_builds_predecessor_and_slack_substitutions(self):
        activities = example_activities()
        result = analyze_cpm(activities)
        audit = {row["code"]: row for row in build_cpm_audit(activities, result)}
        self.assertEqual(
            audit["G"]["forward_es_formula"],
            "ES(G) = max(EF(E)=7, EF(F)=6) = 7",
        )
        self.assertEqual(
            audit["K"]["backward_lf_formula"],
            "LF(K) = min(LS(M)=19, LS(P)=22) = 19",
        )
        self.assertEqual(audit["B"]["slack_formula"], "Slack(B) = LS(B) - ES(B) = 3 - 2 = 1")
        self.assertTrue(audit["H"]["critical"])
        self.assertFalse(audit["L"]["critical"])

    def test_multiple_predecessors_and_terminal_activities(self):
        activities = [
            {"id": "a", "predecessors": [], "cpm_duration": 2},
            {"id": "b", "predecessors": [], "cpm_duration": 5},
            {"id": "c", "predecessors": ["a", "b"], "cpm_duration": 1},
            {"id": "d", "predecessors": [], "cpm_duration": 3},
        ]
        result = analyze_cpm(activities)
        self.assertEqual(result["duration"], 6)
        self.assertEqual(result["timings"]["c"]["es"], 5)
        self.assertEqual(result["timings"]["d"]["lf"], 6)
        self.assertEqual(result["terminals"], ["c", "d"])

    def test_multiple_critical_paths_and_zero_duration(self):
        activities = [
            {"id": "start", "predecessors": [], "cpm_duration": 1},
            {"id": "left", "predecessors": ["start"], "cpm_duration": 2},
            {"id": "right", "predecessors": ["start"], "cpm_duration": 2},
            {"id": "end", "predecessors": ["left", "right"], "cpm_duration": 0},
        ]
        result = analyze_cpm(activities)
        self.assertEqual(result["duration"], 3)
        self.assertEqual(len(result["critical_paths"]), 2)
        for detail in result["critical_path_details"]:
            self.assertEqual(detail["duration"], 3)
            self.assertTrue(detail["matches_project"])
        self.assertTrue(result["all_paths_match_project"])

    def test_invalid_predecessor_self_dependency_and_cycle(self):
        with self.assertRaisesRegex(GraphValidationError, "tidak ditemukan"):
            topological_order([{"id": "A", "predecessors": ["Z"]}])
        with self.assertRaisesRegex(GraphValidationError, "dirinya sendiri"):
            topological_order([{"id": "A", "predecessors": ["A"]}])
        with self.assertRaisesRegex(GraphValidationError, "siklus"):
            topological_order([
                {"id": "A", "predecessors": ["B"]},
                {"id": "B", "predecessors": ["A"]},
            ])


class PertTests(unittest.TestCase):
    def test_activity_estimate(self):
        estimate = activity_estimate(1, 2, 3)
        self.assertAlmostEqual(estimate["te"], 2)
        self.assertAlmostEqual(estimate["variance"], 1 / 9)
        self.assertAlmostEqual(estimate["sd"], 1 / 3)

    def test_baseline_pert_and_probability(self):
        cpm = analyze_cpm(example_activities())
        pert = analyze_pert(example_activities(), cpm, 34)
        self.assertEqual(len(pert["paths"]), 2)
        self.assertAlmostEqual(pert["paths"][0]["te"], 31.3333333333, places=8)
        self.assertAlmostEqual(pert["paths"][0]["variance"], 2.6666666667, places=8)
        self.assertAlmostEqual(pert["paths"][0]["sd"], 1.6329931619, places=8)
        self.assertAlmostEqual(pert["chosen"]["z"], 1.6329931619, places=8)
        self.assertAlmostEqual(pert["chosen"]["probability"], 0.9488, delta=0.0002)
        self.assertTrue(pert["multiple_critical_paths"])

    def test_pert_audit_exposes_substitutions_and_path_probability(self):
        activities = example_activities()
        cpm = analyze_cpm(activities)
        audit = build_pert_audit(activities, cpm, target=34)
        row_a = next(row for row in audit["activity_rows"] if row["code"] == "A")
        self.assertEqual(row_a["te_formula"], "TE(A) = (1 + 4×2 + 3) / 6 = 2")
        self.assertEqual(row_a["variance_formula"], "Var(A) = ((3 - 1) / 6)² = 0.111111")
        self.assertEqual(len(audit["paths"]), 2)
        self.assertAlmostEqual(audit["selected"]["te"], 31.3333333333, places=8)
        self.assertAlmostEqual(audit["selected"]["variance"], 2.6666666667, places=8)
        self.assertAlmostEqual(audit["selected"]["z"], 1.6329931619, places=8)
        self.assertAlmostEqual(audit["selected"]["probability"], 0.9488, delta=0.0002)

    def test_pert_validation_and_zero_sd_probability(self):
        with self.assertRaises(ValueError):
            activity_estimate(3, 2, 4)
        self.assertEqual(normal_cdf(-10), 0.0)
        activities = [
            {"id": "A", "activity_code": "A", "predecessors": [], "cpm_duration": 2,
             "optimistic_a": 2, "most_likely_m": 2, "pessimistic_b": 2}
        ]
        result = analyze_cpm(activities)
        self.assertEqual(analyze_pert(activities, result, target=2)["chosen"]["probability"], 1)
        self.assertEqual(analyze_pert(activities, result, target=1)["chosen"]["probability"], 0)

    def test_normal_curve_uses_selected_path_target_and_backend_probability(self):
        activities = example_activities()
        cpm = analyze_cpm(activities)
        chosen = analyze_pert(activities, cpm, target=34)["chosen"]
        chart = normal_distribution_chart(chosen)
        self.assertTrue(chart["available"])
        self.assertAlmostEqual(chart["target_z"], 1.6329931619, places=8)
        self.assertAlmostEqual(chart["probability"], chosen["probability"], places=12)
        self.assertIn("M ", chart["curve_path"])
        self.assertIn(" Z", chart["area_path"])
        self.assertTrue(chart["marker_in_range"])

    def test_normal_curve_handles_zero_sd_without_inventing_distribution(self):
        chart = normal_distribution_chart({
            "te": 4, "sd": 0, "target": 4, "z": None, "probability": 1,
        })
        self.assertFalse(chart["available"])
        self.assertTrue(chart["point_mass"])


class SimulationTests(unittest.TestCase):
    def test_scenario_does_not_mutate_baseline(self):
        baseline = example_activities()
        before = [dict(item) for item in baseline]
        overrides = {
            str(next(a for a in baseline if a["id"] == "K")["id"]): {
                "cpm_duration_override": 8,
            }
        }
        changed = effective_activities(baseline, overrides)
        self.assertEqual(baseline, before)
        self.assertEqual(next(a for a in changed if a["id"] == "K")["cpm_duration"], 8)

    def test_three_reference_scenarios(self):
        cases = [("L", 5, 30), ("K", 8, 33), ("M", 2, 28)]
        for code, duration, expected in cases:
            with self.subTest(code=code):
                activities = example_activities()
                next(a for a in activities if a["id"] == code)["cpm_duration"] = duration
                result = analyze_cpm(activities)
                self.assertEqual(result["duration"], expected)
                if code == "L":
                    self.assertIn("L", result["critical_activities"])
        # M=2 makes both O and P branches critical downstream of both H and I,
        # so all four valid source-to-terminal critical paths must be returned.
        activities = example_activities()
        next(a for a in activities if a["id"] == "M")["cpm_duration"] = 2
        result = analyze_cpm(activities)
        self.assertEqual(len(result["critical_paths"]), 4)

    def test_comparison_delta_and_criticality(self):
        base_activities = example_activities()
        baseline = analyze_cpm(base_activities)
        next(a for a in base_activities if a["id"] == "L")["cpm_duration"] = 5
        scenario = analyze_cpm(base_activities)
        comparison = compare_results(baseline, scenario)
        self.assertEqual(comparison["duration_delta"], 0)
        self.assertIn("L", comparison["became_critical"])
        self.assertGreaterEqual(comparison["critical_count_delta"], 1)
        self.assertIn("L", comparison["became_critical"])


class PertExpectedTimePathTests(unittest.TestCase):
    def test_pert_critical_path_is_recomputed_from_expected_time(self):
        activities = [
            {"id": "A", "activity_code": "A", "name": "A", "predecessors": [], "cpm_duration": 1,
             "optimistic_a": 1, "most_likely_m": 1, "pessimistic_b": 1},
            {"id": "B", "activity_code": "B", "name": "B", "predecessors": ["A"], "cpm_duration": 5,
             "optimistic_a": 5, "most_likely_m": 5, "pessimistic_b": 5},
            {"id": "C", "activity_code": "C", "name": "C", "predecessors": ["A"], "cpm_duration": 2,
             "optimistic_a": 2, "most_likely_m": 8, "pessimistic_b": 14},
            {"id": "D", "activity_code": "D", "name": "D", "predecessors": ["B", "C"], "cpm_duration": 1,
             "optimistic_a": 1, "most_likely_m": 1, "pessimistic_b": 1},
        ]
        cpm = analyze_cpm(activities)
        self.assertEqual(cpm["critical_paths"], [["A", "B", "D"]])
        pert = analyze_pert(activities, cpm, target=10)
        self.assertEqual([path["activities"] for path in pert["cpm_paths"]], [["A", "B", "D"]])
        self.assertEqual([path["activities"] for path in pert["paths"]], [["A", "C", "D"]])
        self.assertFalse(pert["critical_paths_match"])
        self.assertAlmostEqual(pert["project_te"], 10)
        self.assertIn(["A", "B", "D"], pert["cpm_only_paths"])
        self.assertIn(["A", "C", "D"], pert["pert_only_paths"])

    def test_scenario_path_change_is_reported(self):
        activities = example_activities()
        baseline = analyze_cpm(activities)
        next(a for a in activities if a["id"] == "M")["cpm_duration"] = 2
        scenario = analyze_cpm(activities)
        comparison = compare_results(baseline, scenario)
        self.assertTrue(comparison["critical_paths_changed"])
        self.assertTrue(comparison["critical_paths_added"])
        self.assertEqual(len(scenario["critical_paths"]), 4)


class NetworkLayoutTests(unittest.TestCase):
    def _layout(self):
        activities = example_activities()
        cpm = analyze_cpm(activities)
        return network_layout(activities, cpm), cpm

    def test_horizontal_layout_orders_levels_left_to_right(self):
        layout, cpm = self._layout()
        activities = example_activities()
        by_id = {a["id"]: a for a in activities}
        self.assertEqual(len(layout["nodes"]), len(activities))
        self.assertGreater(layout["node_radius"], 0)
        self.assertEqual([n["id"] for n in layout["nodes"]], cpm["order"])

        levels = {}
        for code in cpm["order"]:
            levels[code] = max((levels[p] + 1 for p in by_id[code]["predecessors"]),
                               default=0)
        x_by_level = {}
        for node in layout["nodes"]:
            x_by_level.setdefault(levels[node["id"]], set()).add(round(node["x"], 3))
        for level, values in x_by_level.items():
            self.assertEqual(len(values), 1, f"kolom level {level} tidak sejajar")
        xs = [next(iter(x_by_level[level])) for level in sorted(x_by_level)]
        self.assertEqual(xs, sorted(xs))
        self.assertEqual(len(set(xs)), len(xs))

        for edge in layout["edges"]:
            self.assertGreater(edge["x2"], edge["x1"])

        node_r = layout["node_radius"]
        for index, first in enumerate(layout["nodes"]):
            for second in layout["nodes"][index + 1:]:
                distance = math.hypot(first["x"] - second["x"],
                                      first["y"] - second["y"])
                self.assertGreaterEqual(
                    distance, 2 * node_r,
                    f"{first['id']} dan {second['id']} bertumpuk",
                )

    def test_edges_are_clipped_outside_node_circles(self):
        layout, cpm = self._layout()
        total_deps = sum(len(a["predecessors"]) for a in example_activities())
        self.assertEqual(len(layout["edges"]), total_deps)
        node_r = layout["node_radius"]
        for edge in layout["edges"]:
            for px, py in ((edge["x1"], edge["y1"]), (edge["x2"], edge["y2"])):
                for node in layout["nodes"]:
                    distance = math.hypot(px - node["x"], py - node["y"])
                    self.assertGreater(
                        distance, node_r,
                        f"ujung panah masuk simpul {node['id']}",
                    )


class ProjectUnitTests(unittest.TestCase):
    def test_target_duration_uses_inclusive_working_days(self):
        days = {
            "start_date": "2026-01-01", "target_date": "2026-01-15",
            "time_unit": "hari", "duration_basis": "hari_kerja",
        }
        # 1-15 January 2026 contains 11 Monday-Friday dates, inclusive.
        self.assertEqual(project_target_duration(days), 11)
        self.assertEqual(project_target_duration({**days, "time_unit": "minggu"}), 2.2)
        self.assertEqual(project_target_duration({**days, "time_unit": "hari kerja simulasi"}), 11)
        self.assertEqual(project_target_duration({
            **days, "duration_basis": "hari_kalender",
        }), 15)
        self.assertIsNone(project_target_duration({
            "start_date": "2026-01-15", "target_date": "2026-01-01", "time_unit": "hari",
        }))

    def test_default_target_is_not_invented(self):
        self.assertIsNone(default_target_duration({
            "start_date": "", "target_date": "", "time_unit": "minggu",
        }))
        self.assertIsNone(default_target_duration({
            "start_date": "", "target_date": "", "time_unit": "hari",
        }))

    def test_compare_results_handles_different_activity_sets(self):
        base = [
            {"id": "A", "cpm_duration": 2, "predecessors": [], "sort_order": 1},
            {"id": "B", "cpm_duration": 3, "predecessors": ["A"], "sort_order": 2},
        ]
        scenario = [
            {"id": "A", "cpm_duration": 2, "predecessors": [], "sort_order": 1},
        ]
        comparison = compare_results(analyze_cpm(base), analyze_cpm(scenario))
        self.assertTrue(comparison["activity_sets_differ"])
        self.assertEqual(comparison["missing_in_scenario"], ["B"])
        self.assertEqual([row["id"] for row in comparison["activities"]], ["A"])

    def test_project_5_golden_working_day_window(self):
        project = {
            "start_date": "2026-12-02",
            "target_date": "2027-01-26",
            "time_unit": "hari",
            "duration_basis": "hari_kerja",
        }
        self.assertEqual(project_target_duration(project), 40)
        self.assertEqual(str(project_finish_date(project, 37)), "2027-01-21")
        self.assertEqual(str(activity_start_date(project, 0)), "2026-12-02")
        self.assertEqual(str(activity_finish_date(project, 3)), "2026-12-04")
        self.assertEqual(str(activity_start_date(project, 37)), "2027-01-22")
        self.assertEqual(project_target_duration({
            **project, "target_date": "2027-01-11",
        }), 29)
        self.assertEqual(project_target_duration({
            **project, "duration_basis": "hari_kalender",
        }), 56)


if __name__ == "__main__":
    unittest.main()
