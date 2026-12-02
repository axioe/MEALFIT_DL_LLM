"""관측 정답만 허용하는 소비기한 표형 데이터 검증기."""
import argparse
import hashlib
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from mealfit_ai.services.expiry_service import features


# DB 전체 표준 목록에서 이름·ID의 중복과 누락을 검사함.
def catalog_names(catalog):
    try:
        rows = catalog['standards']
        names = [row['name'] for row in rows]
        ids = [row['id'] for row in rows]
        if (catalog['scope'] != 'ALL_DATABASE_STANDARDS'
                or catalog['standardCount'] != len(rows) or not rows
                or len(set(names)) != len(names) or len(set(ids)) != len(ids)
                or any(type(value) is not int or value <= 0 for value in ids)
                or any(not isinstance(name, str) or not name.strip() for name in names)):
            raise ValueError('표준 목록 형식 오류')
        return names
    except (KeyError, TypeError) as error:
        raise ValueError('DB 전체 표준 목록이 필요합니다.') from error


# 전체 대상 재료의 분할별 실제 관측 건수를 보고함.
def catalog_coverage(records, catalog):
    names = catalog_names(catalog)
    counts = {name: {split: 0 for split in ('train', 'validation', 'test')} for name in names}
    for row in records:
        name, split = row.get('ingredientName'), row.get('split')
        if name not in counts or split not in counts[name]:
            raise ValueError('표준표 밖 재료 또는 잘못된 분할입니다.')
        counts[name][split] += 1
    missing = {split: [name for name in names if counts[name][split] == 0]
               for split in ('train', 'validation', 'test')}
    return dict(targetCount=len(names), counts=counts, missing=missing,
                allIngredientsEvaluated=not any(missing.values()))


# 검증 가능한 관측 종료일과 사용자·실물 그룹을 기준으로 누수를 차단함.
def validate(records, catalog=None):
    if not records:
        raise ValueError('관측 정답 데이터가 없습니다. 사용자 입력 기한·폐기일·기준표로 정답을 만들 수 없습니다.')
    vocabulary = (catalog_names(catalog) if catalog is not None else
                  sorted({r['ingredientName'] for r in records if r.get('split') == 'train'}))
    groups = {}
    splits = {name: [] for name in ('train', 'validation', 'test')}
    identities = set()
    endpoint_types = set()
    for index, row in enumerate(records):
        try:
            if row['labelType'] != 'OBSERVED_ENDPOINT' or row['censored'] is not False:
                raise ValueError('실제 관측한 비검열 정답만 사용 가능')
            if row['endpointType'] not in ('QUALITY_OBSERVED', 'SAFETY_OBSERVED'):
                raise ValueError('관측 종료점 의미 필요')
            endpoint_types.add(row['endpointType'])
            if row['id'] in identities:
                raise ValueError('중복 관측 ID')
            identities.add(row['id'])
            if not row['sourceUrl'] or not row['license'] or not row['measurementProtocol']:
                raise ValueError('출처·이용 조건·관측 방법 누락')
            split = row['split']
            features(row, vocabulary)
            stocked = date.fromisoformat(row['stockedOn'])
            endpoint = date.fromisoformat(row['observedEndpointDate'])
            if endpoint < date.fromisoformat(row['asOfDate']) or stocked > endpoint:
                raise ValueError('예측 시점 이후 관측일 필요')
            for field in ('userGroup', 'physicalGroup', 'sessionGroup'):
                key = (field, row[field])
                if not row[field] or (key in groups and groups[key] != split):
                    raise ValueError(f'{field} 분할 누수 또는 누락')
                groups[key] = split
            splits[split].append(row)
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f'관측 {index + 1}: {error}') from error
    if len(endpoint_types) != 1:
        raise ValueError('품질 변화와 식품 안전 종료점을 한 정답으로 혼합할 수 없음')
    if not all(splits.values()):
        raise ValueError('학습·검증·독립 평가 분할이 모두 필요함')
    for previous, later in (('train', 'validation'), ('validation', 'test')):
        if max(r['observedEndpointDate'] for r in splits[previous]) >= min(r['asOfDate'] for r in splits[later]):
            raise ValueError('시간 누수: 이전 분할 정답은 다음 분할 예측 전에 관측되어야 함')
    if catalog is not None:
        coverage = catalog_coverage(records, catalog)
        if not coverage['allIngredientsEvaluated']:
            missing = {split: len(names) for split, names in coverage['missing'].items()}
            raise ValueError(f'전체 재료 데이터 부족: 분할별 미확보 재료 수 {missing}')
    return vocabulary, splits


# 원본을 보존하며 검증 보고서만 새 경로에 기록함.
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--ingredient-catalog', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    repository = Path(__file__).resolve().parents[3]
    if args.out.resolve().is_relative_to(repository):
        raise ValueError('데이터·모델·실험 보고서는 저장소 외부 경로에만 저장할 수 있습니다.')
    raw = args.input.read_bytes()
    catalog = json.loads(args.ingredient_catalog.read_text(encoding='utf-8'))
    vocabulary, splits = validate(json.loads(raw), catalog)
    report = dict(schemaVersion='mealfit-expiry-observations/v1', inputSha256=hashlib.sha256(raw).hexdigest(),
                  catalogSha256=hashlib.sha256(args.ingredient_catalog.read_bytes()).hexdigest(),
                  ingredients=vocabulary, counts={k: len(v) for k, v in splits.items()},
                  labelMeaning='총 보관일수; 사용자 입력 기한·폐기일은 부패 정답으로 사용하지 않음')
    with args.out.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)


if __name__ == '__main__':
    main()
