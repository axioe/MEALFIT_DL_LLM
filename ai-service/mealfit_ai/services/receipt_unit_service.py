"""상품명·가격 좌표가 확인된 단위만 별도 v5 워커로 재검토함."""
import atexit
import base64
import io
import json
import math
import os
import queue
import re
import subprocess
import threading
import time
from decimal import Decimal
from pathlib import Path

from mealfit_ai.services.label_ocr_service import LabelOcrService
from mealfit_ai.services.receipt_parser import TRIPLE, WEIGHT, inventory_number, product_name_parts, receipt_ingredient, strip_product_codes

# 상품명 뒤 규격이 깨진 꼴: 1나(1L), 15<9(1.5kg), 60인은(600g)처럼 숫자로 시작해 짧은 오인식 문자가 붙은 경우
BROKEN_TAIL = re.compile(r'\d[\d.,]{0,4}(?:[^\d\s가-힣]\d{0,2})?[가-힣]{0,2}')
REREAD_LIMIT = 8


# 유효한 OCR 좌표만 받아 가격 열의 숫자를 상품명과 구분함
def fragment_bounds(line):
    points = line.get('box')
    if (not isinstance(points, list) or len(points) != 4
            or any(not isinstance(p, list) or len(p) != 2
                   or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in p) for p in points)):
        return None
    xs, ys = zip(*points)
    bounds = min(xs), min(ys), max(xs), max(ys)
    return bounds if bounds[2] > bounds[0] >= 0 and bounds[3] > bounds[1] >= 0 else None


# 같은 행 우측 가격이 검산되고 수량 미확정인 상품만 최대 네 영역으로 제한함
def unit_targets(lines, items):
    targets = []
    used = set()
    for line in lines[:512]:
        if not isinstance(line, dict):
            continue
        box = fragment_bounds(line)
        text = line.get('text', '')
        score = line.get('confidence', 0)
        match = re.fullmatch(r'(.*[가-힣])\s*(\d{2,4})9', text) if isinstance(text, str) else None
        if match and not (50 <= int(match.group(2)) <= 3000 and int(match.group(2)) % 10 == 0
                          and receipt_ingredient(match.group(1), score if isinstance(score, (int, float)) else 0)):
            match = None
        broken = re.fullmatch(r'(.*?[가-힣])\s*(\d.*)', text) if isinstance(text, str) and not match else None
        if not box or not (match or broken) or not isinstance(score, (int, float)) or not math.isfinite(score) or not .5 <= score <= 1:
            continue
        mass = None
        if match:
            name, mass = match.group(1), int(match.group(2))
        else:
            # 숫자만 이어진 상품코드(감자50099)나 정상 규격은 재인식 대상이 아님
            name, tail = broken.groups()
            nine = re.fullmatch(r'(\d{2,4})9', tail)
            nine = nine and 50 <= int(nine.group(1)) <= 3000 and int(nine.group(1)) % 10 == 0
            # 숫자만 남은 꼬리는 단위가 빠진 짧은 규격(서울우유1)만 대상으로 하고 긴 숫자(상품코드)는 제외함
            digits_only = re.fullmatch(r'[\d.,]+', tail)
            if not BROKEN_TAIL.fullmatch(tail) or (digits_only and not nine and len(tail) > 3) or WEIGHT.search(tail):
                continue
        clean = product_name_parts(strip_product_codes(text), score)['cleanedProductName']
        clean = re.sub(r'^\s*\d{1,3}[.)]?\s+', '', clean)
        matches = [i for i, item in enumerate(items) if item['productName'] == clean
                   and item.get('quantity') is None and item.get('unit') is None]
        if len(matches) != 1 or matches[0] in used:
            continue
        right = []
        for other in lines:
            if not isinstance(other, dict):
                continue
            other_box = fragment_bounds(other)
            if (other_box and other_box[0] > box[2]
                    and abs((other_box[1]+other_box[3]-box[1]-box[3])/2)
                    <= min(box[3]-box[1], other_box[3]-other_box[1])*.45):
                right.append((other_box[0], other.get('text', '')))
        prices = TRIPLE.fullmatch('상품 '+' '.join(value for _, value in sorted(right)))
        if prices:
            _, each, count, total = prices.groups()
            each, count, total = [Decimal(v.replace(',', '')) for v in (each, count, total)]
            if not (each > 0 and count == count.to_integral_value() and 0 < count <= 99 and each*count == total):
                continue
        # 단가·금액이 다음 줄에 있는 두 줄 표는 파서가 검산한 구매 수량이 있을 때만 대상으로 삼음
        elif items[matches[0]].get('purchaseQuantity') is None:
            continue
        used.add(matches[0])
        target = dict(itemIndex=matches[0], box=box, name=name, digits=re.sub(r'\D', '', text[len(name):]))
        if mass is not None:
            target['quantity'] = str(mass)
        targets.append(target)
        if len(targets) == REREAD_LIMIT:
            break
    return targets


