import io
import unittest
from unittest.mock import Mock, patch
from PIL import Image

from mealfit_ai import create_app
from mealfit_ai.services.receipt_parser import parse_receipt, ordered_rows
from fastapi.testclient import TestClient


# 사진이나 개인정보 없이 가상의 OCR 행을 생성함
def lines(*values):
    return [{'text': value, 'confidence': .99} for value in values]


class ReceiptParserTest(unittest.TestCase):
    # 수량과 가격의 산술 관계가 맞는 표 형식만 해석함
    def test_quantity_price_and_date(self):
        result = parse_receipt(lines('2026-11-26', '당근 1000 2 2000', '방울토마토 3000 1 3000'))
        self.assertEqual(result['purchaseDate'], '2026-11-26')
        self.assertEqual(len(result['items']), 2)
        self.assertIsNone(result['items'][0]['quantity'])
        self.assertEqual(result['items'][0]['purchaseQuantity'], '2')
        self.assertEqual(result['items'][0]['price'], '2000')
        self.assertTrue(result['items'][0]['requiresConfirmation'])

    # 가격만 보이는 경우 수량과 중량을 추정하지 않음
    def test_price_is_not_quantity(self):
        item = parse_receipt(lines('토마토 5000'))['items'][0]
        self.assertIsNone(item['quantity'])
        self.assertIsNone(item['unit'])
        self.assertEqual(item['price'], '5000')

    # 상품 중량과 구매 포장 수량을 분리함
    def test_package_and_weight(self):
        item = parse_receipt(lines('닭가슴살 1kg 2팩 8000'))['items'][0]
        self.assertEqual((item['quantity'], item['unit']), (None, None))
        self.assertEqual((item['netQuantity'], item['netUnit']), ('1', 'kg'))

    # 결제·개인정보·비식품·할인·반품 행은 저장 후보에서 제외함
    def test_excluded_rows(self):
        for text in ['합계 10000', '할인 토마토 1000', '반품 당근 1000', '취소 닭가슴살 5000',
                     '회원 토마토 123456789', '카드 1234567890123456', '세제 1000', '비누 2000', '봉투 100', '당근 1000 -1 -1000']:
            with self.subTest(text=text):
                self.assertEqual(parse_receipt(lines(text))['items'], [])

    # 알려진 세부 식재료는 상위명으로 합치지 않음
    def test_detailed_names(self):
        for text, expected in [('대추방울토마토 3000', '방울토마토'), ('국내산 삼겹살 8000', '삼겹살'),
                               ('딸기맛 우유 2000', '딸기우유'), ('목살 5000', '목살')]:
            self.assertEqual(parse_receipt(lines(text))['items'][0]['ingredientName'], expected)

    # 줄바꿈된 상품명과 다음 수량 표를 제한적으로 연결함
    def test_multiline(self):
        item = parse_receipt(lines('방울토마토', '3000 2 6000'))['items'][0]
        self.assertEqual((item['ingredientName'], item['quantity']), ('방울토마토', None))
        self.assertEqual(item['purchaseQuantity'], '2')

    # 같은 이름의 실제 구매 행은 임의로 합치지 않음
    def test_repeated_products_are_preserved(self):
        self.assertEqual(len(parse_receipt(lines('당근 1000', '당근 1000'))['items']), 2)

    # 위치가 같은 중복 검출만 제거하고 좌우 문자 조각을 정렬함
    def test_boxes(self):
        def box(text, x):
            return {'text': text, 'confidence': .99, 'box': [[x, 0], [x+20, 0], [x+20, 12], [x, 12]]}
        result = ordered_rows([box('1000 2 2000', 50), box('당근', 0), box('당근', 0)])
        self.assertEqual(result, [('당근 1000 2 2000', .99)])

    # 낮은 신뢰도와 불확실한 일반 상품명은 확인된 식재료로 취급하지 않음
    def test_uncertain_and_empty(self):
        self.assertEqual(parse_receipt([])['status'], 'NO_TEXT')
        self.assertEqual(parse_receipt(lines('알수없는상품 1000'))['status'], 'NO_ITEMS')
        self.assertEqual(parse_receipt([{'text':'당근 1000', 'confidence':.1}])['items'], [])

    # 여러 날짜가 보이거나 잘못된 날짜는 구매일로 확정하지 않음
    def test_uncertain_date(self):
        self.assertIsNone(parse_receipt(lines('2026-02-30', '당근 1000'))['purchaseDate'])
        self.assertIsNone(parse_receipt(lines('2026-11-25', '2026-11-26'))['purchaseDate'])

    # 한국어 상품명과 영어 중량·숫자를 함께 처리함
    def test_mixed_text(self):
        item = parse_receipt(lines('닭가슴살 500g 1팩 3000'))['items'][0]
        self.assertEqual(item['netQuantity'], '500')

    # 상품 유형은 맛 이름보다 우선하며 사진 라벨 사전은 변경하지 않음
    def test_product_type_priority(self):
        for text, expected in [('신라면 5개입', '라면'), ('불닭볶음면 치즈맛', '라면'),
                               ('치즈 라면', '라면'), ('치즈맛 라면', '라면'),
                               ('서울우유 딸기우유', '딸기우유')]:
            with self.subTest(text=text):
                self.assertEqual(parse_receipt(lines(text))['items'][0]['ingredientName'], expected)

    # 명시된 규격과 구매 묶음만 곱하고 포장만 보이면 미확정으로 반환함
    def test_explicit_stock_proposals(self):
        examples = [('삼겹살 600g', '600', 'g'), ('방울토마토 500g', '500', 'g'),
                    ('사과 3개', '3', '개'), ('우유 1L × 2개', '2', 'L'),
                    ('신라면 5개입 × 2봉', '10', '개'), ('계란 10구 × 2판', '20', '개'),
                    ('삼겹살 600g × 2팩', '1200', 'g'), ('우유 500mL × 3개', '1500', 'mL'), ('우유 500mL × 3개 6000', '1500', 'mL')]
        for text, quantity, unit in examples:
            with self.subTest(text=text):
                item = parse_receipt(lines(text))['items'][0]
                self.assertEqual((item['quantity'], item['unit']), (quantity, unit))
                self.assertEqual(item['quantityStatus'], 'PROPOSED')
        for text in ['신라면 5개입', '닭가슴살 1kg 2팩 8000', '우유 1L 2개', '우유 1L 500mL', '우유 1 × 2개']:
            with self.subTest(text=text):
                item = parse_receipt(lines(text))['items'][0]
                self.assertIsNone(item['quantity'])
                self.assertEqual(item['quantityStatus'], 'UNCERTAIN')

    # 가격표 구매 수량과 상품 규격을 분리해 계산함
    def test_specification_with_price_table(self):
        item = parse_receipt(lines('신라면 5개입 4000 2 8000'))['items'][0]
        self.assertEqual((item['packageCount'], item['purchaseQuantity'], item['quantity']), ('5', '2', '10'))
        self.assertEqual(item['price'], '8000')

    # 수량이 없는 상품명이 연속해도 앞의 품목을 유실하지 않음
    def test_consecutive_product_names(self):
        result = parse_receipt(lines('불닭볶음면 치즈맛', '서울우유 딸기우유'))
        self.assertEqual([item['ingredientName'] for item in result['items']], ['라면', '딸기우유'])


    # 수량·금액 검산을 통과한 상품만 미확인 후보로 보존함
    def test_unmapped_verified_product(self):
        item = parse_receipt(lines('마트자체상품 1500 2 3000'))['items'][0]
        self.assertEqual(item['ingredientName'], '')
        self.assertIsNone(item['quantity'])
        self.assertEqual(item['purchaseQuantity'], '2')
        self.assertEqual(parse_receipt(lines('마트자체상품 1500'))['items'], [])
        self.assertEqual(parse_receipt(lines('카드 승인 1500 2 3000'))['items'], [])


