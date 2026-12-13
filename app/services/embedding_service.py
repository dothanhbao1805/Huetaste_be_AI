"""Embedding văn bản của Gemini cho chỉ mục ẩm thực và truy vấn chatbot."""

import math
import struct
from typing import Any

import httpx

from app.core.config import settings
from app.core.exceptions import ExternalServiceError

MODEL = "gemini-embedding-001"
SO_CHIEU = 768
PHIEN_BAN = f"{MODEL}:{SO_CHIEU}"
DINH_DANG_VECTOR = struct.Struct(f"<{SO_CHIEU}f")
_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}"


def _request(van_ban: str, task_type: str) -> dict[str, Any]:
    return {
        "model": f"models/{MODEL}",
        "taskType": task_type,
        "content": {"parts": [{"text": van_ban}]},
        "outputDimensionality": SO_CHIEU,
    }


def _vector(embedding: dict[str, Any]) -> tuple[float, ...]:
    values = tuple(float(v) for v in embedding["values"])
    norm = math.hypot(*values)
    if len(values) != SO_CHIEU or not norm or not math.isfinite(norm):
        raise ValueError("Vector embedding không hợp lệ")
    return tuple(v / norm for v in values)


def _post(method: str, body: dict[str, Any], timeout: float) -> Any:
    if not settings.GEMINI_API_KEY:
        raise ExternalServiceError("Chưa cấu hình Gemini cho embedding", "RAG_EMBEDDING_KHONG_KHA_DUNG")
    response = httpx.post(
        f"{_URL}:{method}",
        headers={"x-goog-api-key": settings.GEMINI_API_KEY},
        json=body,
        timeout=timeout,
    )
    response.raise_for_status()
    return response.json()


def truy_van(van_ban: str) -> tuple[float, ...]:
    try:
        data = _post("embedContent", _request(van_ban, "RETRIEVAL_QUERY"), settings.RAG_TIMEOUT_GIAY)
        return _vector(data["embedding"])
    except (httpx.HTTPError, KeyError, TypeError, ValueError, OverflowError) as exc:
        raise ExternalServiceError("Không tạo được embedding truy vấn", "RAG_EMBEDDING_KHONG_KHA_DUNG") from exc


def tai_lieu(van_ban: list[str]) -> list[bytes]:
    if not van_ban:
        return []
    try:
        requests = [_request(v, "RETRIEVAL_DOCUMENT") for v in van_ban]
        data = _post("batchEmbedContents", {"requests": requests}, settings.HTTP_TIMEOUT_GIAY)
        vectors = data["embeddings"]
        if len(vectors) != len(van_ban):
            raise ValueError("Số vector không khớp số tài liệu")
        return [DINH_DANG_VECTOR.pack(*_vector(v)) for v in vectors]
    except (httpx.HTTPError, KeyError, TypeError, ValueError, OverflowError) as exc:
        raise ExternalServiceError("Không tạo được embedding tài liệu", "RAG_EMBEDDING_KHONG_KHA_DUNG") from exc
