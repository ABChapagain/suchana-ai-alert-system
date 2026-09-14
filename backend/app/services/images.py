import io
import warnings
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError
from starlette.concurrency import run_in_threadpool


def normalize_image(raw: bytes) -> bytes:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as image:
                if image.format not in {"JPEG", "PNG"} or image.width * image.height > 16_000_000:
                    raise HTTPException(
                        415, "Only JPEG/PNG images up to 16 megapixels are supported"
                    )
                image.load()
                output = io.BytesIO()
                image.convert("RGB").save(output, "JPEG", quality=90)
                return output.getvalue()
    except (
        UnidentifiedImageError,
        OSError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
        ValueError,
    ) as exc:
        raise HTTPException(415, "Invalid image") from exc


async def read_image(upload: UploadFile, max_bytes: int) -> bytes:
    try:
        if upload.content_type not in {"image/jpeg", "image/png"}:
            raise HTTPException(415, "Only JPEG and PNG uploads are accepted")
        raw = await upload.read(max_bytes + 1)
        if len(raw) > max_bytes:
            raise HTTPException(413, "Image exceeds upload limit")
        return await run_in_threadpool(normalize_image, raw)
    finally:
        await upload.close()


async def save_image(data: bytes, directory: Path) -> str:
    filename = f"{uuid4().hex}.jpg"
    path = directory / filename
    try:
        await run_in_threadpool(path.write_bytes, data)
    except OSError as exc:
        path.unlink(missing_ok=True)
        raise HTTPException(503, "Image storage unavailable") from exc
    return filename
