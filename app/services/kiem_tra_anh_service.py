"""Xác minh URL ảnh ngoài mà app Android (Coil/OkHttp) tải và giải mã được.

Một số nguồn vẫn trả về URL nhưng app không hiển thị được: Wikimedia chặn User-Agent mặc định của
OkHttp (403), lookaside.fbsbx.com trả 200 kèm trang HTML. Vì vậy phải tải thử bằng đúng User-Agent
của app và đọc magic bytes, không tin vào mã 200 hay Content-Type.
"""
import httpx

from app.core.han_thu_thap import timeout_ngoai

OK = "ok"
HONG = "hong"  # chắc chắn không dùng được
TAM_THOI = "tam_thoi"  # lỗi mạng/máy chủ: chưa kết luận được, không được xoá dữ liệu vì lý do này

_UA_APP = "okhttp/4.12.0"  # bản OkHttp mà Coil 2.7 dùng
_TIMEOUT_GIAY = 6.0
_SO_BYTE_DAU = 32


def _la_anh(dau: bytes) -> bool:
    """JPEG, PNG, GIF, WebP: các định dạng giải mã được trên mọi phiên bản Android."""
    return (
        dau.startswith((b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n", b"GIF8"))
        or (dau[:4] == b"RIFF" and dau[8:12] == b"WEBP")
    )


def kiem_tra(url: str, timeout: float = _TIMEOUT_GIAY, khi_qua_han: str = TAM_THOI) -> str:
    """Trả OK, HONG hoặc TAM_THOI. Không ném lỗi. Chỉ nhận https vì bản release chặn cleartext."""
    if not url.startswith("https://"):
        return HONG
    dau = b""
    try:
        with httpx.stream(
            "GET",
            url,
            headers={"User-Agent": _UA_APP, "Accept-Encoding": "identity"},
            timeout=timeout_ngoai(timeout),
            follow_redirects=True,
        ) as r:
            if r.status_code == 429 or r.status_code >= 500:
                return TAM_THOI
            if r.status_code != 200:
                return HONG
            for khoi in r.iter_raw():
                dau += khoi
                if len(dau) >= _SO_BYTE_DAU:
                    break
    except httpx.InvalidURL:
        return HONG
    except httpx.ReadTimeout:  # đã kết nối được nhưng không trả dữ liệu
        return khi_qua_han
    except httpx.HTTPError:
        return TAM_THOI
    return OK if _la_anh(dau) else HONG