class ReceiptApiTest(unittest.TestCase):
    # 외부 OCR과 실제 환경변수를 사용하지 않는 앱을 준비함
    def setUp(self):
        self.predictor = Mock()
        self.predictor.recognize.return_value = parse_receipt(lines('당근 1000 2 2000')) | {'elapsedMs': 12}
        with patch('mealfit_ai.load_dotenv'):
            self.app = create_app({'TESTING':True, 'RECEIPT_PREDICTOR':self.predictor, 'OCR_PREDICTOR':Mock()})
        buffer = io.BytesIO()
        Image.new('RGB', (30, 40), 'white').save(buffer, format='PNG')
        self.image = buffer.getvalue()

    # 이미지 분석은 사용자 확인 후보만 반환함
    def test_success(self):
        response = TestClient(self.app, raise_server_exceptions=False).post('/ai/ocr/receipt', files={'image': ('receipt.png', io.BytesIO(self.image))})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['items'][0]['ingredientName'], '당근')
        self.assertNotIn('storeName', response.json())

    # 파일 누락·손상·불필요한 필드를 거부함
    def test_invalid_files(self):
        for files, fields in [({}, {}), ({'image': ('x.jpg', io.BytesIO(b'bad'))}, {}),
                              ({'image': ('x.png', io.BytesIO(self.image))}, {'userId': '1'})]:
            response = TestClient(self.app, raise_server_exceptions=False).post('/ai/ocr/receipt', files=files, data=fields)
            self.assertEqual(response.status_code, 400)

    # 한도를 넘는 파일은 OCR 호출 전에 차단함
    def test_large(self):
        response = TestClient(self.app, raise_server_exceptions=False).post('/ai/ocr/receipt', files={'image': ('x.jpg', io.BytesIO(b'x'*(10*1024**2+1)))})
        self.assertEqual(response.status_code, 400)
        self.predictor.recognize.assert_not_called()





