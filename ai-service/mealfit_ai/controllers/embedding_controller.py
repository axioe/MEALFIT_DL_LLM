import logging
import time

from fastapi import APIRouter, Depends, Request

from mealfit_ai.clients.embedding_client import DIMENSION, EmbeddingClient
from mealfit_ai.clients.recognition_client import delegate_json
from mealfit_ai.controllers.json_response import json_response
from mealfit_ai.controllers.request_body import json_body, read_json_body
from mealfit_ai.schemas.embedding import validate_embedding_request

embedding_router = APIRouter()
logger = logging.getLogger('mealfit_ai')


def embedder(state):
    client = state.config.get('EMBEDDER')
    if client is None:
        with state.extensions['embedding_lock']:
            client = state.extensions.get('embedding_client')
            if client is None:
                client = EmbeddingClient(state.config.get('EMBEDDING_MODEL', ''), state.config.get('EMBEDDING_DEVICE', ''))
                state.extensions['embedding_client'] = client
    return client


@embedding_router.post('/ai/embeddings')
def embeddings(request: Request, body: bytes = Depends(json_body)):
    """문장 목록을 bge-m3 벡터로 바꾼다. Spring이 레시피 색인·질의 임베딩에 쓴다 (AI 서비스는 DB에 접근하지 않는다)."""
    state = request.app.state
    texts = validate_embedding_request(read_json_body(body))
    remote = delegate_json(state.config, '/ai/embeddings', {'texts': texts})
    if remote is not None:
        result, status = remote
        return json_response(result, status)
    started = time.perf_counter()
    vectors = embedder(state).embed(texts)
    logger.info('embeddings count=%d ms=%d model=%s', len(texts),
                round((time.perf_counter() - started) * 1000), state.config['EMBEDDING_MODEL_VERSION'])
    return json_response({'model': state.config['EMBEDDING_MODEL_VERSION'], 'dimension': DIMENSION,
                          'embeddings': vectors})
