import io
import sys
import unittest
from unittest.mock import MagicMock, Mock, patch
from PIL import Image
from mealfit_ai import create_app
from mealfit_ai.errors import ServiceError
from mealfit_ai.services.ingredient_classifier import (EXPANDED_CLASSES, IngredientClassifier, class_names,
                                                       read_image, top_candidates, tta_views)
from fastapi.testclient import TestClient


# 작은 정상 이미지를 메모리에서 생성함.
def image_bytes(format='PNG'):
    buffer = io.BytesIO()
    Image.new('RGB', (32, 24), 'red').save(buffer, format=format)
    return buffer.getvalue()


class VisionApiTest(unittest.TestCase):
    # 비밀 설정을 읽지 않고 테스트 앱과 예측 대역을 준비함.
    def setUp(self):
        self.predictor = Mock()
        self.predictor.predict.return_value = {'modelVersion':'test', 'candidates':[
            {'className':name, 'confidence':score} for name,score in [('tomato',.7),('paprika',.2),('pepper',.1)]]}
        with patch('mealfit_ai.load_dotenv'):
            self.app = create_app({'TESTING':True, 'VISION_PREDICTOR':self.predictor})
        self.client = TestClient(self.app, raise_server_exceptions=False)

    # 정상 파일 요청이 후보 세 개만 반환하는지 검사함.
    def test_success(self):
        response=self.client.post('/ai/vision/ingredients',files={'image': ('test.png', io.BytesIO(image_bytes()))})
        self.assertEqual(response.status_code,200)
        self.assertEqual(len(response.json()['candidates']),3)
        self.assertEqual(set(response.json()),{'modelVersion','candidates','ocr'})

    # 누락·잘못된 필드·손상 이미지를 차단함.
    def test_bad_requests(self):
        for files in ({},{'file':('x.png',io.BytesIO(image_bytes()))},
                      {'image':('x.jpg',io.BytesIO(b'bad image'))}):
            self.assertEqual(self.client.post('/ai/vision/ingredients',files=files).status_code,400)
        self.predictor.predict.assert_not_called()

    # 확장자가 아니라 실제 파일 형식으로 검사함.
    def test_unsupported_format(self):
        with self.assertRaises(ServiceError): read_image(image_bytes('GIF'))

    # 빈 이미지와 허용 크기 초과를 차단함.
    def test_invalid_size(self):
        for data in (b'',b'x'*(10*1024**2+1)):
            with self.assertRaises(ServiceError): read_image(data)

    # 모델 미설정이 서비스 사용 불가 오류로 반환되는지 검사함.
    def test_model_missing(self):
        classifier=IngredientClassifier({})
        with self.assertRaises(ServiceError) as caught: classifier.load()
        self.assertEqual(caught.exception.code,'VISION_002')

    # 예측 실패 시 기존 오류 형식을 유지함.
    def test_prediction_failure(self):
        self.predictor.predict.side_effect=ServiceError(500,'VISION_003','예측 실패')
        response=self.client.post('/ai/vision/ingredients',files={'image': ('x.png', io.BytesIO(image_bytes()))})
        self.assertEqual(response.status_code,500)
        self.assertEqual(response.json()['code'],'VISION_003')

    # 기존 공용 업로드 제한은 다른 API에서 유지되는지 검사함.
    def test_existing_limit_unchanged(self):
        self.assertEqual(self.app.state.config['MAX_CONTENT_LENGTH'],1024**2)
        self.assertEqual(self.client.get('/health').status_code,200)

    # 실제 예측 처리 예외를 서비스 오류로 변환하는지 검사함.
    def test_service_prediction_exception(self):
        classifier=IngredientClassifier({})
        classifier.model=Mock(side_effect=RuntimeError('fixture'))
        classifier.transform=Mock()
        with patch.dict(sys.modules, {'torch': MagicMock()}):
            with self.assertRaises(ServiceError) as caught:
                classifier.predict(read_image(image_bytes()))
        classifier.model.assert_called_once()
        self.assertEqual(caught.exception.code,'VISION_003')

    # 예측 전에 최대 픽셀 수를 검사함.
    def test_large_dimensions(self):
        buffer=io.BytesIO()
        Image.new('L',(4001,4000)).save(buffer,format='PNG')
        with self.assertRaises(ServiceError): read_image(buffer.getvalue())


class ClassifierHelperTest(unittest.TestCase):
    # 서비스 51개 매핑을 인덱스 순서대로 복원함.
    def test_base_mapping(self):
        mapping={f'c{i:02d}':i for i in range(51)}
        self.assertEqual(class_names(mapping),[f'c{i:02d}' for i in range(51)])

    # 학습 확장본 56개 매핑은 신규 5종이 51~55번일 때만 허용함.
    def test_expanded_mapping(self):
        for extra in (5, len(EXPANDED_CLASSES)):
            mapping={f'c{i:02d}':i for i in range(51)}
            mapping.update({name:51+i for i,name in enumerate(EXPANDED_CLASSES[:extra])})
            self.assertEqual(class_names(mapping)[51:],list(EXPANDED_CLASSES[:extra]))
            mapping['apple'],mapping['pear']=52,51
            with self.assertRaises(ValueError): class_names(mapping)
        # 확장 순서를 건너뛴 클래스는 거부함.
        mapping={f'c{i:02d}':i for i in range(51)}; mapping['blueberry']=51
        with self.assertRaises(ValueError): class_names(mapping)

    # 클래스 수·인덱스가 맞지 않는 매핑을 거부함.
    def test_invalid_mapping(self):
        for mapping in ({f'c{i}':i for i in range(50)},{f'c{i}':i+1 for i in range(51)},{f'c{i}':i for i in range(62)},[],None):
            with self.assertRaises(ValueError): class_names(mapping)

    # Top-3는 확률 내림차순이며 동률은 인덱스 순서로 정함.
    def test_top_candidates(self):
        result=top_candidates([.1,.5,.1,.3],['a','b','c','d'])
        self.assertEqual([row['className'] for row in result],['b','d','a'])
        self.assertAlmostEqual(result[0]['confidence'],.5)
        with self.assertRaises(ValueError): top_candidates([.5,.5],['a','b','c'])

    # TTA를 끄면 원본 한 장, 켜면 원본과 좌우 반전 이미지를 사용함.
    def test_tta_views(self):
        image=Image.new('RGB',(2,1)); image.putpixel((0,0),(255,0,0))
        self.assertEqual(tta_views(image,False),[image])
        views=tta_views(image,True)
        self.assertEqual(len(views),2)
        self.assertEqual(views[1].getpixel((1,0)),(255,0,0))
        self.assertEqual(image.getpixel((0,0)),(255,0,0))

    # TTA 설정은 명시적으로 켠 값만 인정함.
    def test_tta_flag(self):
        self.assertFalse(IngredientClassifier({}).tta)
        self.assertTrue(IngredientClassifier({'VISION_TTA':'true'}).tta)
        self.assertFalse(IngredientClassifier({'VISION_TTA':'no'}).tta)


if __name__=='__main__':
    unittest.main()
