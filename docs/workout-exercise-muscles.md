# 운동별 자극 근육 (V23)

운동 화면 "운동 부위" 카드의 앞·뒤 근육 그림에 색으로 표시하는 데이터다. **참고용 표시이며 의학적 진단이나 안전 판정에 쓰지 않는다.** 부상 제외 판정은 기존 `exercise_catalog_load_areas`(V10, 관절)가 한다.

## 데이터

- 테이블: `exercise_catalog_muscles` (V23) — `exercise_id`, `muscle`, `role`
- role: `PRIMARY`(주로 쓰는 근육), `SECONDARY`(보조로 쓰는 근육). 운동마다 PRIMARY가 1개 이상이다 (테스트 `ExerciseMuscleApiTest`).
- 근육 값 15개: NECK(목), TRAPS(승모근), SHOULDERS(어깨), CHEST(가슴), BICEPS(이두), TRICEPS(삼두), FOREARMS(전완), ABS(복근), OBLIQUES(옆구리), LATS(광배·등), LOWER_BACK(허리), GLUTES(엉덩이), QUADS(허벅지 앞), HAMSTRINGS(허벅지 뒤), CALVES(종아리)
- API: `GET /api/v1/workout-exercises/muscles`

## 작성 기준과 검수 상태

- 작성: 유지훈(운동 담당), 2026-12-08. 일반적인 운동 해부학 기준(각 운동의 대표 동작에서 주로 힘을 내는 근육 = 주요, 함께 쓰이는 근육 = 보조)으로 팀이 직접 작성했다. 외부 데이터셋을 가져오지 않았다.
- 검수: 아직 운동 전문가 검수 전이다. 고칠 때는 이미 머지된 V23을 수정하지 말고 다음 번호 마이그레이션으로 바꾼다.
- 엉덩이(GLUTES)는 그림에서 반바지에 가려 있어 뒷면 반바지 영역에 표시한다.

## 그림

- `frontend/public/body-map/body-front.webp`, `body-back.webp` (1024×1536)
- 출처: 팀원(유지훈)이 직접 만든 그림. 팀 프로젝트에서 자유롭게 사용한다.
- 폴더 이름 주의: `public/` 바로 아래 폴더는 화면 주소와 겹치면 안 된다. 예전에 `public/workout/`에 두었더니 운영 nginx(`try_files $uri $uri/ /index.html`)가 `/workout` 새로고침을 폴더로 처리해 403이 났다. 그래서 `public/body-map/`에 둔다 (테스트 `publicPaths.test.mjs`가 막는다).
- 색칠: 그림 파일은 고치지 않는다. 같은 크기의 라벨 지도 `body-front-muscles.png`, `body-back-muscles.png`(흑백, 픽셀 값 = (근육 순서+1)×16, 0은 근육 아님)를 화면이 읽어, 고른 근육 픽셀만 그림 위 canvas에 칠한다. 그래서 색이 그림의 근육 윤곽선 안쪽만 채운다.
- 라벨 지도는 그림의 근육 면(윤곽선 안의 진한 회색)을 연결된 덩어리로 나눈 뒤, 근육 위치를 대략 잡은 다각형과 겹치는 정도로 근육을 정해 만든다. 뒷면 허리는 그림에 근육 면이 없어 광배 사이 피부 면을 칠하고, 뒷면 목은 승모근 면과 붙어 있어 따로 칠하지 않는다(앞면 목만 칠함).

### 라벨 지도 다시 만들기 (그림을 바꿨을 때만)

아래 스크립트를 임시 파일(make_body_muscle_labels.py)로 저장해 `python -I make_body_muscle_labels.py D:/MEALFIT_DL_LLM/frontend`로 실행한다. pillow·numpy·scipy가 필요하다(서비스 의존성 아님). 결과 PNG를 눈으로 확인하고, 어긋나면 REGIONS 다각형을 고친다.

