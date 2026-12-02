import importlib.util
import unittest
from pathlib import Path, PurePosixPath

SOURCE=Path(__file__).resolve().parents[1]/'ml/evaluate.py'
spec=importlib.util.spec_from_file_location('validation_evaluate',SOURCE)
audit=importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class ValidationEvaluationTest(unittest.TestCase):
    # Python 버전별 경로 메타데이터 호환을 검사함.
    def test_path_compatibility(self):
        import io
        loader=audit.CompatibleUnpickler(io.BytesIO())
        self.assertIs(loader.find_class('pathlib._local','PosixPath'),PurePosixPath)
        self.assertIs(loader.find_class('pathlib','PosixPath'),PurePosixPath)

    # 위치가 같은 타 클래스 예측을 혼동으로 연결함.
    def test_class_confusion(self):
        matches,missing,extra=audit.match_objects([{'class':0,'box':[0,0,10,10]}],
                                                  [{'class':1,'box':[0,0,10,10]}])
        self.assertEqual(matches,[(0,0,1.0)])
        self.assertEqual((missing,extra),([],[]))

    # 같은 객체의 중복 탐지는 하나만 정답에 연결함.
    def test_duplicate_detection(self):
        gt=[{'box':[0,0,10,10]}]
        matches,missing,extra=audit.match_objects(gt,[{'box':[0,0,10,10]},{'box':[0,0,10,10]}])
        self.assertEqual(len(matches),1)
        self.assertEqual(len(extra),1)
        self.assertFalse(missing)

    # 겹치지 않는 객체를 미탐과 오탐으로 구분함.
    def test_unmatched(self):
        matches,missing,extra=audit.match_objects([{'box':[0,0,10,10]}],[{'box':[20,20,30,30]}])
        self.assertEqual((matches,missing,extra),([],[0],[0]))

    # 예측과 정답이 없는 경계값을 검사함.
    def test_empty(self):
        self.assertEqual(audit.match_objects([],[]),([],[],[]))


class ThresholdReportTest(unittest.TestCase):
    # 임계값별 자동 제안 비율·정확도와 나머지의 Top-3 정확도를 계산함.
    def test_threshold_report(self):
        import json
        rows=[{'actual':'a','predicted':'a','probability':.95,'top3':json.dumps(['a','b','c'])},
              {'actual':'b','predicted':'a','probability':.85,'top3':json.dumps(['a','b','c'])},
              {'actual':'c','predicted':'b','probability':.35,'top3':json.dumps(['b','c','a'])},
              {'actual':'d','predicted':'b','probability':.25,'top3':json.dumps(['b','c','a'])}]
        report=audit.threshold_report(rows,thresholds=(0.0,0.8))
        zero,high=report['thresholds']
        self.assertEqual((zero['coverage'],zero['top1_accuracy_kept'],zero['top3_accuracy_rest']),(1.0,.25,None))
        self.assertEqual((high['kept'],high['top1_accuracy_kept'],high['top3_accuracy_rest']),(2,.5,.5))
        # 0.9 구간 1개(정답·0.95), 0.8 구간 1개(오답·0.85), 0.3 구간 1개, 0.2 구간 1개.
        self.assertAlmostEqual(report['ece'],(.05+.85+.35+.25)/4)

    # 빈 평가를 거부함.
    def test_threshold_empty(self):
        with self.assertRaises(ValueError): audit.threshold_report([])

    # 오분류 쌍을 많은 순서로 집계하고 정답은 제외함.
    def test_top_confusions(self):
        rows=[{'actual':'a','predicted':'b'}]*3+[{'actual':'c','predicted':'b'},{'actual':'a','predicted':'a'}]
        self.assertEqual(audit.top_confusions(rows),[{'actual':'a','predicted':'b','count':3},
                                                     {'actual':'c','predicted':'b','count':1}])


if __name__=='__main__':
    unittest.main()
