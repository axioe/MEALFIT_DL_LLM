"""로컬 OCR 모델을 한 번 불러와 메모리 이미지의 텍스트만 부모 프로세스로 반환함."""
import base64
import contextlib
import io
import json
import os
import sys
import time
from pathlib import Path


# 허용한 로컬 모델 이름만 씀(기본은 기존 v3, 사진 라벨 OCR은 설정 시 v5 경량).
DET_MODELS = {'PP-OCRv3_mobile_det', 'PP-OCRv5_mobile_det'}
REC_MODELS = {'korean_PP-OCRv3_mobile_rec', 'korean_PP-OCRv5_mobile_rec'}
LABEL_MIN_SIDE = 960


# 환경 변수의 모델 이름을 허용 목록으로 검사함.
def model_names(environ):
    det = environ.get('MEALFIT_OCR_DET_NAME') or 'PP-OCRv3_mobile_det'
    rec = environ.get('MEALFIT_OCR_REC_NAME') or 'korean_PP-OCRv3_mobile_rec'
    if det not in DET_MODELS or rec not in REC_MODELS:
        raise FileNotFoundError('허용하지 않은 OCR 모델 이름')
    return det, rec


# 작은 라벨 사진은 긴 변 960px까지 최대 2배 확대한 크기를 반환함(큰 사진은 그대로).
def upscaled_size(width, height):
    longest = max(width, height)
    if longest <= 0 or longest >= LABEL_MIN_SIDE:
        return width, height
    scale = min(2.0, LABEL_MIN_SIDE / longest)
    return round(width * scale), round(height * scale)


# 다운로드 없이 지정된 검출·한국어 인식 모델만 불러옴.
def load_engine():
    directories = [os.environ.get('MEALFIT_OCR_DET_DIR', ''), os.environ.get('MEALFIT_OCR_REC_DIR', '')]
    if any(not directory or not all((Path(directory) / filename).is_file()
           for filename in ('inference.json', 'inference.pdiparams', 'inference.yml')) for directory in directories):
        raise FileNotFoundError('로컬 OCR 모델 파일이 없음')
    det_name, rec_name = model_names(os.environ)
    from paddleocr import PaddleOCR

    return PaddleOCR(
        text_detection_model_name=det_name,
        text_detection_model_dir=os.environ['MEALFIT_OCR_DET_DIR'],
        text_recognition_model_name=rec_name,
        text_recognition_model_dir=os.environ['MEALFIT_OCR_REC_DIR'],
        use_doc_orientation_classify=False, use_doc_unwarping=False,
        use_textline_orientation=False, device='cpu', cpu_threads=2,
        enable_mkldnn=True, text_det_limit_side_len=960, text_det_limit_type='max')


# OCR 결과에서 제한된 텍스트와 문자 신뢰도만 추출함.
def read_lines(engine, encoded, include_boxes=False):
    import numpy as np
    from PIL import Image

    with Image.open(io.BytesIO(base64.b64decode(encoded, validate=True))) as image:
        image = image.convert('RGB')
        if os.environ.get('MEALFIT_OCR_LABEL_UPSCALE') == '1':
            size = upscaled_size(*image.size)
            if size != image.size:
                image = image.resize(size, Image.Resampling.LANCZOS)
        pixels = np.asarray(image)[:, :, ::-1].copy()
    lines = []
    text_length = 0
    for result in engine.predict(input=pixels):
        texts, scores = result.get('rec_texts', []), result.get('rec_scores', [])
        boxes = result.get('rec_polys', [])
        for index, (text, score) in enumerate(zip(texts, scores)):
            if not isinstance(text, str) or not text.strip():
                continue
            text = text[:256]
            if len(lines) >= 128 or text_length + len(text) > 8192:
                return lines
            text_length += len(text)
            line = {'text': text, 'confidence': float(score)}
            if include_boxes and index < len(boxes):
                line['box'] = [[float(v) for v in point] for point in boxes[index]]
            lines.append(line)
    return lines


# 겹침 분할 좌표를 전체 영수증 좌표로 복원하며 원문은 워커 밖에 저장하지 않음
def read_receipt_lines(engine, payload):
    import numpy as np
    from PIL import Image
    images=payload.get('images')
    if images is None:
        images=[dict(image=payload['image'],offset=0)]
    if not isinstance(images,list) or not 1<=len(images)<=5:
        raise ValueError('분할 개수 오류')
    lines=[]
    text_length=0
    started=time.perf_counter()
    previous_end=None
    for tile_index,tile in enumerate(images):
        offset=tile.get('offset',0)
        if isinstance(offset,bool) or not isinstance(offset,int) or not 0<=offset<=6200:
            raise ValueError('분할 위치 오류')
        with Image.open(io.BytesIO(base64.b64decode(tile['image'],validate=True))) as image:
            if image.width>1280 or image.height>1600:
                raise ValueError('분할 크기 오류')
            pixels=np.asarray(image.convert('RGB'))[:,:,::-1].copy()
            height=image.height
        lower=(previous_end+offset)/2 if previous_end is not None else offset
        next_offset=images[tile_index+1].get('offset') if tile_index+1<len(images) else None
        if next_offset is not None and (isinstance(next_offset,bool) or not isinstance(next_offset,int) or next_offset<=offset):
            raise ValueError('분할 순서 오류')
        upper=(offset+height+next_offset)/2 if next_offset is not None else offset+height
        previous_end=offset+height
        for result in engine.predict(input=pixels,text_det_limit_side_len=1280,text_det_limit_type='max'):
            boxes=result.get('rec_polys',[])
            for index,(text,score) in enumerate(zip(result.get('rec_texts',[]),result.get('rec_scores',[]))):
                if not isinstance(text,str) or not text.strip():
                    continue
                if len(images)>1:
                    if index>=len(boxes):
                        raise ValueError('분할 좌표 누락')
                    center=sum(float(point[1]) for point in boxes[index])/4+offset
                    if not lower<=center<upper:
                        continue
                text=text[:256]
                if len(lines)>=512 or text_length+len(text)>16384:
                    return lines,dict(ocr_ms=round((time.perf_counter()-started)*1000),truncated=True)
                text_length+=len(text)
                line=dict(text=text,confidence=float(score))
                if index<len(boxes):
                    line['box']=[[float(point[0]),float(point[1])+offset] for point in boxes[index]]
                lines.append(line)
    return lines,dict(ocr_ms=round((time.perf_counter()-started)*1000),truncated=False)


# 라이브러리 출력과 오류 원문을 프로토콜 및 서비스 로그에서 분리함.
def main():
    output = sys.stdout
    try:
        with contextlib.redirect_stdout(sys.stderr):
            engine = load_engine()
        output.write(json.dumps({'status': 'READY'}) + '\n')
        output.flush()
    except Exception:
        output.write(json.dumps({'status': 'UNAVAILABLE'}) + '\n')
        output.flush()
        return
    for raw in sys.stdin:
        response = {'status': 'ERROR'}
        try:
            payload = json.loads(raw)
            with contextlib.redirect_stdout(sys.stderr):
                if payload.get('mode')=='receipt':
                    lines,metrics=read_receipt_lines(engine,payload)
                else:
                    lines,metrics=read_lines(engine,payload['image']),None
            response = {'status': 'SUCCESS', 'lines': lines}
            if metrics is not None:
                response['metrics']=metrics
        except (ImportError, ModuleNotFoundError, FileNotFoundError):
            response = {'status': 'UNAVAILABLE'}
        except Exception:
            response = {'status': 'ERROR'}
        output.write(json.dumps(response, ensure_ascii=True) + '\n')
        output.flush()


if __name__ == '__main__':
    main()

