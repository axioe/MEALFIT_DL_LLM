import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

from mealfit_ai.services.label_ocr_service import LabelOcrService

SOURCE = Path(__file__).resolve().parents[1] / 'mealfit_ai/services/label_ocr_worker.py'
spec = importlib.util.spec_from_file_location('label_worker_for_test', SOURCE)
worker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(worker)


class LabelOcrModelTest(unittest.TestCase):
    # 이름이 없으면 기존 v3, 허용 목록 밖의 이름은 거부함.
    def test_model_names(self):
        self.assertEqual(worker.model_names({}), ('PP-OCRv3_mobile_det', 'korean_PP-OCRv3_mobile_rec'))
        self.assertEqual(worker.model_names({'MEALFIT_OCR_DET_NAME': 'PP-OCRv5_mobile_det',
                                             'MEALFIT_OCR_REC_NAME': 'korean_PP-OCRv5_mobile_rec'}),
                         ('PP-OCRv5_mobile_det', 'korean_PP-OCRv5_mobile_rec'))
        with self.assertRaises(FileNotFoundError):
            worker.model_names({'MEALFIT_OCR_DET_NAME': 'PP-OCRv5_server_det'})

    # 작은 사진만 긴 변 960px까지 최대 2배 확대함.
    def test_upscaled_size(self):
        self.assertEqual(worker.upscaled_size(340, 224), (680, 448))
        self.assertEqual(worker.upscaled_size(600, 400), (960, 640))
        self.assertEqual(worker.upscaled_size(1024, 768), (1024, 768))
        self.assertEqual(worker.upscaled_size(0, 0), (0, 0))

    # 라벨용 설정이 있을 때만 사진 라벨 OCR이 v5·확대를 쓰고, 기본(영수증 공유)은 기존 설정 그대로임.
    def test_label_models_only_for_label(self):
        config = {'OCR_DET_MODEL_DIR': 'v3det', 'OCR_REC_MODEL_DIR': 'v3rec',
                  'LABEL_OCR_DET_MODEL_DIR': 'v5det', 'LABEL_OCR_REC_MODEL_DIR': 'v5rec'}
        shared = LabelOcrService(config)
        self.assertEqual((shared.det_dir, shared.rec_dir, shared.det_name, shared.upscale), ('v3det', 'v3rec', '', False))
        label = LabelOcrService(config, label_models=True)
        self.assertEqual((label.det_dir, label.rec_dir, label.det_name, label.rec_name, label.upscale),
                         ('v5det', 'v5rec', 'PP-OCRv5_mobile_det', 'korean_PP-OCRv5_mobile_rec', True))
        fallback = LabelOcrService({'OCR_DET_MODEL_DIR': 'v3det', 'OCR_REC_MODEL_DIR': 'v3rec'}, label_models=True)
        self.assertEqual((fallback.det_dir, fallback.det_name, fallback.upscale), ('v3det', '', False))

    # 앱은 영수증에 기존 워커를 주고, v5 설정이 있으면 사진 라벨에만 별도 워커를 줌.
    def test_app_wiring(self):
        from mealfit_ai import create_app
        with patch('mealfit_ai.load_dotenv'), patch.object(LabelOcrService, 'warmup'):
            app = create_app({'TESTING': True, 'OCR_DET_MODEL_DIR': 'v3det', 'OCR_REC_MODEL_DIR': 'v3rec',
                              'LABEL_OCR_DET_MODEL_DIR': 'v5det', 'LABEL_OCR_REC_MODEL_DIR': 'v5rec'})
        self.assertIsNot(app.state.extensions['label_ocr'], app.state.extensions['shared_ocr'])
        self.assertEqual(app.state.extensions['label_ocr'].det_name, 'PP-OCRv5_mobile_det')
        self.assertIs(app.state.extensions['receipt_ocr'].worker, app.state.extensions['shared_ocr'])
        with patch('mealfit_ai.load_dotenv'), patch.object(LabelOcrService, 'warmup'):
            plain = create_app({'TESTING': True})
        self.assertIs(plain.state.extensions['label_ocr'], plain.state.extensions['shared_ocr'])


if __name__ == '__main__':
    unittest.main()