class ReceiptWorkerTest(unittest.TestCase):
    # 상품 라벨과 영수증은 같은 워커를 사용하며 영수증에만 좌표 모드를 요청함
    def test_shared_worker_and_receipt_mode(self):
        import json
        from mealfit_ai.services.receipt_ocr_service import ReceiptOcrService
        worker = Mock(ready=True)
        worker.lock.acquire.return_value = True
        worker.process.poll.return_value = None
        worker.responses.get.return_value = {'status': 'SUCCESS', 'lines': lines('당근 3개')}
        result = ReceiptOcrService({}, worker=worker).recognize(Image.new('RGB', (40, 40), 'white'))
        self.assertEqual(result['items'][0]['quantity'], '3')
        payload = json.loads(worker.process.stdin.write.call_args.args[0])
        self.assertEqual(payload['mode'], 'receipt')
        worker.lock.release.assert_called_once()

    # 시간 초과는 워커를 정리하고 저장 성공이나 빈 결과로 바꾸지 않음
    def test_worker_timeout_and_busy(self):
        import queue
        from mealfit_ai.errors import ServiceError
        from mealfit_ai.services.receipt_ocr_service import ReceiptOcrService
        worker = Mock(ready=True)
        worker.lock.acquire.return_value = True
        worker.process.poll.return_value = None
        worker.responses.get.side_effect = queue.Empty
        service = ReceiptOcrService({}, worker=worker)
        with self.assertRaises(ServiceError):
            service.recognize(Image.new('RGB', (30, 30), 'white'))
        worker.close.assert_called_once()
        worker.lock.release.assert_called_once()
        worker.lock.acquire.return_value = False
        with self.assertRaises(ServiceError):
            service.recognize(Image.new('RGB', (30, 30), 'white'))

    # 흰 여백만 제거하고 비흰색 내용 및 빈 이미지 크기는 보존함
    def test_white_margin_crop(self):
        from mealfit_ai.services.receipt_ocr_service import prepare_receipt_image
        image = Image.new('RGB', (200, 200), 'white')
        self.assertEqual(prepare_receipt_image(image).size, (200, 200))
        image.putpixel((100, 100), (0, 0, 0))
        result = prepare_receipt_image(image)
        self.assertEqual(result.getpixel((16, 16)), (0, 0, 0))
        self.assertEqual(image.size, (200, 200))


