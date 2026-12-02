"""전체 재인식(OCR_AUX_FULL_ENABLED) 회귀 테스트: 영역 선택, 시간 예산, 실패 시 v3 유지, 기본 꺼짐."""
import queue
import time
import unittest
from unittest.mock import Mock

from PIL import Image

from mealfit_ai.services.receipt_ocr_service import ReceiptOcrService
from mealfit_ai.services.receipt_unit_service import ReceiptUnitService, full_reread_regions


def frag(text, x, y, score=.98, width=None, height=18):
    width = width or max(14, len(text) * 9)
    return dict(text=text, confidence=score, box=[[x, y], [x + width, y], [x + width, y + height], [x, y + height]])


# 순번·바코드가 있는 두 줄 표 영수증. v3가 상품명 규격을 깨뜨려 읽은 상태
HEADER = [frag('상품명', 85, 112), frag('단가', 518, 111), frag('수량', 630, 111), frag('금액', 691, 112)]
V3_LINES = HEADER + [
    frag('국산양파15<9', 86, 148), frag('2001000000005', 27, 178), frag('4980', 517, 178, 1), frag('1', 628, 178, 1), frag('4980', 691, 178, 1),
    frag('서울우유1나', 86, 305), frag('2001000000029', 26, 333), frag('2800', 517, 333, 1), frag('2', 628, 333, .99), frag('5600', 691, 333, .99),
]
# v5가 같은 영역을 정상 표기로 읽었다고 가정한 결과 (영역 순서대로)
V5_TEXT = {'국산양파15<9': '국산양파1.5kg', '서울우유1나': '서울우유1L', '상품명': '상품명', '단가': '단가', '수량': '수량', '금액': '금액',
           '2001000000005': '2001000000005', '2001000000029': '2001000000029'}


def full_service(budget=4, enabled=True, full=True):
    service = ReceiptUnitService(dict(OCR_AUX_ENABLED=enabled, OCR_AUX_REC_MODEL_DIR='configured', OCR_AUX_FULL_ENABLED=full,
                                      OCR_AUX_FULL_BUDGET_SECONDS=budget))
    service.ready = True
    service.process = Mock()
    service.process.poll.return_value = None
    service.responses = queue.Queue()
    return service


def reply_with(service, lines, mapping=V5_TEXT, score=.97):
    """보조 워커에 보낸 영역 순서대로 v5 응답을 돌려주도록 stdin 쓰기를 가로챔."""
    order = full_reread_regions(lines)
    sent = {'count': 0}

    def write(_payload):
        chunk = order[sent['count']:sent['count'] + 8]
        sent['count'] += len(chunk)
        service.responses.put(dict(status='SUCCESS', results=[dict(text=mapping.get(lines[i]['text'], lines[i]['text']), confidence=score)
                                                              for i in chunk]))
    service.process.stdin.write.side_effect = write
    return sent


class FullRereadRegionTest(unittest.TestCase):
    def test_skips_confident_numbers_and_reads_hangul_first(self):
        lines = [frag('4980', 517, 10, .99), frag('2001000000005', 27, 40, .97), frag('7', 600, 70, .4), frag('국산양파15<9', 86, 100)]
        picked = full_reread_regions(lines)
        # 높은 점수 숫자(가격·바코드)는 건너뛰고, 낮은 점수 숫자와 상품명은 다시 읽음. 한글이 먼저
        self.assertEqual(picked, [3, 2])

    def test_ignores_invalid_and_oversized_regions(self):
        lines = [None, dict(text='감자', confidence=.9), frag('감자', 0, 0, float('nan')), frag('', 0, 0),
                 frag('감자', 0, 0, .9, width=1300), frag('감자', 0, 0, .9, height=320), frag('감자', 0, 0, .9, width=4, height=4)]
        self.assertEqual(full_reread_regions(lines), [])
        self.assertEqual(full_reread_regions('bad'), [])


