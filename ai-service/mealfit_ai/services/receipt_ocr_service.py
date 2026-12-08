"""기존 로컬 OCR 워커를 공유해 재사용하며 영수증 원문은 저장하지 않음."""
import base64
import io
import json
import logging
import queue
import time

from mealfit_ai.errors import ServiceError
from mealfit_ai.services.label_ocr_service import LabelOcrService
from mealfit_ai.services.receipt_parser import parse_receipt
from mealfit_ai.services.receipt_unit_service import ReceiptUnitService, apply_reread, unit_targets


# 원본 방향을 반영하고 영수증 글자가 1024px 긴 변 제한으로 축소되지 않게 함
def read_receipt_image(data):
    import warnings
    from PIL import Image, ImageOps, UnidentifiedImageError
    if not data or len(data)>10*1024**2:
        raise ServiceError(400,'RECEIPT_001','10MiB 이하 JPEG·PNG 영수증을 선택해 주세요.')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error',Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as source:
                if source.format not in ('JPEG','PNG') or source.width*source.height>16_000_000:
                    raise ValueError()
                source.verify()
            with Image.open(io.BytesIO(data)) as source:
                image=ImageOps.exif_transpose(source).convert('RGB')
            original=image.size
            factor=min(1,1280/image.width,6200/image.height,(4_000_000/(image.width*image.height))**.5)
            if factor<1:
                image=image.resize((max(1,int(image.width*factor)),max(1,int(image.height*factor))),Image.Resampling.LANCZOS)
            # 작은 제공 이미지에서 인식 신뢰도 개선이 확인된 2배 확대만 제한적으로 적용함
            if image.width<500 and image.height<800:
                image=image.resize((image.width*2,image.height*2),Image.Resampling.LANCZOS)
            image.info.clear()
            image.info['receipt_source_size']=original
            return image
    except (UnidentifiedImageError,OSError,ValueError,Image.DecompressionBombError,Image.DecompressionBombWarning):
        raise ServiceError(400,'RECEIPT_001','정상적인 JPEG·PNG 영수증을 선택해 주세요.') from None


# 긴 이미지만 분할하고 모든 영역을 겹침과 함께 최대 5개로 유지함
def receipt_tiles(image):
    height=1600
    if image.height<=height:
        return [(image,0)]
    step=height-160
    starts=list(range(0,max(1,image.height-height+1),step))
    last=image.height-height
    if starts[-1]!=last:
        starts.append(last)
    if len(starts)>5:
        raise ServiceError(400,'RECEIPT_001','영수증을 두 장으로 나눠 촬영해 주세요.')
    return [(image.crop((0,y,image.width,min(image.height,y+height))),y) for y in starts]


# 완전히 흰 바깥 여백만 제거하고 글자와 비흰색 픽셀은 그대로 유지함
def prepare_receipt_image(image):
    from PIL import Image, ImageChops

    bounds = ImageChops.difference(image, Image.new('RGB', image.size, 'white')).getbbox()
    if bounds is None:
        return image
    left, top, right, bottom = bounds
    bounds = (max(0, left-16), max(0, top-16), min(image.width, right+16), min(image.height, bottom+16))
    return image.crop(bounds)