# 보조 인식이 같은 상품명 + 하나의 정상 규격으로 읽고, 숫자가 원래 인식과 앞부분이 일치할 때만 재인식 규격을 인정함
def reread_weight(target, text, score):
    if not target.get('name') or not isinstance(text, str) or not .9 <= score <= 1:
        return None
    weights = list(WEIGHT.finditer(text))
    if len(weights) != 1 or weights[0].end() != len(text.rstrip()):
        return None
    name = re.sub(r'\s+', '', text[:weights[0].start()])
    if name != re.sub(r'\s+', '', target['name']):
        return None
    digits, observed = target.get('digits', ''), re.sub(r'\D', '', weights[0].group(1))
    if not digits or not observed or not (digits.startswith(observed) or observed.startswith(digits)):
        return None
    net = inventory_number(Decimal(weights[0].group(1).replace(',', '')))
    unit = {'kg': 'kg', 'g': 'g', 'ml': 'mL', 'l': 'L', '리터': 'L'}[weights[0].group(2).lower()]
    return dict(netQuantity=net, netUnit=unit, productName=' '.join(text[:weights[0].start()].split()), textConfidence=score) if net else None


# 구매 수량이 검산된 품목에만 재인식 규격 × 구매 수량을 입고 수량으로 넣고 출처를 표시함 (사용자가 화면에서 확인·수정)
def apply_reread(item, reread):
    purchase = item.get('purchaseQuantity')
    if purchase is None or item.get('quantity') is not None:
        return False
    quantity = inventory_number(Decimal(reread['netQuantity'])*Decimal(purchase))
    if quantity is None:
        return False
    item.update(productName=reread['productName'], quantity=quantity, unit=reread['netUnit'], netQuantity=reread['netQuantity'],
                netUnit=reread['netUnit'], quantityStatus='PROPOSED', quantitySource='V5_REREAD')
    item.pop('weightCandidate', None)
    return True