class ReceiptRuntimeRegressionTest(unittest.TestCase):
    # 브랜드가 붙은 우유는 맛 이름을 보존해 상품 유형으로 분류함
    def test_branded_milk(self):
        for product, expected in [('서울우유 1L × 2개', '우유'), ('매일우유 500mL', '우유'),
                                  ('서울우유 딸기우유', '딸기우유'), ('연세우유 초코우유', '초코우유')]:
            with self.subTest(product=product):
                self.assertEqual(parse_receipt(lines(product))['items'][0]['ingredientName'], expected)

    # 진단 정보에는 문자 원문이나 결제 번호 대신 건수만 남김
    def test_diagnostics_contain_only_counts(self):
        diagnostics = {}
        result = parse_receipt(lines('당근 2개', '합계 2000', '세제 1000', '알수없는상품 3000'), diagnostics)
        self.assertEqual(len(result['items']), 1)
        self.assertEqual(diagnostics['excluded_private_or_financial'], 1)
        self.assertEqual(diagnostics['excluded_nonfood'], 1)
        self.assertTrue(all(isinstance(value, int) for value in diagnostics.values()))

    # 승인된 로컬 OCR 모델과 CPU 가속만 사용하며 다운로드 설정은 만들지 않음
    def test_cpu_acceleration_uses_existing_models(self):
        import sys
        from mealfit_ai.services.label_ocr_worker import load_engine
        paddle = Mock()
        with patch.dict(sys.modules, {'paddleocr': paddle}), patch.dict('os.environ', {
                'MEALFIT_OCR_DET_DIR': 'local-det', 'MEALFIT_OCR_REC_DIR': 'local-rec'}), \
                patch('pathlib.Path.is_file', return_value=True):
            load_engine()
        self.assertTrue(paddle.PaddleOCR.call_args.kwargs['enable_mkldnn'])
        self.assertEqual(paddle.PaddleOCR.call_args.kwargs['text_recognition_model_dir'], 'local-rec')

    # Windows의 실제 소켓에서도 같은 포트로 두 번째 서버 생성을 거부함
    def test_windows_port_collision_rejected(self):
        import socket
        import app as entry
        with patch('app.os.name', 'nt'):
            server = entry.create_server_socket('127.0.0.1', 0)
            try:
                self.assertEqual(server.getsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR), 0)
                server.listen()
                with self.assertRaises(OSError):
                    entry.create_server_socket('127.0.0.1', server.getsockname()[1])
            finally:
                server.close()


