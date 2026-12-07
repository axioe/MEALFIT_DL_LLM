from dataclasses import dataclass

from fastapi import Request
from starlette.datastructures import UploadFile

from mealfit_ai.errors import ServiceError
from mealfit_ai.services.ingredient_classifier import MAX_IMAGE_BYTES


@dataclass(frozen=True)
class ImageUpload:
    raw: bytes
    filename: str
    mimetype: str


async def single_image(request: Request):
    """multipart의 image 파일 한 장만 읽는다 (Depends로 사용). 다른 필드가 있거나 형식이 틀리면 None.
    파일은 요청 처리 중에만 메모리에서 쓰고 저장하지 않는다 (D16)."""
    try:
        form = await request.form()
    except ServiceError:  # 본문 크기 초과(413)는 그대로 알린다
        raise
    except Exception:  # multipart 형식 오류도 '이미지 한 장' 입력 오류로 안내한다
        return None
    try:
        items = form.multi_items()
        files = [value for key, value in items if isinstance(value, UploadFile)]
        if len(items) != 1 or len(files) != 1 or items[0][0] != 'image':
            return None
        upload = files[0]
        raw = await upload.read(MAX_IMAGE_BYTES + 1)
        mimetype = (upload.content_type or 'application/octet-stream').split(';', 1)[0].strip()
        return ImageUpload(raw, upload.filename or '', mimetype)
    finally:
        await form.close()