class ReceiptUnitService(LabelOcrService):
    # 기존 준비·재시도 규칙을 재사용하되 보조 워커와 잠금은 분리함
    def __init__(self, config):
        directory = config.get('OCR_AUX_REC_MODEL_DIR', '')
        super().__init__({**config, 'OCR_REC_MODEL_DIR': directory, 'OCR_DET_MODEL_DIR': directory})
        self.enabled = config.get('OCR_AUX_ENABLED') is True and bool(directory)

    # 기능이 켜졌을 때만 요청 밖에서 보조 모델을 준비함
    def warmup(self):
        if self.enabled:
            super().warmup()

    # 다운로드 없이 로컬 한국어 v5 인식기만 별도 프로세스로 실행함
    def _start(self):
        if self.process is not None and self.process.poll() is None:
            return
        environment = os.environ.copy()
        environment.update(MEALFIT_AUX_REC_DIR=self.rec_dir, PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK='True',
                           DISABLE_MODEL_SOURCE_CHECK='True', OMP_NUM_THREADS='2', MKL_NUM_THREADS='2', CUDA_VISIBLE_DEVICES='')
        self.process = subprocess.Popen([self.python, '-u', str(Path(__file__).with_name('receipt_unit_worker.py'))],
                                        env=environment, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                        text=True, encoding='utf-8', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        self.responses = queue.Queue(maxsize=2)
        threading.Thread(target=self._read_responses, args=(self.process, self.responses), daemon=True).start()
        if not self.cleanup_registered:
            atexit.register(self.close)
            self.cleanup_registered = True

    # 보조 워커 정리가 v3 응답 제한 시간을 소모하지 않도록 분리함
    def close(self):
        process, self.process = self.process, None
        self.ready = False
        self.responses = None
        if process is not None:
            threading.Thread(target=self._dispose, args=(process,), daemon=True).start()

    # 분리한 이전 프로세스만 종료해 새 워커 응답과 섞이지 않게 함
    @staticmethod
    def _dispose(process):
        try:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=1)
        except (OSError, subprocess.TimeoutExpired):
            pass
        finally:
            for stream in (process.stdin, process.stdout):
                if stream is not None:
                    try:
                        stream.close()
                    except OSError:
                        pass

    # 생략·실패를 포함한 보조 처리 시간을 원문 없이 측정함
    def suggest(self, image, targets, deadline):
        started = time.perf_counter()
        result = self._suggest(image, targets, deadline)
        result['elapsedMs'] = round((time.perf_counter()-started)*1000)
        return result

    # 남은 요청 시간과 1초 보조 예산 안에서만 재인식하고 실패하면 빈 후보를 반환함
    def _suggest(self, image, targets, deadline):
        result = dict(status='DISABLED' if not self.enabled else 'SKIPPED', candidates=[], regions=0, elapsedMs=0)
        if not self.enabled or not targets:
            return result
        if not self.ready:
            self.warmup()
            return {**result, 'status': 'UNAVAILABLE'}
        if deadline-time.perf_counter() < .15 or not self.lock.acquire(blocking=False):
            return result
        started = time.perf_counter()
        try:
            if self.process is None or self.process.poll() is not None:
                self.close()
                return {**result, 'status': 'UNAVAILABLE'}
            crops = []
            for target in targets[:REREAD_LIMIT]:
                x1, y1, x2, y2 = target['box']
                if x1 >= image.width or y1 >= image.height or y2-y1 > 280:
                    return result
                crop = image.crop((max(0, int(x1)-4), max(0, int(y1)-4), min(image.width, int(x2)+4), min(image.height, int(y2)+4)))
                buffer = io.BytesIO()
                crop.save(buffer, format='PNG')
                crops.append(dict(image=base64.b64encode(buffer.getvalue()).decode('ascii')))
            remaining = min(1-(time.perf_counter()-started), deadline-time.perf_counter()-.05)
            if remaining <= .05:
                return result
            self.process.stdin.write(json.dumps(dict(crops=crops))+'\n')
            self.process.stdin.flush()
            message = self.responses.get(timeout=remaining)
            if not isinstance(message, dict) or message.get('status') != 'SUCCESS' or not isinstance(message.get('results'), list):
                self.close()
                return {**result, 'status': 'ERROR'}
            if len(message['results']) != len(crops):
                self.close()
                return {**result, 'status': 'ERROR'}
            candidates = []
            for target, observed in zip(targets, message['results']):
                score, text = observed.get('confidence'), observed.get('text')
                if (isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score)
                        or not .8 <= score <= 1 or not isinstance(text, str) or len(text) > 256):
                    continue
                text = ' '.join(text.split())
                reread = reread_weight(target, text, score)
                if target.get('quantity') and re.search(r'(?<![\d.])'+re.escape(target['quantity'])+r'\s*g(?![A-Za-z])', text, re.I):
                    candidate = dict(itemIndex=target['itemIndex'], quantity=target['quantity'], unit='g',
                                     textConfidence=score, source='V5_CONTEXT', scope='PACKAGE_WEIGHT', requiresConfirmation=True)
                    if reread:
                        candidate['reread'] = reread
                    candidates.append(candidate)
                elif reread:
                    candidates.append(dict(itemIndex=target['itemIndex'], reread=reread))
            return dict(status='SUCCESS', candidates=candidates, regions=len(crops), elapsedMs=round((time.perf_counter()-started)*1000))
        except queue.Empty:
            self.close()
            return {**result, 'status': 'TIMEOUT', 'regions': len(targets[:4])}
        except (OSError, ValueError, TypeError, AttributeError):
            self.close()
            return {**result, 'status': 'ERROR'}
        finally:
            self.lock.release()
