"""실제 관측 정답 확보 후에만 실행하는 MLP·GBDT 분위수 회귀 학습기."""
import argparse
import hashlib
import json
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare_data import validate, catalog_coverage
from evaluate import evaluate
from mealfit_ai.services.expiry_service import features, FEATURE_VERSION


# 학습 없이 초기화·전방 추론을 검사할 수 있도록 모델을 별도로 구성함.
def build_mlp(width):
    import torch
    # 두 분위수의 순서와 비음수 조건을 구조적으로 보장함.
    class QuantileMlp(torch.nn.Module):
        # 표형 특징을 두 개의 양수 출력으로 연결함.
        def __init__(self, width):
            super().__init__()
            self.layers = torch.nn.Sequential(torch.nn.Linear(width, 64), torch.nn.ReLU(),
                torch.nn.Linear(64, 32), torch.nn.ReLU(), torch.nn.Linear(32, 2), torch.nn.Softplus())

        # q50이 q20보다 작아지지 않도록 증가량을 더함.
        def forward(self, x):
            values = self.layers(x)
            return torch.stack((values[:, 0], values[:, 0]+values[:, 1]), dim=1)

    return QuantileMlp(width)


# 별도 승인된 실제 데이터로만 학습하며 기준표와 관측 정답을 분리함.
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--ingredient-catalog', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--model-version', required=True)
    parser.add_argument('--data-version', required=True)
    parser.add_argument('--epochs', type=int, default=100)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--final-evaluation-approved', action='store_true')
    args = parser.parse_args()
    repository = Path(__file__).resolve().parents[3]
    if args.out.resolve().is_relative_to(repository):
        raise ValueError('데이터·모델·실험 보고서는 저장소 외부 경로에만 저장할 수 있습니다.')
    raw = args.input.read_bytes()
    records = json.loads(raw)
    catalog_bytes = args.ingredient_catalog.read_bytes()
    catalog = json.loads(catalog_bytes)
    vocabulary, splits = validate(records, catalog)
    coverage = catalog_coverage(records, catalog)
    if not args.execute or not args.final_evaluation_approved:
        raise SystemExit('학습 및 독립 평가 승인을 받은 후에만 실행할 수 있습니다.')
    if not 1 <= args.epochs <= 1000:
        raise ValueError('epochs 범위 확인 필요')
    if args.out.exists():
        raise FileExistsError('기존 모델·평가를 덮어쓸 수 없습니다.')
    import numpy as np
    import sklearn
    import torch
    from sklearn.ensemble import GradientBoostingRegressor
    random.seed(42); np.random.seed(42); torch.manual_seed(42)
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)

    # 관측 종료일부터 실제 입고일까지 총 보관 일수를 계산함.
    def arrays(rows):
        from datetime import date
        return (torch.tensor([features(r, vocabulary) for r in rows], dtype=torch.float32),
                torch.tensor([(date.fromisoformat(r['observedEndpointDate'])-
                    date.fromisoformat(r['stockedOn'])).days for r in rows], dtype=torch.float32))

    x, y = arrays(splits['train'])
    vx, vy = arrays(splits['validation'])
    model = build_mlp(x.shape[1])
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-3)
    quantiles = torch.tensor([.2, .5])
    best, patience, best_state, history = float('inf'), 0, None, []
    for epoch in range(args.epochs):
        model.train()
        optimizer.zero_grad()
        error = y[:, None]-model(x)
        loss = torch.maximum(quantiles*error, (quantiles-1)*error).mean()
        if not torch.isfinite(loss):
            raise ValueError('학습 손실이 유한하지 않습니다.')
        loss.backward(); optimizer.step()
        model.eval()
        with torch.inference_mode():
            error = vy[:, None]-model(vx)
            score = torch.maximum(quantiles*error, (quantiles-1)*error).mean().item()
        history.append(dict(epoch=epoch+1, loss=loss.item(), validationPinball=score))
        if score < best:
            best, patience = score, 0
            best_state = {k: v.detach().clone() for k,v in model.state_dict().items()}
        else:
            patience += 1
        if patience >= 10:
            break
    model.load_state_dict(best_state); model.eval()
    gbdt = [GradientBoostingRegressor(loss='quantile', alpha=q, n_estimators=100,
        max_depth=3, random_state=42).fit(x.numpy(), y.numpy()) for q in (.2, .5)]
    reports = {}
    for name in ('mlp', 'gbdt'):
        evaluated = []
        for row in splits['test']:
            vector, target = arrays([row])
            started = time.perf_counter()
            with torch.inference_mode():
                output = model(vector)[0].tolist() if name == 'mlp' else [float(m.predict(vector.numpy())[0]) for m in gbdt]
            elapsed = (time.perf_counter()-started)*1000
            if name == 'gbdt':
                output = sorted(max(0, value) for value in output)
            if not row.get('referenceSourceUrl') or not row.get('referenceMeaning'):
                raise ValueError('동일 조건의 출처 기반 기준표 비교값이 필요합니다.')
            evaluated.append(dict(row, actualDays=target.item(), q20=output[0], q50=output[1],
                referenceDays=float(row['referenceDays']), latencyMs=elapsed))
        reports[name] = evaluate(evaluated, independent=True, target_ingredients=vocabulary)
    args.out.mkdir(parents=True)
    traced = torch.jit.trace(model, torch.zeros((1, x.shape[1])))
    traced.save(str(args.out/'model.ts'))
    import joblib
    joblib.dump(gbdt, args.out/'gbdt.joblib')
    card = dict(modelVersion=args.model_version, dataVersion=args.data_version,
        featureVersion=FEATURE_VERSION, ingredients=vocabulary, approvedForServing=False,
        supportedConditions=sorted({(r['ingredientName'], r['storageLocation'], r['isOpened'], r.get('stockInSource','UNKNOWN'))
                                    for r in splits['train']}),
        sha256=hashlib.sha256((args.out/'model.ts').read_bytes()).hexdigest(),
        inputSha256=hashlib.sha256(raw).hexdigest(),
        targetCatalogSha256=hashlib.sha256(catalog_bytes).hexdigest(),
        targetIngredientCount=len(vocabulary), ingredientCoverage=coverage, evaluation=reports['mlp'], seed=42,
        versions=dict(python=sys.version, torch=torch.__version__, sklearn=sklearn.__version__),
        missingFeatures=['사용자 과거 기한 입력 경향·온도 연속 이력은 현재 관측 자료 미확보'])
    for name, value in (('model_card',card), ('evaluation',reports), ('history',history)):
        (args.out/f'{name}.json').write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')


if __name__ == '__main__':
    main()
