"""임베딩 요청 검증 (POST /ai/embeddings)."""
from mealfit_ai.errors import ServiceError

MAX_TEXTS = 32
MAX_TEXT_LENGTH = 2000


def _invalid(message, field):
    raise ServiceError(400, 'AI_001', message, field)


def validate_embedding_request(body):
    """{"texts": ["...", ...]} 만 받는다. 글자 수·개수 한도를 넘으면 400이다."""
    if not isinstance(body, dict) or set(body) != {'texts'}:
        _invalid('요청 필드를 확인해 주세요.', 'body')
    texts = body['texts']
    if not isinstance(texts, list) or not 1 <= len(texts) <= MAX_TEXTS:
        _invalid(f'texts는 1~{MAX_TEXTS}개의 문자열 배열이어야 합니다.', 'texts')
    cleaned = []
    for index, text in enumerate(texts):
        if not isinstance(text, str) or not text.strip() or len(text.strip()) > MAX_TEXT_LENGTH:
            _invalid(f'각 문장은 1~{MAX_TEXT_LENGTH}자의 문자열이어야 합니다.', f'texts[{index}]')
        cleaned.append(text.strip())
    return cleaned
