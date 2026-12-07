"""QA-34 자세 판별 검증: 지원 운동 41종의 정자세·오류 자세 클립과 사람 없는 입력을 실제 판정 API에 넣어 확인한다.

- 입력: heavy 좌표 폴더(npz + _clips.json). 외부 평가 묶음(valid_*)을 먼저 쓰고, 없는 운동은 학습 묶음 클립을 쓴다.
- 운동마다 "모든 조건 정답" 클립 1개와 "오류 조건 있는" 클립 1개를 경로 순으로 고르고, 촬영 방향 5개(A~E)를 모두 보낸다.
  클립은 반복 1회(방향당 32프레임)이고 fps 15로 보낸다. 학습 범위 밖 방향은 재촬영 안내(POSE_CAMERA_ANGLE)가 정상이다.
- API: create_app 의 test client 로 POST /ai/pose/analyze (실제 배포 모델, 로컬 실행, 외부 호출 없음). .env 는 읽지 않는다.
- 합격 기준: 500 등 오류 응답 0건, OK 응답은 모든 조건의 판정·정확도·근거·교정 문구·안내 문구 포함,
  운동마다 정자세·오류 클립 각각 판정(OK) 방향이 1개 이상, 사람 없는 입력은 POSE_NO_PERSON.
  라벨과의 일치율은 참고 지표다 (판정은 참고용, D20).
- 출력: --out 폴더에 qa34_results.json(요청별 결과)·qa34_summary.json. 클립 경로 등 원본 정보가 들어 있으니 git·발표 자료에 넣지 않는다.

사용: python ml/pose/qa34_verify.py --heavy E:\\aihub_raw\\pose\\heavy --model-dir <배포 모델 폴더> --out <결과 폴더>
"""
import argparse
import glob
import json
import os
import sys
from collections import defaultdict
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
from mealfit_ai import create_app  # noqa: E402
from mealfit_ai.services.pose_service import NOTICE, RETAKE_NO_PERSON  # noqa: E402

URL = '/ai/pose/analyze'
FPS = 15
VIEWS = 'ABCDE'
OK_STATUSES = {'OK', 'RETAKE'}


def load_clip_index(heavy):
    """운동 → [(묶음 이름, 클립 번호, 경로, 조건 이름, 라벨)] (외부 평가 묶음과 학습 묶음을 나눠서)"""
    valid, train = defaultdict(list), defaultdict(list)
    for path in sorted(glob.glob(os.path.join(heavy, '*_clips.json'))):
        name = os.path.basename(path)[:-len('_clips.json')]
        target = valid if name.startswith('valid_') else train
        for i, c in enumerate(json.load(open(path, encoding='utf-8'))):
            names = [n.strip() for n in c['names']]
            target[c['exercise'].strip()].append((name, i, c['path'], names, [int(v) for v in c['vals']]))
    return valid, train


def pick(valid_clips, train_clips):
    """경로 순으로 첫 '모든 조건 정답' 클립과 첫 '오류 조건 있는' 클립 → {종류: (출처, 클립)}.
    외부 평가 묶음에 해당 종류가 없으면 학습 묶음에서 고른다."""
    out = {}
    for kind, want in (('correct', True), ('error', False)):
        for source, clips in (('external', valid_clips), ('train', train_clips)):
            clip = next((c for c in sorted(clips, key=lambda c: c[2]) if all(c[4]) == want), None)
            if clip is not None:
                out[kind] = (source, clip)
                break
        else:
            out[kind] = (None, None)
    return out


class Npz:
    """묶음별 npz 를 한 번만 읽는다"""
    def __init__(self, heavy):
        self.heavy, self.cache = heavy, {}

    def frames(self, name, clip, view):
        if name not in self.cache:
            z = np.load(os.path.join(self.heavy, name + '.npz'), allow_pickle=True)
            self.cache[name] = {k: z[k] for k in ('clip', 'view', 'frame', 'world', 'img', 'ok')}
        d = self.cache[name]
        rows = np.where((d['clip'] == clip) & (d['view'] == view))[0]
        rows = rows[np.argsort(d['frame'][rows])]
        out = []
        for r in rows:
            if not d['ok'][r]:
                out.append(None)
                continue
            vis = np.clip(d['img'][r][:, 3], 0, 1)
            out.append([[round(float(x), 4), round(float(y), 4), round(float(z), 4), round(float(v), 4)]
                        for (x, y, z), v in zip(d['world'][r], vis)])
        return out


def check_ok(data, conditions):
    """OK 응답의 필수 항목 검사 → 문제 목록"""
    problems = []
    if data.get('repCount', 0) < 1 or not data.get('reps'):
        problems.append('반복 없음')
    got = [c['name'] for c in data.get('conditions', [])]
    if got != conditions:
        problems.append('조건 목록 불일치')
    for c in data.get('conditions', []):
        if c.get('accuracy') is None or c.get('accuracyBasis') not in ('EXTERNAL', 'CV'):
            problems.append(f"정확도 없음: {c.get('name')}")
        if not isinstance(c.get('feedback'), str) or not c['feedback'].strip():
            problems.append(f"교정 문구 없음: {c.get('name')}")
    if data.get('notice') != NOTICE:
        problems.append('안내 문구 없음')
    return problems