class ReceiptSecondStageTest(unittest.TestCase):
    # 영수증은 전체 해상도를 유지하며 기존 사진 분류 로더는 그대로 축소함
    def test_receipt_loader_is_separate(self):
        from mealfit_ai.services.receipt_ocr_service import read_receipt_image
        from mealfit_ai.services.ingredient_classifier import read_image
        data=io.BytesIO()
        Image.new('RGB',(773,1107),'white').save(data,format='PNG')
        self.assertEqual(read_receipt_image(data.getvalue()).size,(773,1107))
        self.assertEqual(read_image(data.getvalue()).size,(715,1024))

    # 작은 이미지 확대는 한정된 크기에서만 실행하며 원본 크기는 메타데이터로만 남김
    def test_small_receipt_and_exif(self):
        from mealfit_ai.services.receipt_ocr_service import read_receipt_image
        data=io.BytesIO()
        image=Image.new('RGB',(340,453),'white')
        image.save(data,format='PNG')
        self.assertEqual(read_receipt_image(data.getvalue()).size,(680,906))
        exif=Image.Exif();exif[274]=6
        data=io.BytesIO()
        Image.new('RGB',(600,900),'white').save(data,format='JPEG',exif=exif)
        output=read_receipt_image(data.getvalue())
        self.assertEqual(output.size,(900,600))
        self.assertNotIn('exif',output.info)

    # 긴 영수증의 마지막 영역까지 덮고 분할 간 160px 이상 겹침을 유지함
    def test_long_receipt_tiles_cover_every_row(self):
        from mealfit_ai.services.receipt_ocr_service import receipt_tiles
        image=Image.new('RGB',(800,6000),'white')
        tiles=receipt_tiles(image)
        self.assertLessEqual(len(tiles),5)
        self.assertEqual(tiles[0][1],0)
        self.assertEqual(tiles[-1][1]+tiles[-1][0].height,6000)
        for (first,y),(second,next_y) in zip(tiles,tiles[1:]):
            self.assertLessEqual(next_y,y+first.height-160)

    # 손상·지원하지 않는 형식·용량 초과는 OCR 호출 전에 거부함
    def test_receipt_loader_rejects_invalid_files(self):
        from mealfit_ai.errors import ServiceError
        from mealfit_ai.services.receipt_ocr_service import read_receipt_image
        gif=io.BytesIO();Image.new('RGB',(10,10)).save(gif,format='GIF')
        for raw in (b'',b'bad',gif.getvalue(),b'x'*(10*1024**2+1)):
            with self.assertRaises(ServiceError):read_receipt_image(raw)

    # GTIN 상품 코드는 품목 행에서 제거하되 가격은 기존 검산 규칙으로 처리함
    def test_product_barcode_and_numeric_columns(self):
        from mealfit_ai.services.receipt_parser import strip_product_codes
        prefix='880123456789'
        total=sum(int(v)*(3 if i%2==0 else 1) for i,v in enumerate(reversed(prefix)))
        barcode=prefix+str((-total)%10)
        self.assertNotIn(barcode,strip_product_codes('당근 '+barcode+' 1000 2 2000'))
        item=parse_receipt(lines(barcode+' 당근 1000 2 2000'))['items'][0]
        self.assertIsNone(item['quantity'])
        self.assertEqual(item['purchaseQuantity'],'2')
        self.assertNotIn(barcode,item['productName'])
        item=parse_receipt(lines('당근','123456 1000 2 2000'))['items'][0]
        self.assertIsNone(item['quantity'])
        self.assertEqual(item['purchaseQuantity'],'2')

    # 규격·숫자 열·합계가 여러 줄이어도 실제 구매 수량을 검산함
    def test_multiline_specifications(self):
        item=parse_receipt(lines('서울우유 1L','123456 2000 2','4000'))['items'][0]
        self.assertEqual((item['quantity'],item['unit']),('2','L'))
        item=parse_receipt(lines('방울토마토','3000 2','6000','할인 1000'))['items'][0]
        self.assertIsNone(item['quantity'])
        self.assertEqual(item['purchaseQuantity'],'2')
        self.assertEqual(len(parse_receipt(lines('당근','1000 2','양파'))['items']),2)

    # 숫자 열 문자 보정은 재고 수량으로 확정하지 않음
    def test_repaired_quantity_requires_confirmation(self):
        item=parse_receipt(lines('당근','123456 1000 | 1000'))['items'][0]
        self.assertIsNone(item['quantity'])
        self.assertEqual(item['quantityStatus'],'UNCERTAIN')
        self.assertEqual(parse_receipt(lines('알수없는상품','123456 1000 2 9999'))['items'],[])

    # 낮은 수량 조각 때문에 상품 전체를 버리지 않고 수량만 확인 대상으로 둠
    def test_low_confidence_fragment_is_partial(self):
        fragments=[]
        for index,(text,confidence) in enumerate([('당근',.99),('1000',.99),('2',.1),('2000',.99)]):
            x=index*60
            fragments.append(dict(text=text,confidence=confidence,box=[[x,10],[x+50,10],[x+50,30],[x,30]]))
        item=parse_receipt(fragments)['items'][0]
        self.assertEqual(item['ingredientName'],'당근')
        self.assertIsNone(item['quantity'])

    # 같은 영역의 중첩 검출만 제거하고 실제 다른 위치의 구매 행은 유지함
    def test_overlapping_fragments_and_repeated_purchase(self):
        # 같은 구매 행의 좌표 조각을 생성함
        def fragment(y,shift=0):
            return dict(text='당근 2개',confidence=.9,box=[[10+shift,y],[150+shift,y],[150+shift,y+20],[10+shift,y+20]])
        result=parse_receipt([fragment(10),fragment(11,1),fragment(80)])
        self.assertEqual(len(result['items']),2)

    # 영수증만 512개까지 반환하고 기존 라벨 OCR 제한은 건드리지 않음
    def test_receipt_worker_limits_and_offsets(self):
        import base64
        from mealfit_ai.services.label_ocr_worker import read_receipt_lines
        image=io.BytesIO();Image.new('RGB',(32,32)).save(image,format='PNG')
        encoded=base64.b64encode(image.getvalue()).decode()
        engine=Mock()
        engine.predict.return_value=[dict(rec_texts=['가']*513,rec_scores=[.9]*513,rec_polys=[[[0,0],[10,0],[10,10],[0,10]]]*513)]
        result,metrics=read_receipt_lines(engine,dict(images=[dict(image=encoded,offset=100)]))
        self.assertEqual(len(result),512)
        self.assertTrue(metrics['truncated'])
        self.assertEqual(result[0]['box'][0],[0.,100.])
        self.assertEqual(engine.predict.call_args.kwargs['text_det_limit_side_len'],1280)


    # 겹침의 중간 경계에서 한 분할만 문자를 소유해 중복 품목을 막음
    def test_receipt_tile_seam_ownership(self):
        import base64
        from mealfit_ai.services.label_ocr_worker import read_receipt_lines
        image=io.BytesIO()
        Image.new('RGB',(100,200)).save(image,format='PNG')
        encoded=base64.b64encode(image.getvalue()).decode()
        engine=Mock()
        engine.predict.side_effect=[
            [dict(rec_texts=['당근','양파'],rec_scores=[.9,.9],
                  rec_polys=[[[0,140],[50,140],[50,150],[0,150]],[[0,170],[50,170],[50,190],[0,190]]])],
            [dict(rec_texts=['당근','양파'],rec_scores=[.9,.9],
                  rec_polys=[[[0,40],[50,40],[50,50],[0,50]],[[0,70],[50,70],[50,90],[0,90]]])],
        ]
        result,_=read_receipt_lines(engine,dict(images=[dict(image=encoded,offset=0),dict(image=encoded,offset=100)]))
        self.assertEqual([item['text'] for item in result],['당근','양파'])
        self.assertEqual(result[1]['box'][0],[0.,170.])


    # 욕실용 비식품은 미확인 상품으로도 제안하지 않고 실제 식품 행은 유지함
    def test_bathroom_product_is_not_an_unknown_food(self):
        diagnostics={}
        result=parse_receipt(lines('무균무때 욕실용','123456 2400 1 2400','서울우유','123457 4090 1 4090'),diagnostics)
        self.assertEqual(len(result['items']),1)
        self.assertEqual(result['items'][0]['ingredientName'],'우유')
        self.assertEqual(diagnostics['excluded_nonfood'],1)


    # 품목 번호 정제와 원문·정제명·후보 구분을 검사함
    def test_numbered_product_name_mapping(self):
        from mealfit_ai.services.receipt_parser import product_name_parts
        for product, expected in [('080감자','감자'),('008 P감자 g','감자'),('국산양파1.5kg','양파'),('신라면','라면'),('치즈 라면','라면')]:
            with self.subTest(product=product):
                item=parse_receipt(lines(product))['items'][0]
                self.assertEqual(item['ingredientName'],expected)
        parts=product_name_parts('080감자',.99)
        self.assertEqual(parts,dict(rawProductName='080감자',cleanedProductName='감자',ingredientCandidateName='감자'))

    # 숫자를 포함한 상품명과 모호한 번호는 무조건 지우지 않음
    def test_meaningful_product_digits_are_preserved(self):
        from mealfit_ai.services.receipt_parser import product_name_parts
        for name in ('365우유','3분카레','100감자','080알수없는상품','1등급 우유'):
            self.assertEqual(product_name_parts(name,.99)['cleanedProductName'],name)
        item=parse_receipt(lines('국산양파1.5kg'))['items'][0]
        self.assertEqual((item['quantity'],item['unit']),('1.5','kg'))


    # 두 열의 구매 수량·금액은 보존하되 재고 단위가 없으면 확인 대상으로 둠
    def test_two_number_rows_need_explicit_header(self):
        for header in ('수량 금액', '상품명 수량 금액'):
            item=parse_receipt(lines(header,'감자','1 3,980'))['items'][0]
            self.assertEqual((item['quantity'],item['unit'],item['price']),(None,None,'3980'))
            self.assertEqual(item['purchaseQuantity'],'1')
        item=parse_receipt(lines('상품명 수량 금액','우유 1L','2 3,980'))['items'][0]
        self.assertEqual((item['quantity'],item['unit']),('2','L'))
        for values in [('감자','1 3,980'),('상품명 단가 수량 금액','감자','1 3,980'),('금액 수량','감자','1 3,980'),('수량 금액','감자','3980 1')]:
            item=parse_receipt(lines(*values))['items'][0]
            self.assertIsNone(item['quantity'])
            self.assertEqual(item['quantityStatus'],'UNCERTAIN')

    # 머리말 없는 두 숫자가 다음 상품의 수량으로 넘어가지 않게 함
    def test_two_numbers_do_not_leak_to_next_item(self):
        items=parse_receipt(lines('감자','1 3,980','당근 2개'))['items']
        self.assertEqual([item['ingredientName'] for item in items],['감자','당근'])
        self.assertIsNone(items[0]['quantity'])
        self.assertEqual(items[1]['quantity'],'2')
        item=parse_receipt(lines('수량 금액','신라면 5개입','2 3,980'))['items'][0]
        self.assertEqual((item['ingredientName'],item['quantity']),('라면','10'))
        item=parse_receipt(lines('수량 금액','마트자체상품','1 3,980'))['items'][0]
        self.assertEqual(item['ingredientName'],'')
        self.assertEqual(item['quantityStatus'],'UNCERTAIN')

    # 낮은 OCR 점수를 올리지 않고 상품 수정 후보만 보존함
    def test_low_confidence_is_not_promoted(self):
        result=parse_receipt([dict(text='감자 2개',confidence=.4)])
        item=result['items'][0]
        self.assertEqual(item['textConfidence'],.4)
        self.assertEqual(item['ingredientName'],'')
        self.assertIsNone(item['quantity'])
        self.assertEqual(item['quantityStatus'],'UNCERTAIN')

    # OCR 기본 제한과 최대 설정값은 기존 8초·10초를 유지함
    def test_ocr_time_budget_bounds(self):
        from mealfit_ai.services.label_ocr_service import LabelOcrService
        self.assertEqual(LabelOcrService({}).timeout,8)
        self.assertEqual(LabelOcrService({'OCR_TIMEOUT_SECONDS':999}).timeout,10)


    # 시간 초과 시 실제 자식 프로세스를 종료하고 다음 준비에서 새 워커를 사용함
    def test_real_process_timeout_and_restart_with_protocol_stub(self):
        import subprocess,sys,threading,time,queue,tempfile
        from mealfit_ai.services.label_ocr_service import LabelOcrService
        from mealfit_ai.services.receipt_ocr_service import ReceiptOcrService
        from mealfit_ai.errors import ServiceError
        with tempfile.TemporaryDirectory() as directory:
            worker=LabelOcrService(dict(OCR_DET_MODEL_DIR=directory,OCR_REC_MODEL_DIR=directory,OCR_TIMEOUT_SECONDS=.1))

            # OCR 대신 같은 통신 형식의 작은 자식 프로세스를 실행함
            def start_worker(delay):
                code="import sys,time,json; print(json.dumps({'status':'READY'}),flush=True)\nfor line in sys.stdin:\n time.sleep("+str(delay)+"); print(json.dumps({'status':'SUCCESS','lines':[]}),flush=True)"
                worker.process=subprocess.Popen([sys.executable,'-u','-c',code],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,encoding='utf-8',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
                worker.responses=queue.Queue(maxsize=2)
                threading.Thread(target=worker._read_responses,args=(worker.process,worker.responses),daemon=True).start()

            try:
                start_worker(2)
                self.assertEqual(worker.responses.get(timeout=3)['status'],'READY')
                worker.ready=True
                previous=worker.process
                with self.assertRaises(ServiceError):
                    ReceiptOcrService({},worker).recognize(Image.new('RGB',(30,30),'white'))
                self.assertIsNotNone(previous.poll())
                self.assertIsNone(worker.process)
                self.assertFalse(worker.ready)
                with patch.object(worker,'_start',side_effect=lambda:start_worker(0)):
                    worker.warmup()
                    deadline=time.monotonic()+3
                    while worker.warming and time.monotonic()<deadline:time.sleep(.01)
                self.assertTrue(worker.ready)
                self.assertNotEqual(previous.pid,worker.process.pid)
                worker.timeout=1
                result=ReceiptOcrService({},worker).recognize(Image.new('RGB',(30,30),'white'))
                self.assertEqual(result['status'],'NO_TEXT')
            finally:
                worker.close()


    # 규격이 훼손되거나 단위가 없으면 검산된 구매 수량도 개 단위로 확정하지 않음
    def test_damaged_specification_never_becomes_piece_count(self):
        for name in ('감자6009','삼겹살600이','서울우유1','두부3009','감자','365우유'):
            with self.subTest(name=name):
                item=parse_receipt(lines(name+' 3980 1 3980'))['items'][0]
                self.assertIsNone(item['quantity'])
                self.assertIsNone(item['unit'])
                self.assertIsNone(item['purchaseUnit'])
                self.assertEqual(item['quantityStatus'],'UNCERTAIN')
                self.assertEqual(item['purchaseQuantity'],'1')

    # 명시된 상품당 개수와 검산된 구매 수량만 곱함
    def test_explicit_piece_specification_and_purchase(self):
        for text,expected in [('사과 3개 5000 1 5000','3'),('당근 3개 2000 2 4000','6'),('신라면 5개입 4000 2 8000','10')]:
            item=parse_receipt(lines(text))['items'][0]
            self.assertEqual((item['quantity'],item['unit']),(expected,'개'))
        item=parse_receipt(lines('감자 600g 3980 2 7960'))['items'][0]
        self.assertEqual((item['quantity'],item['unit']),('1200','g'))

    # 가격 숫자와 검산 실패·중복 곱셈은 재고 수량으로 사용하지 않음
    def test_price_and_conflicting_purchase_require_confirmation(self):
        for text in ('감자 3980','감자 600g 3980 2 3980','우유 1L × 2개 3000 2 6000'):
            item=parse_receipt(lines(text))['items'][0]
            self.assertIsNone(item['quantity'])
            self.assertEqual(item['quantityStatus'],'UNCERTAIN')

    # 앱 초기화 파일이 실제로 import되고 건강 확인 API가 응답함
    def test_app_factory_starts_after_syntax_fix(self):
        from mealfit_ai import create_app
        app=create_app(dict(TESTING=True,OCR_PREDICTOR=Mock(),RECEIPT_PREDICTOR=Mock()))
        self.assertEqual(TestClient(app, raise_server_exceptions=False).get('/health').status_code,200)


if __name__ == '__main__':
    unittest.main()