class ReceiptUnitFullRereadTest(unittest.TestCase):
    def test_disabled_by_default_and_requires_aux(self):
        self.assertFalse(ReceiptUnitService(dict(OCR_AUX_ENABLED=True, OCR_AUX_REC_MODEL_DIR='x')).full_enabled)
        self.assertFalse(ReceiptUnitService(dict(OCR_AUX_ENABLED=False, OCR_AUX_REC_MODEL_DIR='x', OCR_AUX_FULL_ENABLED=True)).full_enabled)
        self.assertTrue(ReceiptUnitService(dict(OCR_AUX_ENABLED=True, OCR_AUX_REC_MODEL_DIR='x', OCR_AUX_FULL_ENABLED=True)).full_enabled)
        for raw, expected in [('2', 2.0), ('100', 6.0), ('0', .5), ('bad', 4.0), ('nan', 4.0)]:
            service = ReceiptUnitService(dict(OCR_AUX_ENABLED=True, OCR_AUX_REC_MODEL_DIR='x', OCR_AUX_FULL_ENABLED=True,
                                              OCR_AUX_FULL_BUDGET_SECONDS=raw))
            self.assertEqual(service.full_budget, expected, raw)
        off = full_service(full=False)
        self.assertEqual(off.reread_lines(Image.new('RGB', (800, 400)), V3_LINES, time.perf_counter() + 5)['status'], 'DISABLED')
        off.process.stdin.write.assert_not_called()

    def test_replaces_text_and_keeps_boxes(self):
        service = full_service()
        reply_with(service, V3_LINES)
        result = service.reread_lines(Image.new('RGB', (800, 400), 'white'), V3_LINES, time.perf_counter() + 5)
        self.assertEqual(result['status'], 'SUCCESS')
        texts = [line['text'] for line in result['lines']]
        self.assertIn('국산양파1.5kg', texts)
        self.assertIn('서울우유1L', texts)
        self.assertEqual([line['box'] for line in result['lines']], [line['box'] for line in V3_LINES])
        # 원래 줄 목록은 바꾸지 않음
        self.assertIn('국산양파15<9', [line['text'] for line in V3_LINES])

    def test_low_score_reading_is_not_used(self):
        service = full_service()
        reply_with(service, V3_LINES, score=.3)
        result = service.reread_lines(Image.new('RGB', (800, 400)), V3_LINES, time.perf_counter() + 5)
        self.assertEqual(result['read'], 0)
        self.assertEqual(result['lines'], V3_LINES)

    def test_deadline_skips_or_stops_partially(self):
        service = full_service()
        self.assertEqual(service.reread_lines(Image.new('RGB', (800, 400)), V3_LINES, time.perf_counter() + .2)['status'], 'SKIPPED')
        service.process.stdin.write.assert_not_called()
        # 첫 묶음 처리 후 남은 시간이 부족하면 거기까지만 사용함
        many = HEADER + [frag(f'상품{i}이름', 86, 150 + 30 * i) for i in range(12)]
        service = full_service()
        order = full_reread_regions(many)

        def slow_write(_payload):
            time.sleep(.25)
            service.responses.put(dict(status='SUCCESS', results=[dict(text='읽음', confidence=.9)] * 8))
        service.process.stdin.write.side_effect = slow_write
        result = service.reread_lines(Image.new('RGB', (800, 600)), many, time.perf_counter() + .8)
        self.assertEqual(result['status'], 'PARTIAL')
        self.assertEqual(result['read'], 8)
        self.assertGreater(len(order), 8)

    def test_timeout_and_errors_close_only_aux_worker(self):
        service = full_service()
        service.responses = Mock()
        service.responses.get.side_effect = queue.Empty
        service.close = Mock()
        result = service.reread_lines(Image.new('RGB', (800, 400)), V3_LINES, time.perf_counter() + 5)
        self.assertEqual(result['status'], 'TIMEOUT')
        self.assertEqual(result['lines'], V3_LINES)
        service.close.assert_called_once()
        service = full_service()
        service.responses = Mock()
        service.responses.get.return_value = dict(status='ERROR')
        service.close = Mock()
        self.assertEqual(service.reread_lines(Image.new('RGB', (800, 400)), V3_LINES, time.perf_counter() + 5)['status'], 'ERROR')
        service.close.assert_called_once()


