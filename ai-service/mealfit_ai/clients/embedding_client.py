"""bge-m3 임베딩 모델 호출 (RAG 2단계, LLM-02).

모델은 임베딩 요청이 처음 올 때 한 번만 읽는다. 외부 임베딩 API는 쓰지 않고, 모델은 이 서버(팀 GPU PC)에서 직접 실행한다.
운영 EC2의 ai-service에는 모델·torch가 없으므로 RECOGNITION_BASE_URL 위임이 실패하면 503(EMB_001)로 답하고,
Spring이 1단계(재료 겹침) 또는 참고 자료 없는 생성으로 대체한다.
"""
import threading

from mealfit_ai.errors import ServiceError

DIMENSION = 1024
UNAVAILABLE = ('EMB_001', '임베딩 모델을 사용할 수 없습니다.')


class EmbeddingClient:
    def __init__(self, model_name, device=''):
        self.model_name = (model_name or '').strip()
        self.device = (device or '').strip() or None
        self._model = None
        self._lock = threading.Lock()

    def _load(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    try:
                        from sentence_transformers import SentenceTransformer
                    except ImportError:
                        raise ServiceError(503, *UNAVAILABLE) from None
                    if not self.model_name:
                        raise ServiceError(503, *UNAVAILABLE)
                    try:
                        self._model = SentenceTransformer(self.model_name, device=self.device)
                    except Exception:  # 모델 파일 없음·메모리 부족 등
                        raise ServiceError(503, *UNAVAILABLE) from None
        return self._model

    def embed(self, texts):
        """정규화된(길이 1) 1024차원 벡터 목록을 입력 순서대로 돌려준다."""
        model = self._load()
        try:
            vectors = model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)
        except Exception:
            raise ServiceError(503, *UNAVAILABLE) from None
        result = [[float(value) for value in vector] for vector in vectors]
        if len(result) != len(texts) or any(len(vector) != DIMENSION for vector in result):
            raise ServiceError(503, *UNAVAILABLE)
        return result