class ReceiptOcrService:
    # 라벨 인식과 같은 프로세스·잠금을 사용해 모델 중복 로딩을 피함
    def __init__(self, config, worker=None, auxiliary=None):
        self.worker = worker if worker is not None else LabelOcrService(config)
        self.auxiliary = auxiliary if auxiliary is not None else ReceiptUnitService(config)

    # 공용 OCR 워커의 준비 상태를 반환함
    @property
    def ready(self):
        return self.worker.ready

    # 공용 OCR 워커의 준비 진행 여부를 반환함
    @property
    def warming(self):
        return self.worker.warming

    # 기존 워커의 준비 제한과 재시도 간격을 유지함
    def warmup(self):
        self.worker.warmup()
        self.auxiliary.warmup()

    # 검증 도구에서 사용한 워커를 정리함
    # 보조 워커는 자기 잠금을 잡을 수 있을 때만 닫음. 준비(warmup) 중에는 잠금을 최대 45초 쥐고 있어 기다리면
    # 요청 시간을 넘기고, 잠금 없이 닫으면 준비 스레드가 쓰는 응답 큐가 사라짐. 남은 보조 프로세스는 종료 시 atexit이 정리함
    def close(self):
        self.worker.close()
        auxiliary = self.auxiliary
        if auxiliary.lock.acquire(blocking=False):
            try:
                auxiliary.close()
            finally:
                auxiliary.lock.release()

    # 전체 재인식: v3 제한 시간 뒤 최대 OCR_AUX_FULL_BUDGET_SECONDS 동안 v5로 다시 읽고 재파싱함
    # v5 글자로 품목을 하나도 찾지 못하면(v3에는 있는데) v3 결과를 유지함. 원문은 기록하지 않음
    def _full_reread(self, prepared, lines, v3_deadline, result):
        auxiliary = self.auxiliary
        if getattr(auxiliary, 'full_enabled', False) is not True:
            return dict(status='DISABLED', applied=False)
        try:
            full = auxiliary.reread_lines(prepared, lines, v3_deadline+auxiliary.full_budget)
        except Exception as error:
            logging.getLogger(__name__).warning('receipt full_aux failed: type=%s', type(error).__name__)
            full = dict(status='ERROR', regions=0, read=0, elapsedMs=0)
        logging.getLogger(__name__).info('receipt full_aux status=%s regions=%s read=%s elapsed_ms=%s',
                                         full['status'], full['regions'], full['read'], full['elapsedMs'])
        if full['status'] not in ('SUCCESS', 'PARTIAL') or not full['read']:
            return dict(full, applied=False)
        diagnostics = {}
        reparsed = parse_receipt(full['lines'], diagnostics)
        if not reparsed['items'] and result['items']:
            return dict(full, applied=False)
        if full['status'] == 'PARTIAL':
            reparsed['warnings'].append('보조 인식 시간이 부족해 일부 글자만 다시 읽었습니다. 상품명·수량을 원본과 비교해 확인해 주세요.')
        return dict(full, applied=True, result=reparsed, diagnostics=diagnostics)

    # 공용 잠금과 기존 시간 제한 안에서 좌표 포함 문자만 일시 처리함
    def recognize(self, image):
        worker = self.worker
        if not worker.ready:
            self.warmup()
            raise ServiceError(503, 'RECEIPT_002', '영수증 인식 준비 중입니다. 잠시 후 다시 시도해 주세요.')
        if not worker.lock.acquire(blocking=False):
            raise ServiceError(503, 'RECEIPT_002', '다른 영수증을 처리 중입니다. 잠시 후 다시 시도해 주세요.')
        started = time.perf_counter()
        try:
            if worker.process is None or worker.process.poll() is not None:
                self.close()
                raise ServiceError(503, 'RECEIPT_002', '영수증 인식 서비스를 사용할 수 없습니다.')
            images=[]
            prepared = prepare_receipt_image(image)
            for tile,offset in receipt_tiles(prepared):
                buffer=io.BytesIO()
                tile.save(buffer,format='PNG')
                images.append(dict(image=base64.b64encode(buffer.getvalue()).decode('ascii'),offset=offset))
            payload={'mode':'receipt','images':images}
            worker.process.stdin.write(json.dumps(payload) + '\n')
            worker.process.stdin.flush()
            budget=worker.timeout if isinstance(worker.timeout,(int,float)) else 8
            remaining=budget-(time.perf_counter()-started)
            if remaining<=0:
                raise queue.Empty
            message = worker.responses.get(timeout=remaining)
            if not isinstance(message,dict):
                self.close()
                raise ServiceError(503,'RECEIPT_002','영수증 OCR 응답을 확인하지 못했습니다.')
            if message.get('status') != 'SUCCESS':
                raise ServiceError(503, 'RECEIPT_002', '영수증의 글자를 읽지 못했습니다. 다시 촬영해 주세요.')
            diagnostics = {}
            parse_started=time.perf_counter()
            result = parse_receipt(message.get('lines'), diagnostics)
            parsing_ms=round((time.perf_counter()-parse_started)*1000,2)
            # 전체 재인식(OCR_AUX_FULL_ENABLED)이 성공하면 v5 글자로 다시 파싱한 결과를 쓰고 부분 재인식은 생략함
            full = self._full_reread(prepared, message.get('lines'), started+budget, result)
            if full['applied']:
                result, diagnostics = full['result'], full['diagnostics']
            # 보조 결과는 입고 수량을 바꾸지 않고 사용자 확인용 선택 필드로만 전달함
            targets = []
            if full['applied']:
                # v5가 이미 모든 글자 영역을 다시 읽었으므로 규격 부분 재인식은 하지 않음
                auxiliary = dict(status='FULL', candidates=[], regions=full['regions'], elapsedMs=full['elapsedMs'])
            else:
                try:
                    targets = unit_targets(message.get('lines', []), result['items']) if self.auxiliary.enabled else []
                    auxiliary = self.auxiliary.suggest(prepared, targets, started+budget-.1)
                    for candidate in auxiliary['candidates']:
                        candidate = dict(candidate)
                        index = candidate.pop('itemIndex')
                        reread = candidate.pop('reread', None)
                        # 깨진 규격을 보조 인식이 다시 읽었으면 입고 수량에 바로 넣고(출처 표시), 아니면 확인 후보로만 둠
                        if reread and apply_reread(result['items'][index], reread):
                            continue
                        if 'quantity' in candidate:
                            result['items'][index]['weightCandidate'] = candidate
                except Exception as error:
                    # 선택 보조 기능의 실패가 이미 성공한 v3 품목을 없애지 않게 함
                    auxiliary = dict(status='ERROR', candidates=[], regions=len(targets), elapsedMs=0)
                    logging.getLogger(__name__).warning('receipt unit_aux failed: type=%s', type(error).__name__)
            logging.getLogger(__name__).info('receipt unit_aux status=%s regions=%s candidates=%s elapsed_ms=%s',
                                            auxiliary['status'], auxiliary['regions'], len(auxiliary['candidates']), auxiliary['elapsedMs'])
            if targets and auxiliary['status'] not in ('SUCCESS', 'DISABLED'):
                result['warnings'].append('보조 단위 인식을 생략했습니다. 입고 수량·단위를 원본에서 직접 확인해 주세요.')
            metrics=message.get('metrics') or {}
            logging.getLogger(__name__).info(
                'receipt OCR fragments=%s rows=%s items=%s excluded_private_or_financial=%s nonfood=%s low_confidence=%s unmatched=%s',
                diagnostics['fragments'], diagnostics['rows'], len(result['items']),
                diagnostics['excluded_private_or_financial'], diagnostics['excluded_nonfood'],
                diagnostics['excluded_low_confidence'], diagnostics['unmatched_rows'])
            logging.getLogger(__name__).info('receipt image_source=%s image_input=%s tiles=%s ocr_ms=%s parsing_ms=%s truncated=%s',
                image.info.get('receipt_source_size',image.size),image.size,len(images),metrics.get('ocr_ms'),parsing_ms,metrics.get('truncated',False))
            if metrics.get('truncated'):
                result['warnings'].append('문자가 많아 일부 내용만 처리했습니다. 누락 품목을 확인하거나 나눠 촬영해 주세요.')
            result['elapsedMs'] = round((time.perf_counter() - started) * 1000)
            return result
        except queue.Empty:
            self.close()
            raise ServiceError(504, 'RECEIPT_003', '영수증 인식 시간이 초과되었습니다.') from None
        except (OSError, ValueError):
            self.close()
            raise ServiceError(503, 'RECEIPT_002', '영수증 인식에 실패했습니다. 다시 시도해 주세요.') from None
        finally:
            worker.lock.release()
