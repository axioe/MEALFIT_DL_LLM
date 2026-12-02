"""소비량·레시피 순위 모델을 같은 홀드아웃의 규칙 기준선과 비교한다."""

import argparse
import json
import math
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from statistics import mean


def number(value):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError("수량·일수·지연은 0 이상의 유한수여야 합니다")
    return value


def day(value):
    return date.fromisoformat(value)


def p95(values):
    return sorted(values)[math.ceil(len(values) * 0.95) - 1]


def daily_values(records, first_date, length):
    if len(records) != length:
        raise ValueError("일별 기록 수가 평가 구간과 다릅니다")
    values = []
    for offset, record in enumerate(records):
        if day(record["date"]) != first_date + timedelta(days=offset):
            raise ValueError("일별 관측에 누락·중복·순서 오류가 있습니다")
        values.append(number(record["quantity"]))
    return values


def demand_metrics(rows):
    totals = defaultdict(lambda: {"samples": 0, "cold_start": 0, "empty_history": 0,
                                  "cold_observed": 0, "cold_baseline_abs_error": 0,
                                  "observed": 0, "baseline_abs_error": 0,
                                  "model_abs_error": 0})
    for row in rows:
        cutoff = day(row["as_of"])
        unit = row["unit"]
        if not isinstance(unit, str) or not unit.strip():
            raise ValueError("표준 단위가 필요합니다")
        group = totals[unit]
        observed = sum(daily_values(row["target"], cutoff + timedelta(days=1), 7))
        history = row["history"]
        values = daily_values(history, cutoff - timedelta(days=len(history)-1), len(history))
        if len(values) < 14:
            group["cold_start"] += 1
            if values:
                group["cold_observed"] += observed
                group["cold_baseline_abs_error"] += abs(mean(values) * 7 - observed)
            else:
                group["empty_history"] += 1
            continue
        baseline = mean(values[-14:]) * 7
        prediction = number(row["predicted_7d"])
        group["samples"] += 1
        group["observed"] += observed
        group["baseline_abs_error"] += abs(baseline - observed)
        group["model_abs_error"] += abs(prediction - observed)
    for group in totals.values():
        actual, baseline = group["observed"], group["baseline_abs_error"]
        model = group["model_abs_error"]
        group["baseline_wape"] = baseline / actual if actual else None
        group["model_wape"] = model / actual if actual else None
        group["cold_baseline_wape"] = (group["cold_baseline_abs_error"] / group["cold_observed"]
                                       if group["cold_observed"] else None)
        improvement = (baseline - model) / baseline if actual and baseline else None
        group["relative_improvement"] = improvement
        group["meets_proposed_metrics"] = improvement >= 0.10 if improvement is not None else None
    return dict(totals)


def dcg_at_five(grades):
    return sum((math.exp2(grade) - 1) / math.log2(rank + 2)
               for rank, grade in enumerate(grades[:5]))


def ranking_metrics(rows):
    baseline_scores, model_scores, latencies = [], [], []
    violations = 0
    for row in rows:
        labels = row["relevance"]
        if not isinstance(labels, dict) or not labels:
            raise ValueError("요청별 평가 후보와 관련도 라벨이 필요합니다")
        baseline, model = row["baseline_order"], row["model_order"]
        if any(not isinstance(order, list) or len(order) != len(labels) or set(order) != set(labels)
               for order in (baseline, model)):
            raise ValueError("모델과 기준선은 동일한 후보를 한 번씩 정렬해야 합니다")
        count = row["constraint_violations"]
        if type(count) is not int or count < 0:
            raise ValueError("제약 위반 수는 0 이상의 정수여야 합니다")
        violations += count
        latencies.append(number(row["added_latency_ms"]))
        ideal = dcg_at_five(sorted((number(g) for g in labels.values()), reverse=True))
        if ideal > 0:
            baseline_scores.append(dcg_at_five([labels[key] for key in baseline]) / ideal)
            model_scores.append(dcg_at_five([labels[key] for key in model]) / ideal)
    baseline = mean(baseline_scores) if baseline_scores else None
    model = mean(model_scores) if model_scores else None
    improvement = (model - baseline) / baseline if baseline else None
    latency = p95(latencies)
    meets_metrics = None
    if improvement is not None:
        meets_metrics = (improvement >= 0.05 or math.isclose(improvement, 0.05)) and violations == 0 and latency <= 200
    return {"scored_queries": len(model_scores), "unscored_queries": len(rows) - len(model_scores),
            "baseline_ndcg_at_5": baseline, "model_ndcg_at_5": model,
            "relative_improvement": improvement, "constraint_violations": violations,
            "added_p95_ms": latency, "meets_proposed_metrics": meets_metrics}


def evaluate(data):
    for field in ("dataset_version", "model_version", "baseline_version"):
        if not isinstance(data[field], str) or not data[field].strip():
            raise ValueError(f"{field} 값이 필요합니다")
    end = day(data["training_end"])
    rows = data["rows"]
    if not isinstance(rows, list) or not rows:
        raise ValueError("평가 가능한 홀드아웃 표본이 없습니다")
    ids = set()
    for row in rows:
        if day(row["as_of"]) <= end:
            raise ValueError("평가 기준일은 학습 종료일 이후여야 합니다")
        key = row["sample_id"]
        if not isinstance(key, str) or not key.strip() or key in ids:
            raise ValueError("표본 식별자는 비어 있지 않고 유일해야 합니다")
        ids.add(key)
    if data["task"] == "demand":
        metrics = demand_metrics(rows)
    elif data["task"] == "ranking":
        metrics = ranking_metrics(rows)
    else:
        raise ValueError("task는 demand 또는 ranking이어야 합니다")
    report = {k: data[k] for k in ("task", "dataset_version", "model_version",
                                    "baseline_version", "training_end")}
    return {**report, "total_samples": len(rows), "metrics": metrics}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    try:
        result = evaluate(json.loads(args.input.read_text(encoding="utf-8-sig")))
    except (OSError, ValueError, KeyError, TypeError, OverflowError) as exc:
        parser.exit(2, f"평가 입력 오류: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
