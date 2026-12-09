"""OCR 워커 정리(H4)와 보조 재인식 대상 처리(L6), coverage 예측기 주입 회귀 테스트. 실제 OCR 모델은 쓰지 않는다."""
import queue
import time
import unittest
from unittest.mock import Mock

from fastapi.testclient import TestClient
from PIL import Image

from mealfit_ai import create_app
from mealfit_ai.errors import ServiceError
from mealfit_ai.services.label_ocr_service import LabelOcrService
from mealfit_ai.services.receipt_ocr_service import ReceiptOcrService
from mealfit_ai.services.receipt_unit_service import REREAD_LIMIT, ReceiptUnitService


# 닫을 때 예외가 나는 가짜 프로세스 (응답 읽기 스레드가 readline 중인 stdout을 닫는 상황)
def failing_process():
    process = Mock()
    process.poll.return_value = None
    process.stdin.close.side_effect = ValueError('I/O operation on closed file')
    process.stdout.close.side_effect = ValueError('I/O operation on closed file')
    return process


class WorkerCloseTest(unittest.TestCase):
    def test_close_swallows_stream_and_kill_errors(self):
        worker = LabelOcrService({})
        process = failing_process()
        process.kill.side_effect = OSError('already exited')
        worker.process, worker.ready = process, True
        worker.close()
        self.assertIsNone(worker.process)
        self.assertFalse(worker.ready)
        process.stdout.close.assert_called_once()

    def test_dispose_swallows_value_error(self):
        process = failing_process()
        ReceiptUnitService._dispose(process)
        process.stdout.close.assert_called_once()

    # 시간 초과 중 스트림 정리가 실패해도 500(AI_006)이 아닌 504(RECEIPT_003)를 유지함
    def test_receipt_timeout_stays_504_when_close_fails(self):
        worker = LabelOcrService({})
        worker.ready, worker.timeout = True, 8
        worker.process = failing_process()
        worker.responses = Mock()
        worker.responses.get.side_effect = queue.Empty
        auxiliary = ReceiptUnitService({})
        with self.assertRaises(ServiceError) as raised:
            ReceiptOcrService({}, worker, auxiliary).recognize(Image.new('RGB', (450, 60), 'white'))
        self.assertEqual((raised.exception.status, raised.exception.code), (504, 'RECEIPT_003'))
        self.assertFalse(worker.lock.locked())

    # 보조 워커가 준비 중(잠금 보유)이면 닫지 않고, 비어 있으면 잠금 안에서 닫음
    def test_auxiliary_closed_only_under_its_lock(self):
        worker, auxiliary = Mock(), ReceiptUnitService({})
        auxiliary.close = Mock(side_effect=lambda: self.assertTrue(auxiliary.lock.locked()))
        service = ReceiptOcrService({}, worker, auxiliary)
        auxiliary.lock.acquire()
        try:
            service.close()
        finally:
            auxiliary.lock.release()
        worker.close.assert_called_once()
        auxiliary.close.assert_not_called()
        service.close()
        auxiliary.close.assert_called_once()
        self.assertFalse(auxiliary.lock.locked())


class AuxiliaryTargetTest(unittest.TestCase):
    def auxiliary(self):
        service = ReceiptUnitService(dict(OCR_AUX_ENABLED=True, OCR_AUX_REC_MODEL_DIR='configured'))
        service.ready = True
        service.process = Mock()
        service.process.poll.return_value = None
        service.responses = Mock()
        return service

    # 큰 영역 하나 때문에 나머지 대상을 버리지 않고, 결과는 실제로 보낸 대상과 짝지음
    def test_oversized_target_is_skipped_not_all(self):
        service = self.auxiliary()
        service.responses.get.return_value = dict(status='SUCCESS', results=[dict(text='감자600g', confidence=.96)])
        targets = [dict(itemIndex=0, box=(0, 0, 400, 300), quantity='500'),
                   dict(itemIndex=1, box=(0, 0, 400, 50), quantity='600')]
        result = service.suggest(Image.new('RGB', (450, 400), 'white'), targets, time.perf_counter()+8)
        self.assertEqual(result['status'], 'SUCCESS')
        self.assertEqual(result['regions'], 1)
        self.assertEqual([(c['itemIndex'], c['quantity']) for c in result['candidates']], [(1, '600')])

    def test_all_targets_out_of_range_skips_without_writing(self):
        service = self.auxiliary()
        targets = [dict(itemIndex=0, box=(500, 0, 600, 50), quantity='500')]
        result = service.suggest(Image.new('RGB', (450, 60), 'white'), targets, time.perf_counter()+8)
        self.assertEqual((result['status'], result['regions']), ('SKIPPED', 0))
        service.process.stdin.write.assert_not_called()

    # 시간 초과 때 보고하는 영역 수는 실제로 보낸 개수 (최대 REREAD_LIMIT)
    def test_timeout_reports_sent_regions(self):
        service = self.auxiliary()
        service.responses.get.side_effect = queue.Empty
        service.close = Mock()
        targets = [dict(itemIndex=i, box=(0, 0, 100, 40), quantity='500') for i in range(REREAD_LIMIT + 2)]
        result = service.suggest(Image.new('RGB', (450, 60), 'white'), targets, time.perf_counter()+8)
        self.assertEqual((result['status'], result['regions']), ('TIMEOUT', REREAD_LIMIT))


class ExpiryCoverageTest(unittest.TestCase):
    # coverage도 predict와 같이 설정으로 주입한 예측기를 씀
    def test_coverage_uses_configured_predictor(self):
        predictor = Mock()
        predictor.coverage.return_value = {'targetCount': 1}
        client = TestClient(create_app({'TESTING': True, 'OCR_PREDICTOR': Mock(), 'RECEIPT_PREDICTOR': Mock(),
                                        'EXPIRY_PREDICTOR': predictor}), raise_server_exceptions=False)
        response = client.get('/ai/expiry/coverage')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'targetCount': 1})
        predictor.coverage.assert_called_once()


if __name__ == '__main__':
    unittest.main()