class ReceiptOcrFullRereadTest(unittest.TestCase):
    def worker(self, lines=V3_LINES):
        worker = Mock(ready=True)
        worker.timeout = 8
        worker.lock.acquire.return_value = True
        worker.process.poll.return_value = None
        worker.responses.get.return_value = dict(status='SUCCESS', lines=lines)
        return worker

    def test_full_reread_result_is_reparsed(self):
        auxiliary = Mock(enabled=True, full_enabled=True, full_budget=4)
        replaced = [dict(line, text=V5_TEXT.get(line['text'], line['text'])) for line in V3_LINES]
        auxiliary.reread_lines.return_value = dict(status='SUCCESS', lines=replaced, regions=8, read=8, elapsedMs=300)
        result = ReceiptOcrService({}, self.worker(), auxiliary).recognize(Image.new('RGB', (800, 400), 'white'))
        items = {item['productName']: item for item in result['items']}
        self.assertEqual((items['국산양파']['quantity'], items['국산양파']['unit']), ('1.5', 'kg'))
        self.assertEqual((items['서울우유']['quantity'], items['서울우유']['unit']), ('2', 'L'))
        # 전체 재인식이 적용되면 부분 재인식은 하지 않음
        auxiliary.suggest.assert_not_called()

    def test_partial_reread_adds_warning(self):
        auxiliary = Mock(enabled=True, full_enabled=True, full_budget=4)
        replaced = [dict(line, text=V5_TEXT.get(line['text'], line['text'])) for line in V3_LINES]
        auxiliary.reread_lines.return_value = dict(status='PARTIAL', lines=replaced, regions=8, read=5, elapsedMs=900)
        result = ReceiptOcrService({}, self.worker(), auxiliary).recognize(Image.new('RGB', (800, 400), 'white'))
        self.assertTrue(any('일부 글자만 다시 읽었습니다' in warning for warning in result['warnings']))

    def test_failure_or_worse_result_keeps_v3_path(self):
        auxiliary = Mock(enabled=True, full_enabled=True, full_budget=4)
        auxiliary.suggest.return_value = dict(status='SUCCESS', candidates=[], regions=0, elapsedMs=0)
        auxiliary.reread_lines.return_value = dict(status='ERROR', lines=V3_LINES, regions=8, read=0, elapsedMs=0)
        result = ReceiptOcrService({}, self.worker(), auxiliary).recognize(Image.new('RGB', (800, 400), 'white'))
        self.assertIn('국산양파15<9', [item['productName'] for item in result['items']])
        auxiliary.suggest.assert_called_once()
        # v5 글자로 품목이 하나도 안 나오면 v3 결과를 유지함
        auxiliary = Mock(enabled=True, full_enabled=True, full_budget=4)
        auxiliary.suggest.return_value = dict(status='SUCCESS', candidates=[], regions=0, elapsedMs=0)
        garbage = [dict(line, text='###') for line in V3_LINES]
        auxiliary.reread_lines.return_value = dict(status='SUCCESS', lines=garbage, regions=8, read=8, elapsedMs=0)
        result = ReceiptOcrService({}, self.worker(), auxiliary).recognize(Image.new('RGB', (800, 400), 'white'))
        self.assertEqual(len(result['items']), 2)
        # 예외가 나도 v3 결과는 그대로 반환함
        auxiliary = Mock(enabled=True, full_enabled=True, full_budget=4)
        auxiliary.suggest.return_value = dict(status='SUCCESS', candidates=[], regions=0, elapsedMs=0)
        auxiliary.reread_lines.side_effect = RuntimeError('의도적 오류')
        result = ReceiptOcrService({}, self.worker(), auxiliary).recognize(Image.new('RGB', (800, 400), 'white'))
        self.assertEqual(result['status'], 'SUCCESS')

    def test_full_mode_off_uses_existing_path_only(self):
        auxiliary = Mock(enabled=True)  # full_enabled 속성이 True가 아니면 꺼진 것으로 봄
        auxiliary.suggest.return_value = dict(status='SUCCESS', candidates=[], regions=0, elapsedMs=0)
        ReceiptOcrService({}, self.worker(), auxiliary).recognize(Image.new('RGB', (800, 400), 'white'))
        auxiliary.reread_lines.assert_not_called()
        auxiliary.suggest.assert_called_once()


if __name__ == '__main__':
    unittest.main()
