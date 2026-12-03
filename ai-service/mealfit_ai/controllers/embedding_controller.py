import time

from flask import Blueprint, current_app, jsonify

from mealfit_ai.clients.embedding_client import DIMENSION, EmbeddingClient
from mealfit_ai.clients.recognition_client import delegate_json
from mealfit_ai.controllers.request_body import read_json_body
from mealfit_ai.schemas.embedding import validate_embedding_request

embedding_bp = Blueprint('embedding', __name__)


def embedder():
    client = current_app.config.get('EMBEDDER')
    if client is None:
        with current_app.extensions['embedding_lock']:
            client = current_app.extensions.get('embedding_client')
            if client is None:
                client = EmbeddingClient(current_app.config.get('EMBEDDING_MODEL', ''),
                                         current_app.config.get('EMBEDDING_DEVICE', ''))
                current_app.extensions['embedding_client'] = client
    return client


@embedding_bp.post('/ai/embeddings')
def embeddings():
    """문장 목록을 bge-m3 벡터로 바꾼다. Spring이 레시피 색인·질의 임베딩에 쓴다 (AI 서비스는 DB에 접근하지 않는다)."""
    texts = validate_embedding_request(read_json_body())
    remote = delegate_json(current_app.config, '/ai/embeddings', {'texts': texts})
    if remote is not None:
        result, status = remote
        return jsonify(result), status
    started = time.perf_counter()
    vectors = embedder().embed(texts)
    current_app.logger.info('embeddings count=%d ms=%d model=%s', len(texts),
                            round((time.perf_counter() - started) * 1000), current_app.config['EMBEDDING_MODEL_VERSION'])
    return jsonify(model=current_app.config['EMBEDDING_MODEL_VERSION'], dimension=DIMENSION, embeddings=vectors)
