"""QRコードの生成・読み取りロジック"""
from __future__ import annotations

from pathlib import Path

import qrcode
from PIL import Image
from pyzbar.pyzbar import decode as _zbar_decode

QR_BORDER = 4
QR_MIN_MODULES = 21  # QRコード最小バージョン(version 1)のモジュール数

# (表示名, box_size)。実際の画像サイズは文字数に応じて大きくなるため、
# ここでの px 表示は「これ以上になる」目安（最小バージョン基準）
QR_SIZE_STEPS = [
    ("小", 6),
    ("中", 10),
    ("大", 14),
]

SAVE_FORMATS = {
    "PNG": (".png", "PNG"),
    "JPEG": (".jpg", "JPEG"),
    "BMP": (".bmp", "BMP"),
    "GIF": (".gif", "GIF"),
    "WEBP": (".webp", "WEBP"),
}


def qr_size_label(name: str, box_size: int) -> str:
    """サイズ選択肢に概算ピクセル数を添えたラベルを作る"""
    approx_px = box_size * (QR_MIN_MODULES + QR_BORDER * 2)
    return f"{name}（約{approx_px}px〜）"


def generate_qr_image(data: str, box_size: int = 10, border: int = QR_BORDER) -> Image.Image:
    """入力文字列からQRコード画像を生成する"""
    qr = qrcode.QRCode(
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=box_size,
        border=border,
    )
    qr.add_data(data)
    qr.make(fit=True)
    return qr.make_image(fill_color="black", back_color="white").convert("RGB")


def save_qr_image(image: Image.Image, path: Path, image_format: str | None = None) -> None:
    if image_format in ("JPEG", "BMP") and image.mode != "RGB":
        image = image.convert("RGB")
    image.save(path, format=image_format)


def decode_qr_image(image: Image.Image) -> list[str]:
    """画像に含まれるQR/バーコードを読み取り、検出できた文字列のリストを返す"""
    return [result.data.decode("utf-8", errors="replace") for result in _zbar_decode(image)]
