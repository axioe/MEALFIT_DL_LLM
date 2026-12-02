"""단일 식재료 사진의 후보만 반환하며 재고는 변경하지 않음."""
import hashlib
import io
import pickle
import threading
import warnings
from pathlib import Path, PurePosixPath

from mealfit_ai.errors import ServiceError

MAX_IMAGE_BYTES = 10 * 1024**2
TOP_K = 3
BASE_CLASS_COUNT = 51
# 51번부터 이 순서로만 추가함(51~55: 과일 5종, 56~60: DB 재료 기준표 중 학습 사진을 확보한 재료).
EXPANDED_CLASSES = ('apple', 'pear', 'banana', 'strawberry', 'mandarin',
                    'blueberry', 'walnut', 'lentil', 'lemon', 'bread')


class CompatibleUnpickler(pickle.Unpickler):
    # Python 3.13 경로 메타데이터를 현재 플랫폼과 독립적으로 복원함.
    def find_class(self, module, name):
        if module in ('pathlib', 'pathlib._local') and name == 'PosixPath':
            return PurePosixPath
        return super().find_class(module, name)


class CompatiblePickle:
    Unpickler = CompatibleUnpickler
    load = pickle.load
    loads = pickle.loads


# 파일 내용과 이미지 크기를 검사하고 EXIF 방향을 반영한 RGB 픽셀만 반환함.
def read_image(data):
    from PIL import Image, ImageOps, UnidentifiedImageError

    if not data or len(data) > MAX_IMAGE_BYTES:
        raise ServiceError(400, 'VISION_001', '10MB 이하의 JPEG·PNG 이미지 한 장을 입력해 주세요.', 'image')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as image:
                if image.format not in {'JPEG', 'PNG'} or image.width * image.height > 16_000_000:
                    raise ValueError('지원하지 않는 이미지임')
                image.verify()
            with Image.open(io.BytesIO(data)) as image:
                result = ImageOps.exif_transpose(image).convert('RGB')
                result.thumbnail((1024, 1024))
                result.info.clear()
                return result
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError,
            Image.DecompressionBombWarning):
        raise ServiceError(400, 'VISION_001', '정상적인 JPEG·PNG 이미지를 입력해 주세요.', 'image') from None


# 51개 서비스 모델 또는 확장 순서를 지킨 모델의 인덱스를 검사하고 클래스명을 반환함.
def class_names(mapping):
    if (not isinstance(mapping, dict)
            or not BASE_CLASS_COUNT <= len(mapping) <= BASE_CLASS_COUNT + len(EXPANDED_CLASSES)):
        raise ValueError('클래스 수 오류')
    if sorted(mapping.values()) != list(range(len(mapping))):
        raise ValueError('클래스 인덱스 오류')
    extra = len(mapping) - BASE_CLASS_COUNT
    if any(mapping.get(name) != index
           for index, name in enumerate(EXPANDED_CLASSES[:extra], BASE_CLASS_COUNT)):
        raise ValueError('확장 클래스 순서 오류')
    return [name for name, _ in sorted(mapping.items(), key=lambda row: row[1])]


# 좌우 반전 TTA를 켜면 원본과 반전 이미지를 함께 추론함. 원본 이미지는 바꾸지 않음.
def tta_views(image, enabled):
    if not enabled:
        return [image]
    from PIL import ImageOps
    return [image, ImageOps.mirror(image)]


# 평균 확률에서 Top-K 후보를 확률 내림차순으로 만듦.
def top_candidates(probabilities, names, k=TOP_K):
    if len(probabilities) != len(names) or len(names) < k:
        raise ValueError('예측 출력 오류')
    ranked = sorted(range(len(names)), key=lambda index: (-probabilities[index], index))[:k]
    return [{'className': names[index], 'confidence': float(probabilities[index])} for index in ranked]


def _flag(value):
    return str(value).strip().lower() in {'1', 'true', 'yes', 'on'}


class IngredientClassifier:
    # 앱별 모델 캐시와 초기 로딩 잠금을 준비함.
    def __init__(self, config):
        self.path = config.get('VISION_MODEL_PATH', '')
        self.sha256 = config.get('VISION_MODEL_SHA256', '')
        self.version = config.get('VISION_MODEL_VERSION', 'efficientnet-b0-stage3-epoch19')
        # 검증 전까지 기본은 끔. 켜면 CPU 추론 시간이 약 2배가 됨.
        self.tta = _flag(config.get('VISION_TTA', 'false'))
        self.model = None
        self.lock = threading.Lock()

    # 신뢰한 해시의 로컬 가중치만 읽고 모델을 한 번 로딩함.
    def load(self):
        if self.model is not None:
            return
        with self.lock:
            if self.model is not None:
                return
            try:
                import torch
                import timm

                path = Path(self.path)
                if not self.sha256 or not path.is_file():
                    raise ValueError('모델 설정이 없음')
                raw = path.read_bytes()
                if hashlib.sha256(raw).hexdigest() != self.sha256:
                    raise ValueError('모델 무결성 검사 실패')
                # 자체 학습·해시 검증을 마친 체크포인트만 호환 로더로 읽음.
                state = torch.load(io.BytesIO(raw), map_location='cpu', weights_only=False,
                                   pickle_module=CompatiblePickle)
                names = class_names(state['class_indices']['efficientnet_imagefolder'])
                # 학습·평가(ml/train.py, ml/evaluate.py)와 같은 timm 평가 변환을 사용함.
                model = timm.create_model('efficientnet_b0.ra_in1k', pretrained=False, num_classes=len(names))
                model.load_state_dict(state['model'], strict=True)
                model.eval()
                transform = timm.data.create_transform(**timm.data.resolve_model_data_config(model), is_training=False)
                self.names = names
                self.transform = transform
                self.model = model
            except Exception:
                raise ServiceError(503, 'VISION_002', '이미지 인식 모델을 사용할 수 없습니다.') from None

    # 추론 모드로 Top-3 확률을 계산하고 원본 이미지는 저장하지 않음.
    def predict(self, image):
        self.load()
        try:
            import torch

            views = tta_views(image, self.tta)
            with torch.inference_mode():
                logits = self.model(torch.stack([self.transform(view) for view in views]))
                if tuple(logits.shape) != (len(views), len(self.names)) or not torch.isfinite(logits).all():
                    raise ValueError('예측 출력 오류')
                probabilities = logits.softmax(1).mean(0).tolist()
            return {'modelVersion': self.version, 'candidates': top_candidates(probabilities, self.names)}
        except Exception:
            raise ServiceError(500, 'VISION_003', '이미지 인식에 실패했습니다. 다시 시도해 주세요.') from None
