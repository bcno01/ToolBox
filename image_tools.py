"""画像のフォーマット変換・拡大縮小をまとめたロジック（Pillow経由）"""
from __future__ import annotations

from pathlib import Path

from PIL import Image

RESAMPLE = Image.LANCZOS

IMAGE_OUTPUT_FORMATS = ["png", "jpg", "webp", "bmp", "gif", "tiff"]
QUALITY_FORMATS = {"jpg", "webp"}  # 画質(quality)指定が意味を持つ形式

_PIL_FORMAT = {
    "png": "PNG", "jpg": "JPEG", "webp": "WEBP",
    "bmp": "BMP", "gif": "GIF", "tiff": "TIFF",
}
_NO_ALPHA_FORMATS = {"JPEG", "BMP"}  # アルファチャンネルを扱えない形式


class ImageConversionError(Exception):
    pass


class ResizeError(Exception):
    pass


def _save(image: Image.Image, output_path: Path, pil_format: str, quality: int | None) -> None:
    if pil_format in _NO_ALPHA_FORMATS and image.mode in ("RGBA", "P", "LA"):
        image = image.convert("RGB")
    save_kwargs = {"quality": quality} if quality is not None else {}
    image.save(output_path, format=pil_format, **save_kwargs)


def convert_image(
    input_path: Path,
    output_dir: Path,
    output_format: str,
    quality: int | None = None,
) -> Path:
    output_path = output_dir / f"{input_path.stem}.{output_format}"
    pil_format = _PIL_FORMAT[output_format]
    quality = quality if output_format in QUALITY_FORMATS else None
    try:
        with Image.open(input_path) as image:
            _save(image, output_path, pil_format, quality)
    except Exception as e:
        raise ImageConversionError(f"{input_path.name}: {e}") from e
    return output_path


def _resize_and_save(
    image: Image.Image,
    input_path: Path,
    output_dir: Path,
    new_size: tuple[int, int],
    output_format: str,
    quality: int | None,
) -> Path:
    width, height = new_size
    resized = image.resize((max(1, width), max(1, height)), RESAMPLE)

    pil_format = _PIL_FORMAT[output_format]
    output_path = output_dir / f"{input_path.stem}_resized.{output_format}"
    _save(resized, output_path, pil_format, quality if output_format in QUALITY_FORMATS else None)
    return output_path


def resize_by_percent(
    input_path: Path,
    output_dir: Path,
    percent: float,
    output_format: str,
    quality: int | None = None,
) -> Path:
    try:
        with Image.open(input_path) as image:
            w, h = image.size
            new_size = (round(w * percent / 100), round(h * percent / 100))
            return _resize_and_save(image, input_path, output_dir, new_size, output_format, quality)
    except Exception as e:
        raise ResizeError(f"{input_path.name}: {e}") from e


def resize_to_size(
    input_path: Path,
    output_dir: Path,
    width: int,
    height: int,
    keep_aspect: bool,
    output_format: str,
    quality: int | None = None,
) -> Path:
    try:
        with Image.open(input_path) as image:
            w, h = image.size
            if keep_aspect:
                new_size = (width, round(h * (width / w)))
            else:
                new_size = (width, height)
            return _resize_and_save(image, input_path, output_dir, new_size, output_format, quality)
    except Exception as e:
        raise ResizeError(f"{input_path.name}: {e}") from e
