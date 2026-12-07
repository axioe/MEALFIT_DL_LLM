"""고정 숫자는 채점기 회귀검사용이며 모델 성능 표본이 아니다."""

import unittest
from datetime import date, timedelta

from ml.evaluate_model_predictions import evaluate


def report(task, *rows):
    return evaluate({"task": task, "dataset_version": "fixture", "model_version": "test",
                     "baseline_version": "test", "training_end": "2026-10-01",
                     "rows": list(rows)})


def series(start, amounts):
    return [{"date": (date.fromisoformat(start) + timedelta(days=i)).isoformat(), "quantity": n}
            for i, n in enumerate(amounts)]


def demand(**changes):
    return {"sample_id": "one", "as_of": "2026-11-14", "unit": "g",
            "history": series("2026-11-01", [4] * 14), "target": series("2026-11-15", [3] * 7),
            "predicted_7d": 21, **changes}


class ModelPredictionEvaluationTest(unittest.TestCase):
    def test_ranking_compares_only_matched_candidates_and_tracks_unlabelled_queries(self):
        row = {"sample_id": "ranking", "as_of": "2026-11-01", "relevance": {"a": 0, "b": 2},
               "baseline_order": ["a", "b"], "model_order": ["b", "a"],
               "constraint_violations": 0, "added_latency_ms": 180}
        scores = report("ranking", row, {**row, "sample_id": "empty", "relevance": {"a": 0, "b": 0}})["metrics"]
        self.assertEqual((scores["model_ndcg_at_5"], scores["unscored_queries"]), (1, 1))
        self.assertTrue(scores["meets_proposed_metrics"])
        self.assertFalse(report("ranking", {**row, "constraint_violations": 1})["metrics"]["meets_proposed_metrics"])
        with self.assertRaises(ValueError):
            report("ranking", {**row, "model_order": ["b", "b"]})

    def test_wape_uses_volume_and_separates_units(self):
        rows = [demand(), demand(sample_id="two", target=series("2026-11-15", [1] * 7),
                                 predicted_7d=14), demand(sample_id="three", unit="mL")]
        result = report("demand", *rows)["metrics"]
        self.assertEqual(result["g"]["model_wape"], 7 / 28)
        self.assertEqual(result["g"]["baseline_wape"], 1)
        self.assertEqual(result["mL"]["model_wape"], 0)

    def test_cold_start_and_no_history_are_counted_outside_model_score(self):
        result = report("demand", demand(history=[], predicted_7d=None),
                        demand(sample_id="two", history=series("2026-11-14", [5])))["metrics"]["g"]
        self.assertEqual((result["samples"], result["cold_start"], result["empty_history"]), (0, 2, 1))
        self.assertAlmostEqual(result["cold_baseline_wape"], 14 / 21)
        self.assertIsNone(result["meets_proposed_metrics"])

    def test_undefined_relative_metrics_are_not_a_pass(self):
        for value in (0, 4):
            result = report("demand", demand(target=series("2026-11-15", [value] * 7)))["metrics"]["g"]
            self.assertIsNone(result["meets_proposed_metrics"])

    def test_date_leakage_duplicates_missing_days_and_nonfinite_values_are_rejected(self):
        for rows in ([], [demand(as_of="2026-10-01")], [demand(), demand()],
                     [demand(predicted_7d=float("nan"))]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                report("demand", *rows)
        for row in (demand(target=[]), demand(history=series("2026-11-10", [1])),
                    demand(predicted_7d=-1)):
            with self.subTest(row=row), self.assertRaises(ValueError):
                report("demand", row)
