import httpx
import pytest
from sqlalchemy import delete, select

from app.core.config import settings
from app.core.exceptions import ExternalServiceError
from app.models import MonAnNguyenLieu, VectorNoiDung
from app.repositories import dia_diem_repo
from app.services import embedding_service, rag_service
from tests.du_lieu_mau import tao_du_lieu


def vector_mau(dau: float = 1.0, sau: float = 0.0) -> tuple[float, ...]:
    return (dau, sau, *((0.0,) * (embedding_service.SO_CHIEU - 2)))


@pytest.fixture()
def rag_bat(monkeypatch):
    monkeypatch.setattr(settings, "RAG_BAT", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "key-gia")
    monkeypatch.setattr(settings, "RAG_NGUONG_DIEM", 0.6)


def test_embedding_gemini_khac_task_va_chuan_hoa(monkeypatch, rag_bat):
    cuoc_goi = []
    gia_tri = list(vector_mau(3.0, 4.0))

    def post(url, *, headers, json, timeout):
        cuoc_goi.append((url, headers, json, timeout))
        embedding = {"values": gia_tri}
        body = {"embedding": embedding} if url.endswith(":embedContent") else {"embeddings": [embedding] * 2}
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))

    monkeypatch.setattr(embedding_service.httpx, "post", post)
    assert embedding_service.truy_van("món nước Huế")[:2] == pytest.approx((0.6, 0.8))
    vectors = embedding_service.tai_lieu(["Bún bò Huế", "Bánh bèo"])
    assert len(vectors) == 2
    assert embedding_service.DINH_DANG_VECTOR.unpack(vectors[0])[:2] == pytest.approx((0.6, 0.8))
    url, headers, query, timeout = cuoc_goi[0]
    assert url.endswith(f"/{embedding_service.MODEL}:embedContent")
    assert headers == {"x-goog-api-key": "key-gia"}
    assert query["taskType"] == "RETRIEVAL_QUERY" and timeout == settings.RAG_TIMEOUT_GIAY
    assert query["content"]["parts"] == [{"text": "món nước Huế"}]
    url, _, doc, _ = cuoc_goi[1]
    assert url.endswith(":batchEmbedContents")
    assert [r["taskType"] for r in doc["requests"]] == ["RETRIEVAL_DOCUMENT"] * 2
    assert all(r["outputDimensionality"] == embedding_service.SO_CHIEU for r in doc["requests"])


@pytest.mark.parametrize("values", [[], [0.0] * 768, [float("inf")] * 768])
def test_embedding_tu_choi_vector_khong_hop_le(monkeypatch, rag_bat, values):
    monkeypatch.setattr(embedding_service, "_post", lambda *_: {"embedding": {"values": values}})
    with pytest.raises(ExternalServiceError, match="Không tạo được embedding truy vấn"):
        embedding_service.truy_van("bún bò")


def test_dong_bo_chi_muc_khoi_tao_cap_nhat_va_an_sau_khi_lap(db_session, monkeypatch, rag_bat):
    du_lieu = tao_du_lieu(db_session)
    bun_bo, banh_beo, quan = (du_lieu[k] for k in ("bun_bo", "banh_beo", "gan"))
    mon_an = du_lieu["bi_an"]
    monkeypatch.setattr(rag_service, "_CO_LO", 2)
    van_ban = []

    def embedding(documents):
        van_ban.extend(documents)
        return [embedding_service.DINH_DANG_VECTOR.pack(*vector_mau()) for _ in documents]

    monkeypatch.setattr(embedding_service, "tai_lieu", embedding)
    monkeypatch.setattr(embedding_service, "truy_van", lambda _: vector_mau())
    assert rag_service.dong_bo(db_session)["da_luu"] == 5
    assert len(van_ban) == 5
    assert all(mon_an.tenMon not in s for s in van_ban)
    assert any("Bún bò Huế" in s and "Thịt bò" in s and "Cay" in s for s in van_ban)
    assert any(quan.tenDiaDiem in s and "Bánh bèo" in s for s in van_ban)
    assert rag_service.dong_bo(db_session)["khong_doi"] == 5
    assert len(van_ban) == 5

    db_session.execute(
        delete(MonAnNguyenLieu).where(MonAnNguyenLieu.idMonAn == bun_bo.idMonAn)
    )
    dia_diem_repo.unlink_mon(db_session, banh_beo.idMonAn, quan.idDiaDiem)
    banh_beo.trangThai = "hidden"
    db_session.commit()
    assert banh_beo.idMonAn not in rag_service.tim(db_session, "mon_an", "bánh có tôm", 5)
    assert rag_service.dong_bo(db_session)["da_luu"] == 3
    assert len(db_session.scalars(select(VectorNoiDung)).all()) == 4
    assert any(quan.tenDiaDiem in s and "Bánh bèo" not in s for s in van_ban[5:])
    assert any(bun_bo.tenMon in s and "Thịt bò" not in s for s in van_ban[5:])