```python
# 근육 라벨 지도 만들기: python -I make_body_muscle_labels.py D:/MEALFIT_DL_LLM/frontend
# 필요 패키지: pillow, numpy, scipy (서비스 의존성 아님, 그림을 바꿀 때만 실행)
import sys
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

# frontend/src/lib/enums.js MUSCLE 순서와 같아야 한다 (라벨 값 = (순서+1)*16)
ORDER = ['NECK', 'TRAPS', 'SHOULDERS', 'CHEST', 'BICEPS', 'TRICEPS', 'FOREARMS', 'ABS', 'OBLIQUES',
         'LATS', 'LOWER_BACK', 'GLUTES', 'QUADS', 'HAMSTRINGS', 'CALVES']

def pair(left):  # 왼쪽 몸 다각형 + 가운데(x=512) 기준으로 뒤집은 오른쪽
    return [left, [[1024 - x, y] for x, y in left]]

# 근육 위치를 대략 잡은 다각형(그림 픽셀 좌표). 실제 칠하는 모양은 그림의 근육 면(윤곽선 안)이다.
REGIONS = {
  'front': {
    'NECK': [[[470, 225], [555, 225], [560, 285], [512, 300], [465, 285]]],
    'TRAPS': pair([[405, 282], [462, 248], [478, 292]]),
    'SHOULDERS': pair([[288, 340], [318, 298], [395, 290], [415, 305], [362, 345], [348, 398], [300, 425], [284, 390]]),
    'CHEST': pair([[356, 372], [382, 322], [425, 304], [507, 312], [510, 418], [472, 444], [410, 436], [366, 410]]),
    'BICEPS': pair([[288, 445], [330, 424], [366, 442], [352, 520], [312, 560], [284, 512]]),
    'FOREARMS': pair([[222, 600], [258, 560], [310, 575], [324, 620], [302, 700], [262, 745], [222, 745], [218, 680]]),
    'ABS': [[[430, 468], [512, 455], [596, 468], [600, 560], [594, 688], [512, 692], [440, 672], [428, 560]]],
    'OBLIQUES': pair([[386, 452], [424, 470], [428, 600], [438, 664], [396, 640], [386, 560]]),
    'QUADS': pair([[360, 852], [402, 836], [500, 852], [496, 930], [476, 1050], [440, 1052], [380, 1040], [356, 950]]),
    'CALVES': pair([[358, 1140], [388, 1112], [445, 1140], [456, 1220], [430, 1300], [398, 1362], [362, 1282]]),
  },
  'back': {
    'NECK': [[[482, 222], [545, 222], [542, 262], [485, 262]]],
    'TRAPS': [[[432, 272], [512, 230], [592, 272], [640, 302], [562, 362], [530, 420], [512, 440], [494, 420], [462, 362], [384, 302]]],
    'SHOULDERS': pair([[290, 372], [305, 322], [345, 300], [415, 316], [390, 356], [340, 382], [295, 420]]),
    'TRICEPS': pair([[276, 448], [300, 410], [356, 422], [346, 500], [320, 560], [286, 556]]),
    'FOREARMS': pair([[218, 602], [254, 564], [310, 578], [324, 620], [300, 700], [258, 750], [218, 752]]),
    'LATS': pair([[366, 396], [450, 400], [498, 450], [494, 560], [470, 668], [430, 612], [396, 560], [370, 480]]),
    'LOWER_BACK': [[[472, 560], [512, 452], [552, 560], [560, 670], [464, 670]]],
    'GLUTES': pair([[360, 700], [506, 692], [506, 828], [354, 838]]),
    'HAMSTRINGS': pair([[358, 862], [396, 850], [498, 862], [488, 960], [465, 1058], [420, 1078], [378, 1050], [362, 950]]),
    'CALVES': pair([[344, 1150], [380, 1114], [440, 1132], [460, 1200], [446, 1280], [400, 1336], [354, 1290], [340, 1210]]),
  },
}

root = sys.argv[1]
for view, regs in REGIONS.items():
    im = Image.open(f'{root}/public/body-map/body-{view}.webp').convert('RGBA')
    rgba = np.asarray(im).astype(int)
    lum = rgba[..., :3].mean(axis=2)
    fill = (rgba[..., 3] > 200) & (lum >= 118) & (lum <= 176)  # 근육 면(진한 회색). 피부 ~200, 윤곽선은 더 어둡다
    comp, n = ndimage.label(fill)  # 4-연결: 윤곽선을 넘어 이웃 근육과 붙지 않게
    sizes = np.bincount(comp.ravel())
    out = np.zeros(lum.shape, np.uint8)
    masks = {}
    for muscle in ORDER:
        if muscle not in regs: continue
        poly = Image.new('L', im.size, 0); d = ImageDraw.Draw(poly)
        for p in regs[muscle]: d.polygon([tuple(q) for q in p], fill=1)
        masks[muscle] = np.asarray(poly).astype(bool)
    hits = {m: np.bincount(comp[pm], minlength=n + 1) for m, pm in masks.items()}
    dist = {}
    for c in range(1, n + 1):
        if sizes[c] < 150: continue
        frac = {m: h[c] / sizes[c] for m, h in hits.items() if m != 'LOWER_BACK' and h[c] / sizes[c] >= 0.10}
        if not frac or sum(frac.values()) < 0.35: continue
        cells = comp == c
        if len(frac) == 1:
            out[cells] = (ORDER.index(next(iter(frac))) + 1) * 16
            continue
        # 한 면이 여러 근육 다각형에 걸치면(앞 목·승모근) 픽셀마다 가까운 다각형의 근육으로 나눈다
        for m in frac:
            if m not in dist: dist[m] = ndimage.distance_transform_edt(~masks[m])
        ms = list(frac)
        nearest = np.argmin(np.stack([dist[m][cells] for m in ms]), axis=0)
        out[cells] = np.array([(ORDER.index(m) + 1) * 16 for m in ms], np.uint8)[nearest]
    if 'LOWER_BACK' in masks:
        # 뒷면 허리는 그림에 근육 면이 따로 없다: 광배 사이 피부 면을 윤곽선 안쪽만 칠한다
        out[(rgba[..., 3] > 200) & (lum > 176) & masks['LOWER_BACK'] & (out == 0)] = (ORDER.index('LOWER_BACK') + 1) * 16
    Image.fromarray(out, 'L').save(f'{root}/public/body-map/body-{view}-muscles.png', optimize=True)
    print(view, {m: int((out == (ORDER.index(m) + 1) * 16).sum()) for m in masks})
```

