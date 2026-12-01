"""순번·바코드가 있는 두 줄 표 영수증(합성 가상마트 B)의 행 연결 회귀 테스트."""
import unittest

from mealfit_ai.services.receipt_parser import parse_receipt, table_numbers
from mealfit_ai.services.receipt_unit_service import apply_reread, reread_weight, unit_targets


def frag(text, x, y, score=.98, width=None, height=18):
    width = width or max(12, len(text)*9)
    return dict(text=text, confidence=score, box=[[x, y], [x+width, y], [x+width, y+height], [x, y+height]])


# 실제 OCR 좌표를 줄인 합성 영수증: 이름 행(순번 + 상품명) 다음 줄에 바코드·단가·수량·금액이 옴
HEADER = [frag('상품명', 85, 112), frag('단가', 518, 111), frag('수량', 630, 111), frag('금액', 691, 112)]


def item_rows(y, index, name, numbers, noise=(), noise_row=()):
    rows = [frag(index, 15, y, .8, 42), frag(name, 86, y-2)]
    rows += [frag(text, x, y+28, score, 14) for text, x, score in noise]
    rows += [frag(text, x, y+16, score, 14) for text, x, score in noise_row]
    rows += [frag(text, x, y+28, score) for text, x, score in numbers]
    return rows


class TwoLineTableReceiptTest(unittest.TestCase):
    def setUp(self):
        self.lines = HEADER + [
            *item_rows(150, '00p', '국산양파15<9', [('2001000000005', 27, .98), ('4980', 517, 1), ('1', 628, 1), ('4980', 691, 1)]),
            # 순번 오인식(00BP)·바코드 막대 잡음·수량 칸 오인식(및, 0.13)
            *item_rows(305, '00BP', '서울우유1나', [('2001000000029', 26, .95), ('2800', 517, 1), ('및', 628, .13), ('5600', 691, .93)],
                       noise=[('|', 237, .96), ('1', 253, .58)]),
            *item_rows(458, '005P', '계란10구', [('2001000000043', 25, .99), ('3200', 517, 1), ('띤', 628, .43), ('6400', 691, .87)],
                       noise=[('|', 237, .96)]),
            # 이름 행과 숫자 행 사이의 독립된 잡음 행
            *item_rows(845, '이10p', '사과3개', [('20010000000g8', 27, .9), ('5000', 517, 1), ('1', 628, 1), ('5000', 691, 1)],
                       noise_row=[('|', 237, .95), ('1', 255, .36)]),
            *item_rows(920, '0110', '참치캔1509', [('2001000000704', 26, .94), ('2400', 516, .98), ('1', 628, 1), ('2400', 691, .91)]),
            *item_rows(1232, '0150', '두부3009', [('2001000000142', 26, .99), ('2000', 517, 1), ('1', 628, 1), ('2000', 691, 1)]),
            frag('합계68740', 27, 1321),
        ]

    def items(self):
        return {item['productName']: item for item in parse_receipt(self.lines)['items']}

    def test_row_index_is_removed_and_names_survive(self):
        items = self.items()
        self.assertEqual(set(items), {'국산양파15<9', '서울우유1나', '계란', '사과', '참치캔1509', '두부3009'})
        self.assertEqual(items['서울우유1나']['ingredientName'], '우유')
        self.assertEqual(items['참치캔1509']['ingredientName'], '')

    def test_purchase_quantity_from_unit_price_times_count(self):
        items = self.items()
        # 수량 칸을 못 읽어도 단가×2=금액이 정확할 때만 2로 연결함
        self.assertEqual(items['서울우유1나']['purchaseQuantity'], '2')
        self.assertEqual((items['계란']['quantity'], items['계란']['unit'], items['계란']['quantityStatus']), ('20', '개', 'PROPOSED'))
        self.assertEqual((items['사과']['quantity'], items['사과']['unit']), ('3', '개'))

    def test_misread_units_are_not_guessed(self):
        items = self.items()
        for name in ('국산양파15<9', '서울우유1나', '참치캔1509', '두부3009'):
            self.assertIsNone(items[name]['quantity'], name)
            self.assertEqual(items[name]['quantityStatus'], 'UNCERTAIN')

    def test_unit_target_uses_next_row_prices(self):
        result = parse_receipt(self.lines)
        targets = unit_targets(self.lines, result['items'])
        names = [result['items'][target['itemIndex']]['productName'] for target in targets]
        # 깨진 규격(15<9, 1나)과 g→9 오인식(3009, 1509)을 모두 보조 재인식 대상으로 삼음
        self.assertEqual(names, ['국산양파15<9', '서울우유1나', '참치캔1509', '두부3009'])
        # 사전에 있는 식재료의 g→9 꼴만 기존 확인 후보 수량을 함께 가짐
        self.assertEqual([target.get('quantity') for target in targets], [None, None, None, '300'])

    def test_table_numbers_rejects_inconsistent_or_unbarcoded_rows(self):
        def frags(*texts):
            return [dict(text=text, score=score) for text, score in texts]
        self.assertEqual(table_numbers(frags(('2001000000005', .9), ('4980', 1), ('1', 1), ('4980', 1))), (1, '4980'))
        # 읽은 수량과 금액이 맞지 않으면 추정하지 않음
        self.assertIsNone(table_numbers(frags(('2001000000005', .9), ('900', 1), ('4', .9), ('2700', 1))))
        # 바코드가 없거나 단가를 낮은 신뢰도로 읽었으면 사용하지 않음
        self.assertIsNone(table_numbers(frags(('4980', 1), ('1', 1), ('4980', 1))))
        self.assertIsNone(table_numbers(frags(('2001000000005', .9), ('2800', .3), ('및', .1), ('5600', 1))))
        # 나누어떨어지지 않으면 수량을 만들지 않음
        self.assertIsNone(table_numbers(frags(('2001000000005', .9), ('3000', 1), ('및', .1), ('5600', 1))))

    def test_reread_fixes_broken_units_and_multiplies_purchase(self):
        result = parse_receipt(self.lines)
        targets = {result['items'][t['itemIndex']]['productName']: t for t in unit_targets(self.lines, result['items'])}
        reads = {'국산양파15<9': '국산양파1.5kg', '서울우유1나': '서울우유1L', '참치캔1509': '참치캔150g', '두부3009': '두부300g'}
        for name, text in reads.items():
            target = targets[name]
            item = result['items'][target['itemIndex']]
            self.assertTrue(apply_reread(item, reread_weight(target, text, .98)), name)
            self.assertEqual(item['quantitySource'], 'V5_REREAD')
            self.assertEqual(item['quantityStatus'], 'PROPOSED')
        items = {item['productName']: item for item in result['items']}
        self.assertEqual((items['국산양파']['quantity'], items['국산양파']['unit']), ('1.5', 'kg'))
        # 서울우유 1L × 구매 2 = 2L
        self.assertEqual((items['서울우유']['quantity'], items['서울우유']['unit'], items['서울우유']['ingredientName']), ('2', 'L', '우유'))
        self.assertEqual((items['참치캔']['quantity'], items['참치캔']['unit']), ('150', 'g'))
        self.assertEqual((items['두부']['quantity'], items['두부']['unit']), ('300', 'g'))

    def test_unit_dropped_milk_is_reread(self):
        # v3가 1L의 L을 놓쳐 서울우유1로 읽은 경우도 보조 재인식 대상이 되고, 1L × 구매 2 = 2L
        lines = HEADER + item_rows(305, '003P', '서울우유1', [('2001000000029', 26, .95), ('2800', 517, 1), ('2', 628, .99), ('5600', 691, .93)])
        result = parse_receipt(lines)
        targets = unit_targets(lines, result['items'])
        self.assertEqual(len(targets), 1)
        item = result['items'][targets[0]['itemIndex']]
        self.assertIsNone(item['quantity'])
        self.assertTrue(apply_reread(item, reread_weight(targets[0], '서울우유1L', .99)))
        self.assertEqual((item['productName'], item['quantity'], item['unit']), ('서울우유', '2', 'L'))

    def test_reread_rejects_disagreement_low_score_and_other_names(self):
        target = dict(name='감자', digits='6009')
        self.assertIsNotNone(reread_weight(target, '감자600g', .95))
        for text, score in [('감자500g', .99), ('감자600g', .85), ('고구마600g', .99), ('감자600g 2개', .99), ('감자6009', .99)]:
            self.assertIsNone(reread_weight(target, text, score), text)
        # 구매 수량이 검산되지 않았거나 이미 수량이 있는 품목은 바꾸지 않음
        reread = reread_weight(target, '감자600g', .95)
        self.assertFalse(apply_reread(dict(purchaseQuantity=None, quantity=None), reread))
        self.assertFalse(apply_reread(dict(purchaseQuantity='1', quantity='3'), reread))


if __name__ == '__main__':
    unittest.main()