def agreement(data, names, vals):
    """조건별 판정(반복 과반이 올바름)과 라벨 비교 → (일치 수, 비교 수)"""
    label = dict(zip(names, vals))
    hit = total = 0
    for c in data['conditions']:
        if c['name'] not in label:
            continue
        judged = c['correctReps'] * 2 >= c['totalReps']
        hit += int(judged == bool(label[c['name']]))
        total += 1
    return hit, total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--heavy', required=True, help='heavy 좌표 폴더 (npz + _clips.json)')
    ap.add_argument('--model-dir', required=True, help='배포 모델 폴더 (manifest.json)')
    ap.add_argument('--version', default='pose-20261123-41')
    ap.add_argument('--out', required=True, help='결과 폴더 (git 밖)')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    with patch('mealfit_ai.load_dotenv'):
        app = create_app({'TESTING': True, 'OCR_PREDICTOR': object(),
                          'POSE_MODEL_DIR': a.model_dir, 'POSE_MODEL_VERSION': a.version})
    client = TestClient(app, raise_server_exceptions=False)
    listed = client.get('/ai/pose/exercises')
    assert listed.status_code == 200, listed.text
    body = listed.json()
    items = body.get('exercises', body) if isinstance(body, dict) else body
    supported = {e['name'] if 'name' in e else e['exercise']: [c if isinstance(c, str) else c['name'] for c in e['conditions']]
                 for e in items}

    valid, train = load_clip_index(a.heavy)
    npz = Npz(a.heavy)
    results, summary = [], {'exercises': {}, 'errors': 0, 'okProblems': 0}

    for ex in sorted(supported):
        picked = pick(valid.get(ex, []), train.get(ex, []))
        ex_sum = summary['exercises'][ex] = {'conditions': len(supported[ex])}
        for kind, (source, clip) in picked.items():
            if clip is None:
                ex_sum[kind] = {'clip': None}
                continue
            name, idx, path, names, vals = clip
            per = {'clip': True, 'source': source, 'wrongLabels': len(vals) - sum(vals), 'views': {}}
            for v, letter in enumerate(VIEWS):
                frames = npz.frames(name, idx, v)
                r = client.post(URL, json={'exercise': ex, 'fps': FPS, 'frames': frames})
                rec = {'exercise': ex, 'kind': kind, 'source': source, 'bundle': name, 'path': path, 'view': letter,
                       'frames': len(frames), 'httpStatus': r.status_code}
                data = r.json() if r.headers.get('content-type', '').startswith('application/json') else None
                if r.status_code != 200 or not data or data.get('status') not in OK_STATUSES:
                    summary['errors'] += 1
                    rec['error'] = data
                    per['views'][letter] = 'ERROR'
                elif data['status'] == 'RETAKE':
                    rec['retakeCode'] = data['retakeCode']
                    per['views'][letter] = data['retakeCode']
                else:
                    problems = check_ok(data, supported[ex])
                    hit, total = agreement(data, names, vals)
                    summary['okProblems'] += int(bool(problems))
                    rec.update({'status': 'OK', 'repCount': data['repCount'], 'problems': problems,
                                'agree': hit, 'compared': total,
                                'judgedWrong': [c['name'] for c in data['conditions'] if c['correctReps'] * 2 < c['totalReps']]})
                    per['views'][letter] = f'OK {hit}/{total}'
                results.append(rec)
            ex_sum[kind] = per

    # 사람 없는 입력: 32프레임 모두 사람 없음
    r = client.post(URL, json={'exercise': '푸시업', 'fps': FPS, 'frames': [None] * 32})
    data = r.json() if r.headers.get('content-type', '').startswith('application/json') else {}
    summary['noPerson'] = {'httpStatus': r.status_code, 'status': data.get('status'), 'retakeCode': data.get('retakeCode'),
                           'pass': r.status_code == 200 and data.get('retakeCode') == RETAKE_NO_PERSON}

    oks = [x for x in results if x.get('status') == 'OK']
    summary['requests'] = len(results) + 1
    summary['ok'] = len(oks)
    summary['retake'] = sum(1 for x in results if 'retakeCode' in x)
    summary['agree'] = [sum(x['agree'] for x in oks), sum(x['compared'] for x in oks)]
    summary['exercisesJudgedBoth'] = sum(
        1 for s in summary['exercises'].values()
        if all(isinstance(s.get(k), dict) and any(str(v).startswith('OK') for v in s[k].get('views', {}).values())
               for k in ('correct', 'error')))
    summary['supported'] = len(supported)

    json.dump(results, open(os.path.join(a.out, 'qa34_results.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    json.dump(summary, open(os.path.join(a.out, 'qa34_summary.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(json.dumps({k: summary[k] for k in ('supported', 'requests', 'ok', 'retake', 'errors', 'okProblems',
                                              'exercisesJudgedBoth', 'agree', 'noPerson')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