def test_worker_thu_lai_lo_loi_va_kiem_tra_noi_dung_vua_doi(db_session, monkeypatch, rag_bat):
    du_lieu = tao_du_lieu(db_session)
    mon = du_lieu["bun_bo"]
    vectors = embedding_service.DINH_DANG_VECTOR.pack(*vector_mau())
    lan_goi = 0

    def embedding(documents):
        nonlocal lan_goi
        lan_goi += 1
        if lan_goi == 1:
            raise ExternalServiceError("Gemini lỗi tạm thời")
        if lan_goi == 2:
            mon.moTa = "Mô tả mới trong lúc tạo vector"
            db_session.commit()
        return [vectors] * len(documents)

    monkeypatch.setattr(embedding_service, "tai_lieu", embedding)
    with pytest.raises(ExternalServiceError):
        rag_service.dong_bo(db_session)
    assert db_session.scalars(select(VectorNoiDung)).all() == []
    assert rag_service.dong_bo(db_session)["thay_doi_khi_dong_bo"] == 1
    assert db_session.scalar(select(VectorNoiDung).where(VectorNoiDung.idMonAn == mon.idMonAn)) is None
    assert rag_service.dong_bo(db_session)["da_luu"] == 1


def test_xep_hang_gioi_han_loc_model_va_vector_hong(db_session, monkeypatch, rag_bat):
    du_lieu = tao_du_lieu(db_session)
    bun_bo, banh_beo, che = (du_lieu[k] for k in ("bun_bo", "banh_beo", "che_chay"))
    dinh_dang = embedding_service.DINH_DANG_VECTOR
    db_session.add_all([
        VectorNoiDung(idMonAn=bun_bo.idMonAn, maBam="a", model=embedding_service.PHIEN_BAN,
                      vector=dinh_dang.pack(*vector_mau(0.8, 0.6))),
        VectorNoiDung(idMonAn=banh_beo.idMonAn, maBam="b", model=embedding_service.PHIEN_BAN,
                      vector=dinh_dang.pack(*vector_mau())),
        VectorNoiDung(idMonAn=che.idMonAn, maBam="c", model="model-cu", vector=dinh_dang.pack(*vector_mau())),
    ])
    db_session.commit()
    monkeypatch.setattr(embedding_service, "truy_van", lambda _: vector_mau())
    assert rag_service.tim(db_session, "mon_an", "tìm món Huế", 1) == [banh_beo.idMonAn]
    assert rag_service.tim(db_session, "mon_an", "tìm món Huế", 5) == [banh_beo.idMonAn, bun_bo.idMonAn]

    bo = db_session.scalar(select(VectorNoiDung).where(VectorNoiDung.idMonAn == bun_bo.idMonAn))
    bo.vector = b"loi"
    db_session.commit()
    assert rag_service.tim(db_session, "mon_an", "tìm món Huế", 5) == [banh_beo.idMonAn]
