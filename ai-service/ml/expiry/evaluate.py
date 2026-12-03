"""q20·q50·기준표·GBDT를 동일한 관측 정답으로 비교함."""
import math
from collections import defaultdict


# 분위수 손실·중앙값 오차·보수적 제안의 늦은 비율을 구분함.
def metrics(rows):
    if not rows:
        raise ValueError('독립 평가 정답이 없음')
    for row in rows:
        if (not all(math.isfinite(row[k]) for k in ('actualDays', 'q20', 'q50', 'referenceDays', 'latencyMs'))
                or not 0 <= row['q20'] <= row['q50'] or row['actualDays'] < 0 or row['latencyMs'] < 0):
            raise ValueError('잘못된 예측·정답')
    count = len(rows)
    ordered = sorted(r['latencyMs'] for r in rows)
    result = dict(count=count,
                  maeQ50=sum(abs(r['q50']-r['actualDays']) for r in rows)/count,
                  referenceMae=sum(abs(r['referenceDays']-r['actualDays']) for r in rows)/count,
                  lateRateQ20=sum(r['q20'] > r['actualDays'] for r in rows)/count,
                  p95Ms=ordered[math.ceil(count*.95)-1])
    for quantile, field in ((.2, 'q20'), (.5, 'q50')):
        result[f'pinball{int(quantile*100)}'] = sum(max(quantile*(r['actualDays']-r[field]),
            (quantile-1)*(r['actualDays']-r[field])) for r in rows)/count
    return result


# 재료·보관·출처별 결과와 모델 활성화 전 필수 통과 여부를 보고함.
def evaluate(rows, independent=False, target_ingredients=None):
    result = metrics(rows)
    result['independentEvaluation'] = independent is True
    result['activationEligible'] = (independent is True and result['maeQ50'] < result['referenceMae']
                                   and result['lateRateQ20'] <= .10 and result['p95Ms'] <= 200)
    targets = set(target_ingredients) if target_ingredients is not None else {r['ingredientName'] for r in rows}
    observed = {r['ingredientName'] for r in rows}
    result['allIngredientsEvaluated'] = bool(targets) and targets == observed
    result['missingIngredients'] = sorted(targets-observed)
    result['unexpectedIngredients'] = sorted(observed-targets)
    result['activationEligible'] = result['activationEligible'] and result['allIngredientsEvaluated']
    result['groups'] = {}
    for field in ('ingredientName', 'storageLocation', 'sourceGroup'):
        groups = defaultdict(list)
        for row in rows:
            groups[row[field]].append(row)
        result['groups'][field] = {key: metrics(values) for key, values in groups.items()}
    return result
