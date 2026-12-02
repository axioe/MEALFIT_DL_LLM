"""검증된 소비기한 모델만 로드하며 정답이 없는 경우 예측을 보류함."""
import hashlib
import json
import math
import threading
from datetime import date
from pathlib import Path

from mealfit_ai.errors import ServiceError

FEATURE_VERSION = 'expiry-features-v1'
STORAGES = ('FRIDGE', 'FREEZER', 'PANTRY')
SOURCES = ('DIRECT', 'RECEIPT', 'BARCODE', 'UNKNOWN')


# 예측 시점에 관측 가능한 특징만 동일한 순서로 구성함.
def features(body, ingredients):
    try:
        stocked = date.fromisoformat(body['stockedOn'])
        as_of = date.fromisoformat(body['asOfDate'])
        opened = date.fromisoformat(body['openedDate']) if body.get('openedDate') else None
        name = body['ingredientName']
        storage = body['storageLocation']
        source = body.get('stockInSource', 'UNKNOWN')
        is_opened = body['isOpened']
        if (name not in ingredients or storage not in STORAGES or source not in SOURCES
                or type(is_opened) is not bool or stocked > as_of
                or (is_opened and (opened is None or not stocked <= opened <= as_of))
                or (not is_opened and opened is not None)):
            raise ValueError('unsupported conditions')
    except (ValueError, KeyError, TypeError) as error:
        raise ServiceError(422, 'EXPIRY_001', '표준 재료·실제 입고일·개봉 상태를 확인해 주세요.') from error
    return ([float(name == item) for item in ingredients]
            + [float(storage == item) for item in STORAGES]
            + [float(source == item) for item in SOURCES]
            + [float(is_opened), (as_of - stocked).days / 365,
               (as_of - opened).days / 365 if opened else 0,
               math.sin(2 * math.pi * stocked.month / 12),
               math.cos(2 * math.pi * stocked.month / 12)])


# 기동 시 검증한 모델을 재사용하고 미검증 모델은 차단함.
class ExpiryPredictor:
    # 기능 설정과 추론 잠금을 보관함.
    def __init__(self, config):
        self.config = config
        self.lock = threading.Lock()
        self.model = None
        self.card = None

    # 외부 평가 승인·해시·특징 버전이 일치하는 모델만 메모리에 로드함.
    def load(self):
        if not self.config.get('EXPIRY_ENABLED'):
            raise ServiceError(503, 'EXPIRY_003', '소비기한 모델이 준비되지 않았습니다. 직접 입력해 주세요.')
        try:
            folder = Path(self.config['EXPIRY_MODEL_DIR'])
            card = json.loads((folder / 'model_card.json').read_text(encoding='utf-8'))
            gates = card['evaluation']
            numeric = [gates[key] for key in ('maeQ50', 'referenceMae', 'lateRateQ20', 'p95Ms')]
            if not all(type(value) in (int, float) and math.isfinite(value) and value >= 0 for value in numeric):
                raise ValueError('invalid evaluation metrics')
            if (card.get('approvedForServing') is not True
                    or card['featureVersion'] != FEATURE_VERSION
                    or gates['independentEvaluation'] is not True
                    or gates.get('allIngredientsEvaluated') is not True
                    or card.get('targetIngredientCount') != len(card['ingredients'])
                    or card.get('ingredientCoverage', {}).get('allIngredientsEvaluated') is not True
                    or gates['maeQ50'] >= gates['referenceMae']
                    or not 0 <= gates['lateRateQ20'] <= .10
                    or not 0 < gates['p95Ms'] <= 200
                    or len(set(card['ingredients'])) != len(card['ingredients'])
                    or not card['ingredients']):
                raise ValueError('activation gate')
            model_path = folder / 'model.ts'
            digest = hashlib.sha256(model_path.read_bytes()).hexdigest()
            expected = self.config.get('EXPIRY_MODEL_SHA256', '')
            if len(expected) != 64 or digest != expected or digest != card['sha256']:
                raise ValueError('model integrity')
            import torch
            self.model = torch.jit.load(str(model_path), map_location='cpu').eval()
            self.card = card
        except (OSError, KeyError, ValueError, TypeError, RuntimeError, ImportError) as error:
            self.model = None
            raise ServiceError(503, 'EXPIRY_003', '검증된 모델을 불러올 수 없습니다. 직접 입력해 주세요.') from error

    # 검증한 입력에서 총 보관 일수의 두 분위수를 반환함.
    def predict(self, body):
        if not isinstance(body, dict):
            raise ServiceError(400, 'EXPIRY_001', 'JSON 객체를 입력해 주세요.')
        if not self.lock.acquire(timeout=.2):
            raise ServiceError(503, 'EXPIRY_003', '예측 처리 중입니다. 직접 입력하거나 다시 시도해 주세요.')
        try:
            if self.model is None:
                self.load()
            vector = features(body, self.card['ingredients'])
            condition = [body['ingredientName'], body['storageLocation'], body['isOpened'], body.get('stockInSource', 'UNKNOWN')]
            if condition not in self.card.get('supportedConditions', []):
                raise ServiceError(422, 'EXPIRY_001', '학습에서 검증하지 않은 보관 조건입니다. 직접 입력해 주세요.')
            import torch
            with torch.inference_mode():
                result = self.model(torch.tensor([vector], dtype=torch.float32))[0].tolist()
            if len(result) != 2 or not all(math.isfinite(x) for x in result) or not 0 <= result[0] <= result[1] <= 3650:
                raise ServiceError(502, 'EXPIRY_005', '소비기한 예측 결과를 확인할 수 없습니다.')
            return dict(predictable=True, q20Days=result[0], q50Days=result[1],
                        modelVersion=self.card['modelVersion'], dataVersion=self.card['dataVersion'],
                        source='MLP_QUANTILE', requiresConfirmation=True,
                        limitations=['식품 안전성을 보증하지 않습니다. 포장 표시와 실제 상태를 확인해 주세요.'])
        finally:
            self.lock.release()
