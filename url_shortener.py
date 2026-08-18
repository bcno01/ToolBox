"""URL短縮のロジック"""
from __future__ import annotations

import re

import requests

ISGD_API = "https://is.gd/create.php"
VGD_API = "https://v.gd/create.php"
TINYURL_API = "https://tinyurl.com/api-create.php"

# (APIのURL, format=simpleが必要か)。is.gd/v.gdは同じ運営元・共通基盤のため
# 同時に落ちることがあるので、系列の異なるTinyURLも3段目のフォールバックにする。
# いずれも中間の確認ページを挟まず、常にリンク先へ直接301リダイレクトする。
_PROVIDERS = [
    (ISGD_API, True),
    (VGD_API, True),
    (TINYURL_API, False),
]

_DOMAIN_LIKE_RE = re.compile(r"^[^\s]+\.[^\s]{2,}$")

# プロバイダの応答/例外を大まかな原因に分類し、ユーザー向けの分かりやすい文言に変換する
_FRIENDLY_MESSAGES = {
    "invalid_url": "指定されたURLの形式が正しくないようです。URLを確認してください。",
    "network": "インターネットに接続できませんでした。通信環境を確認して、もう一度お試しください。",
    "service": "URL短縮サービスが混み合っているか、一時的に利用できない状態のようです。しばらく時間をおいて再度お試しください。",
}


class ShortenError(Exception):
    """URL短縮に失敗した場合の例外。メッセージはユーザー向けの分かりやすい日本語。"""


def normalize_url(url: str) -> str:
    """スキームが無ければ https:// を補う"""
    url = url.strip()
    if url and not url.lower().startswith(("http://", "https://")):
        url = f"https://{url}"
    return url


def looks_like_url(text: str) -> bool:
    """クリップボードの中身などが、URLらしき文字列かどうかの簡易判定"""
    text = text.strip()
    if not text or len(text) > 500 or any(c.isspace() for c in text):
        return False
    if text.lower().startswith(("http://", "https://")):
        return True
    return bool(_DOMAIN_LIKE_RE.match(text))


def _attempt(api_url: str, url: str, use_format_param: bool, timeout: float) -> tuple[str | None, str | None]:
    """1つのプロバイダで試す。成功したら(短縮URL, None)、失敗したら(None, 原因カテゴリ)を返す"""
    params = {"url": url}
    if use_format_param:
        params["format"] = "simple"

    try:
        response = requests.get(api_url, params=params, timeout=timeout)
    except requests.RequestException:
        return None, "network"

    body = response.text.strip()
    if response.ok and body.startswith("http"):
        return body, None

    if "valid url" in body.lower():
        return None, "invalid_url"
    return None, "service"


def shorten_url(url: str, timeout: float = 10.0) -> str:
    """is.gd → v.gd → TinyURL の順にフォールバックしながらURLを短縮する"""
    categories = []
    for api_url, use_format_param in _PROVIDERS:
        result, category = _attempt(api_url, url, use_format_param, timeout)
        if result is not None:
            return result
        categories.append(category)

    if "invalid_url" in categories:
        message = _FRIENDLY_MESSAGES["invalid_url"]
    elif all(c == "network" for c in categories):
        message = _FRIENDLY_MESSAGES["network"]
    else:
        message = _FRIENDLY_MESSAGES["service"]
    raise ShortenError(message)