## 운동별 근육 (63개)

| 코드 | 운동 | 주요 근육 | 보조 근육 |
|---|---|---|---|
| DEEP_BREATHING | 복식 호흡 | 복근 | - |
| ARM_CIRCLE | 팔 돌리기 | 어깨 | - |
| NECK_ROLL | 목 돌리기 | 목 | 승모근 |
| WRIST_ANKLE_ROLL | 손목·발목 돌리기 | 전완, 종아리 | - |
| HIP_CIRCLE | 골반 돌리기 | 엉덩이, 옆구리 | 허리 |
| MARCH_IN_PLACE | 제자리 걷기 | 허벅지 앞, 종아리 | 엉덩이 |
| CAT_CAMEL | 고양이-낙타 자세 | 허리 | 복근 |
| LEG_SWING | 다리 스윙 | 허벅지 뒤, 엉덩이 | 허벅지 앞 |
| JUMPING_JACK | 점핑잭 | 종아리, 어깨 | 허벅지 앞, 엉덩이 |
| BREATHING_RELAX | 누워서 호흡 이완 | 복근 | - |
| HAMSTRING_STRETCH | 햄스트링 스트레칭 | 허벅지 뒤 | 종아리, 허리 |
| CHEST_STRETCH | 가슴 스트레칭 | 가슴 | 어깨 |
| QUAD_STRETCH | 허벅지 앞 스트레칭 | 허벅지 앞 | - |
| CHILD_POSE | 아기 자세 | 허리, 광배(등) | 엉덩이 |
| SUPINE_TWIST | 누워서 몸통 비틀기 | 옆구리, 허리 | 엉덩이 |
| NECK_STRETCH | 목 스트레칭 | 목 | 승모근 |
| CALF_STRETCH | 종아리 스트레칭 | 종아리 | 허벅지 뒤 |
| FOAM_ROLL_BACK | 폼롤러 등 이완 | 광배(등), 승모근 | 허리 |
| BW_SQUAT | 맨몸 스쿼트 | 허벅지 앞, 엉덩이 | 허벅지 뒤, 종아리 |
| CHAIR_SQUAT | 의자 스쿼트 | 허벅지 앞, 엉덩이 | 허벅지 뒤 |
| GLUTE_BRIDGE | 글루트 브릿지 | 엉덩이 | 허벅지 뒤, 허리 |
| HIP_THRUST | 힙쓰러스트 | 엉덩이 | 허벅지 뒤, 허벅지 앞 |
| FORWARD_LUNGE | 스텝 포워드 다이나믹 런지 | 허벅지 앞, 엉덩이 | 허벅지 뒤, 종아리 |
| BACKWARD_LUNGE | 스텝 백워드 다이나믹 런지 | 엉덩이, 허벅지 앞 | 허벅지 뒤 |
| JUMP_SQUAT | 점프 스쿼트 | 허벅지 앞, 엉덩이, 종아리 | 허벅지 뒤 |
| CALF_RAISE | 카프 레이즈 | 종아리 | - |
| STANDING_KNEE_UP | 스탠딩 니업 | 복근 | 허벅지 앞, 옆구리 |
| WALL_PUSHUP | 벽 푸시업 | 가슴 | 삼두, 어깨 |
| KNEE_PUSHUP | 니푸쉬업 | 가슴, 삼두 | 어깨, 복근 |
| PUSHUP | 푸시업 | 가슴, 삼두 | 어깨, 복근 |
| Y_EXERCISE | 엎드려 Y 들기 | 어깨, 승모근 | 허리 |
| SUPERMAN | 슈퍼맨 | 허리 | 엉덩이, 승모근 |
| DEAD_BUG | 데드버그 | 복근 | 옆구리 |
| BIRD_DOG | 버드독 | 허리, 복근 | 엉덩이, 어깨 |
| PLANK | 플랭크 | 복근 | 옆구리, 어깨 |
| CRUNCH | 크런치 | 복근 | - |
| BICYCLE_CRUNCH | 바이시클 크런치 | 복근, 옆구리 | - |
| LYING_LEG_RAISE | 라잉 레그 레이즈 | 복근 | 허벅지 앞 |
| SCISSOR_CROSS | 시저크로스 | 복근 | 허벅지 앞 |
| STANDING_SIDE_CRUNCH | 스탠딩 사이드 크런치 | 옆구리 | 복근 |
| BURPEE | 버피 테스트 | 허벅지 앞, 가슴 | 엉덩이, 어깨, 삼두, 복근, 종아리 |
| MOUNTAIN_CLIMBER | 마운틴 클라이머 | 복근, 어깨 | 허벅지 앞, 가슴 |
| HIGH_KNEES | 제자리 무릎 높이 뛰기 | 허벅지 앞, 종아리 | 복근, 엉덩이 |
| MARCH_BRISK | 빠르게 제자리 걷기 | 허벅지 앞, 종아리 | 엉덩이 |
| DB_GOBLET_SQUAT | 덤벨 고블릿 스쿼트 | 허벅지 앞, 엉덩이 | 허벅지 뒤, 복근 |
| DB_RDL | 덤벨 루마니안 데드리프트 | 허벅지 뒤, 엉덩이 | 허리, 전완 |
| DB_ROW | 덤벨 벤트오버 로우 | 광배(등) | 이두, 어깨, 승모근 |
| DB_CURL | 덤벨 컬 | 이두 | 전완 |
| DB_LATERAL_RAISE | 사이드 레터럴 레이즈 | 어깨 | 승모근 |
| DB_FLOOR_PRESS | 덤벨 플로어 프레스 | 가슴, 삼두 | 어깨 |
| BAND_ROW | 밴드 로우 | 광배(등) | 이두, 승모근 |
| BAND_PULL_APART | 밴드 풀 어파트 | 어깨, 승모근 | - |
| BAND_CHEST_PRESS | 밴드 체스트 프레스 | 가슴 | 삼두, 어깨 |
| KB_SWING | 케틀벨 스윙 | 엉덩이, 허벅지 뒤 | 허리, 어깨, 복근 |
| KB_DEADLIFT | 케틀벨 데드리프트 | 엉덩이, 허벅지 뒤 | 허리, 허벅지 앞, 전완 |
| PULLUP | 풀업 | 광배(등) | 이두, 전완, 어깨 |
| HANGING_KNEE_RAISE | 행잉 니 레이즈 | 복근 | 전완, 광배(등) |
| BB_SQUAT | 바벨 스쿼트 | 허벅지 앞, 엉덩이 | 허벅지 뒤, 허리 |
| BB_DEADLIFT | 바벨 데드리프트 | 허벅지 뒤, 엉덩이, 허리 | 허벅지 앞, 승모근, 전완 |
| BB_LUNGE | 바벨 런지 | 허벅지 앞, 엉덩이 | 허벅지 뒤 |
| BB_ROW | 바벨 로우 | 광배(등) | 이두, 승모근, 허리 |
| BB_OHP | 오버 헤드 프레스 | 어깨 | 삼두, 승모근 |
| BB_CURL | 바벨 컬 | 이두 | 전완 |
