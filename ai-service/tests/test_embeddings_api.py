import json
import unittest
from unittest.mock import Mock, patch

from mealfit_ai import create_app
from mealfit_ai.clients.embedding_client import DIMENSION, EmbeddingClient
from mealfit_ai.errors import ServiceError
from fastapi.testclient import TestClient

URL = '/ai/embeddings'


class FakeEmbedder:
    def __init__(self):
        self.calls = []

    def embed(self, texts):
        self.calls.append(texts)
        return [[1.0] + [0.0] * (DIMENSION - 1) for _ in texts]


class EmbeddingApiTest(unittest.TestCase):
    def app(self, **config):
        with patch('mealfit_ai.load_dotenv'):
            return create_app({'TESTING': True, 'OCR_PREDICTOR': object(), 'RECEIPT_PREDICTOR': object(), **config})

    def test_embeds_texts_in_order_with_model_version(self):
        embedder = FakeEmbedder()
        client = TestClient(self.app(EMBEDDER=embedder, EMBEDDING_MODEL_VERSION='bge-m3@test'), raise_server_exceptions=False)
        result = client.post(URL, json={'texts': [' 두부 된장찌개 ', '달걀말이']})
        self.assertEqual(result.status_code, 200)
        self.assertEqual((result.json()['model'], result.json()['dimension']), ('bge-m3@test', DIMENSION))
        self.assertEqual(len(result.json()['embeddings']), 2)
        self.assertEqual(len(result.json()['embeddings'][0]), DIMENSION)
        self.assertEqual(embedder.calls, [['두부 된장찌개', '달걀말이']])

    def test_rejects_invalid_requests_before_any_model_or_remote_call(self):
        embedder = FakeEmbedder()
        client = TestClient(self.app(EMBEDDER=embedder, RECOGNITION_BASE_URL='http://192.0.2.1:18000'), raise_server_exceptions=False)
        for body in ({}, {'texts': []}, {'texts': 'a'}, {'texts': [1]}, {'texts': ['  ']}, {'texts': ['a'] * 33},
                     {'texts': ['가' * 2001]}, {'texts': ['a'], 'extra': 1}):
            with patch('mealfit_ai.clients.recognition_client.urllib.request.urlopen') as urlopen:
                self.assertEqual(client.post(URL, json=body).status_code, 400, body)
                urlopen.assert_not_called()
        self.assertEqual(client.post(URL, content='x', headers={'Content-Type': 'text/plain'}).status_code, 415)
        self.assertEqual(embedder.calls, [])

    @patch('mealfit_ai.clients.recognition_client.urllib.request.urlopen')
    def test_delegates_to_the_gpu_pc_when_configured(self, urlopen):
        embedder = FakeEmbedder()
        client = TestClient(self.app(EMBEDDER=embedder, RECOGNITION_BASE_URL='http://192.0.2.1:18000'), raise_server_exceptions=False)
        urlopen.return_value.__enter__.return_value.read.return_value = b'{"model":"remote","dimension":1024,"embeddings":[]}'
        result = client.post(URL, json={'texts': ['두부']})
        self.assertEqual(result.json()['model'], 'remote')
        request = urlopen.call_args.args[0]
        self.assertEqual((request.get_method(), request.full_url), ('POST', 'http://192.0.2.1:18000' + URL))
        self.assertEqual(json.loads(request.data), {'texts': ['두부']})
        self.assertEqual(embedder.calls, [])

    @patch('mealfit_ai.clients.recognition_client.urllib.request.urlopen', side_effect=TimeoutError)
    def test_remote_failure_without_a_local_model_answers_503_so_spring_falls_back(self, _urlopen):
        client = TestClient(self.app(RECOGNITION_BASE_URL='http://192.0.2.1:18000'), raise_server_exceptions=False)
        result = client.post(URL, json={'texts': ['두부']})
        self.assertEqual((result.status_code, result.json()['code']), (503, 'EMB_001'))

    def test_no_model_configured_answers_503(self):
        result = TestClient(self.app(), raise_server_exceptions=False).post(URL, json={'texts': ['두부']})
        self.assertEqual((result.status_code, result.json()['code']), (503, 'EMB_001'))


class EmbeddingClientTest(unittest.TestCase):
    def test_returns_vectors_and_checks_dimension(self):
        client = EmbeddingClient('local-model')
        client._model = Mock()
        client._model.encode.return_value = [[0.5] * DIMENSION, [0.25] * DIMENSION]
        vectors = client.embed(['a', 'b'])
        self.assertEqual((len(vectors), len(vectors[0])), (2, DIMENSION))
        client._model.encode.assert_called_once_with(['a', 'b'], normalize_embeddings=True, convert_to_numpy=True)
        client._model.encode.return_value = [[0.5] * 10]
        with self.assertRaises(ServiceError):
            client.embed(['a'])

    def test_missing_library_or_name_is_unavailable(self):
        for name in ('', 'BAAI/bge-m3'):
            with self.assertRaises(ServiceError) as caught:
                EmbeddingClient(name).embed(['a'])
            self.assertEqual((caught.exception.status, caught.exception.code), (503, 'EMB_001'))


if __name__ == '__main__':
    unittest.main()
