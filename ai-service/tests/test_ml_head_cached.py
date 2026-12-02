import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'ml'


def load(name):
    spec = importlib.util.spec_from_file_location('mealfit_' + name, ROOT / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CommonsCollectionTest(unittest.TestCase):
    # 자유 라이선스만 허용하고 비자유·불명 라이선스는 건너뜀.
    def test_license(self):
        commons = load('collect_commons')
        for name in ('CC BY-SA 4.0', 'CC BY 2.0', 'CC0', 'Public domain'):
            self.assertTrue(commons.license_allowed(name))
        for name in ('', 'Fair use', 'All rights reserved', 'GFDL'):
            self.assertFalse(commons.license_allowed(name))

    # 그림·나무·가공품 제목과 사진이 아닌 파일을 거름.
    def test_title(self):
        commons = load('collect_commons')
        self.assertTrue(commons.title_allowed('File:Red apples in box.jpg'))
        for title in ('File:Apple tree.jpg', 'File:Still life painting apples.jpg', 'File:Apple.svg', 'File:Apple pie.png'):
            self.assertFalse(commons.title_allowed(title))


class CachedHeadTest(unittest.TestCase):
    # 촬영자 단위 분할은 실행마다 같고 train·val 두 값만 나옴.
    def test_group_split(self):
        head = load('train_head_cached')
        groups = [f'artist{i}' for i in range(200)]
        first = [head.group_split(g) for g in groups]
        self.assertEqual(first, [head.group_split(g) for g in groups])
        self.assertEqual(set(first), {'train', 'val'})
        self.assertTrue(0.1 < first.count('val') / len(first) < 0.3)

    # 학습 스크립트의 DB 재료 순서가 서비스 확장 순서와 같아야 함.
    def test_class_order_matches_service(self):
        from mealfit_ai.services.ingredient_classifier import EXPANDED_CLASSES
        head = load('train_head_cached')
        self.assertEqual(tuple(head.NEW) + tuple(head.DB_CLASSES), EXPANDED_CLASSES)


if __name__ == '__main__':
    unittest.main()
