import copy
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.core.exceptions import ExternalServiceError
from app.models import CuocTroChuyen, GoiY, TinNhan
from app.repositories import dia_diem_repo
from app.services import embedding_service, gemini_service, ngu_canh_service, rag_service, thoi_tiet_service
from app.services import tro_chuyen_service
from tests.conftest import auth_header
from tests.du_lieu_mau import tao_du_lieu

URL = "/api/v1/tro-chuyen"


@pytest.fixture(autouse=True)
def co_dinh_ngu_canh(monkeypatch):
    monkeypatch.setattr(settings, "RAG_BAT", False)
    monkeypatch.setattr(thoi_tiet_service, "lay_thoi_tiet", lambda *_: {"nhietDo": 20.0, "thoiTiet": "lanh"})
    monkeypatch.setattr(ngu_canh_service, "la_ngay_ram", lambda d: False)


@pytest.fixture()
def du_lieu(db_session):
    return tao_du_lieu(db_session)


@pytest.fixture(params=[False, True], ids=["vong-lap", "langgraph"])
def gia_gemini(monkeypatch, request):
    """Kịch bản: mỗi phần tử là parts của một lần gọi chat; lưu lại đối số (deepcopy) để kiểm tra."""
    monkeypatch.setattr(settings, "CHAT_LANGGRAPH_BAT", request.param)

    class Gia:
        def __init__(self):
            self.kich_ban: list = []
            self.cuoc_goi: list[dict] = []

    gia = Gia()

    def _chat(system_instruction, contents, tools=None, **kw):
        gia.cuoc_goi.append(
            {"system": system_instruction, "contents": copy.deepcopy(contents), "tools": tools}
        )
        kq = gia.kich_ban.pop(0)
        if isinstance(kq, Exception):
            raise kq
        return kq

    monkeypatch.setattr(gemini_service, "chat", _chat)
    return gia


@pytest.fixture()
def gia_rag(monkeypatch, db_session, du_lieu):
    monkeypatch.setattr(settings, "RAG_BAT", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "key-gia")
    monkeypatch.setattr(settings, "RAG_NGUONG_DIEM", 0.60)
    goi = []
    vector = (1.0, *([0.0] * (embedding_service.SO_CHIEU - 1)))
    vector_nhi_phan = embedding_service.DINH_DANG_VECTOR.pack(*vector)

    def truy_van(s):
        goi.append(s)
        return vector

    monkeypatch.setattr(embedding_service, "tai_lieu", lambda ds: [vector_nhi_phan] * len(ds))
    monkeypatch.setattr(embedding_service, "truy_van", truy_van)
    rag_service.dong_bo(db_session)
    return goi


def _text(s):
    return [{"text": s}]


def _goi_ham(ten, args, chu_ky="sig-1"):
    return [{"functionCall": {"name": ten, "args": args}, "thoughtSignature": chu_ky}]


def _tao_cuoc(client, token):
    r = client.post(URL, headers=auth_header(token))
    assert r.status_code == 201
    return r.json()["idCuocTroChuyen"]


def _gui(client, token, id_cuoc, noi_dung="xin chào", **kw):
    return client.post(f"{URL}/{id_cuoc}/tin-nhan", headers=auth_header(token), json={"noiDung": noi_dung, **kw})


def _phan_hoi_tool(gia_gemini, lan_goi):
    return gia_gemini.cuoc_goi[lan_goi]["contents"][-1]["parts"][0]["functionResponse"]["response"]


def test_rag_tim_mon_theo_mo_ta_loc_nguyen_lieu_va_giu_tra_cuu_ten(client, user_token, gia_gemini, gia_rag):
    gia_gemini.kich_ban = [
        _goi_ham("tim_mon_an", {"tuKhoa": "bun bo hue"}),
        _text("Có bún bò Huế."),
        _goi_ham("tim_mon_an", {"moTa": "bánh mềm hấp trong chén", "nguyenLieu": "tôm"}),
        _text("Bạn có thể thử bánh bèo."),
    ]
    id_cuoc = _tao_cuoc(client, user_token)
    theo_ten = _gui(client, user_token, id_cuoc, "Có bun bo hue không?")
    assert theo_ten.status_code == 200
    assert [m["monAn"]["tenMon"] for m in theo_ten.json()["monAn"]] == ["Bún bò Huế"]
    assert gia_rag == []
    theo_mo_ta = _gui(client, user_token, id_cuoc, "Tìm bánh mềm hấp trong chén có tôm")
    assert theo_mo_ta.status_code == 200
    assert set(theo_mo_ta.json()) == {"tinNhanNguoiDung", "traLoi", "monAn", "diaDiem"}
    assert [m["monAn"]["tenMon"] for m in theo_mo_ta.json()["monAn"]] == ["Bánh bèo"]
    assert theo_mo_ta.json()["monAn"][0]["idGoiY"] is None
    assert _phan_hoi_tool(gia_gemini, 3)["monAn"][0]["nguyenLieu"] == ["Tôm"]
    assert gia_rag == ["bánh mềm hấp trong chén"]


def test_rag_quan_quanh_vi_tri_va_menu_doc_hien_tai(client, user_token, db_session, du_lieu, gia_gemini, gia_rag):
    quan = du_lieu["gan"]
    dia_diem_repo.unlink_mon(db_session, du_lieu["bun_bo"].idMonAn, quan.idDiaDiem)
    db_session.commit()
    goi_tool = _goi_ham("tim_dia_diem", {"moTa": "quán có món Huế", "ganToi": True})
    gia_gemini.kich_ban = [goi_tool, _text("Bạn bật vị trí nhé."), goi_tool, _text("Mình tìm thấy một quán gần bạn.")]
    id_cuoc = _tao_cuoc(client, user_token)
    assert _gui(client, user_token, id_cuoc, "Tìm quán có món Huế gần đây").status_code == 200
    assert "vị trí" in _phan_hoi_tool(gia_gemini, 1)["loi"]
    assert gia_rag == []
    response = _gui(client, user_token, id_cuoc, "Tìm quán có món Huế gần đây", viDo=16.4637, kinhDo=107.5909)
    assert response.status_code == 200
    assert [d["diaDiem"]["idDiaDiem"] for d in response.json()["diaDiem"]] == [str(quan.idDiaDiem)]
    assert _phan_hoi_tool(gia_gemini, 3)["diaDiem"][0]["banMon"] == ["Bánh bèo"]


def test_rag_kien_thuc_hoi_tiep_doc_catalog_va_luu_nguon(client, user_token, db_session, du_lieu, gia_gemini, gia_rag):
    mon = du_lieu["bun_bo"]
    mon.moTa = "Nước dùng bún bò Huế có hương sả."
    mon.nguonThamKhao = "https://vi.wikipedia.org/wiki/Bún_bò_Huế"
    db_session.commit()
    gia_gemini.kich_ban = [
        _goi_ham("chi_tiet_mon_an", {"idMonAn": str(mon.idMonAn)}),
        _text("Đây là bún bò Huế."),
        _goi_ham("tra_cuu_kien_thuc", {"truyVan": "hương vị bún bò Huế", "tenMon": "bun bo hue"}),
        _text("Nước dùng có hương sả."),
    ]
    id_cuoc = _tao_cuoc(client, user_token)
    assert _gui(client, user_token, id_cuoc, "Cho mình xem Bún bò Huế").status_code == 200
    r = _gui(client, user_token, id_cuoc, "Món đó có hương gì?")
    assert r.status_code == 200
    assert r.json()["monAn"] == [] and r.json()["diaDiem"] == []
    tra_loi = r.json()["traLoi"]["noiDung"]
    assert tra_loi == f"Nước dùng có hương sả.\n\nNguồn tham khảo\n{mon.nguonThamKhao}"
    assert mon.moTa in _phan_hoi_tool(gia_gemini, 3)["taiLieu"][0]["trichDoan"]
    assert gia_gemini.cuoc_goi[2]["contents"][1]["parts"] == [{"text": "Đây là bún bò Huế."}]
    assert "PHẢI dùng tra_cuu_kien_thuc" in gia_gemini.cuoc_goi[2]["system"]
    lich_su = client.get(f"{URL}/{id_cuoc}/tin-nhan", headers=auth_header(user_token)).json()["items"]
    assert lich_su[-1]["noiDung"] == tra_loi
    assert gia_rag == []


def test_rag_kien_thuc_tim_vector_va_bo_qua_mon_vua_an(client, user_token, db_session, du_lieu, gia_gemini, gia_rag):
    du_lieu["banh_beo"].trangThai = "hidden"
    du_lieu["bun_bo"].nguonThamKhao = "javascript:alert(0)"
    db_session.commit()
    gia_gemini.kich_ban = [
        _goi_ham("tra_cuu_kien_thuc", {"truyVan": "lịch sử món ăn Huế"}),
        _text("Dữ liệu đang có chưa ghi nhận nguồn gốc."),
        _goi_ham("tra_cuu_kien_thuc", {"truyVan": "nguồn gốc bánh bèo", "tenMon": "Bánh bèo"}),
        _text("Ứng dụng chưa có dữ liệu phù hợp."),
    ]
    id_cuoc = _tao_cuoc(client, user_token)
    response = _gui(client, user_token, id_cuoc, "Lịch sử món ăn Huế thế nào?")
    assert response.status_code == 200
    assert gia_rag == ["lịch sử món ăn Huế"]
    assert "Nguồn tham khảo" not in response.json()["traLoi"]["noiDung"]
    assert {t["tenMon"] for t in _phan_hoi_tool(gia_gemini, 1)["taiLieu"]} == {"Bún bò Huế", "Chè bắp"}
    response = _gui(client, user_token, id_cuoc, "Còn nguồn gốc bánh bèo?")
    assert response.status_code == 200
    assert _phan_hoi_tool(gia_gemini, 3)["taiLieu"] == []


def test_rag_embedding_loi_tra_cuu_sql_van_hoat_dong(client, user_token, monkeypatch, gia_gemini, gia_rag):
    def timeout(_):
        raise ExternalServiceError("Gemini timeout", "RAG_EMBEDDING_KHONG_KHA_DUNG")

    monkeypatch.setattr(embedding_service, "truy_van", timeout)
    gia_gemini.kich_ban = [_goi_ham("tim_mon_an", {"moTa": "bún bò"}), _text("Có món bún bò Huế.")]
    response = _gui(client, user_token, _tao_cuoc(client, user_token), "Tìm món bún bò")
    assert response.status_code == 200
    assert [m["monAn"]["tenMon"] for m in response.json()["monAn"]] == ["Bún bò Huế"]


def test_ai_tra_text_thang_luu_2_tin(client, user_token, db_session, gia_gemini):
    gia_gemini.kich_ban = [_text("Huế nổi tiếng với bún bò, bánh bèo...")]
    id_cuoc = _tao_cuoc(client, user_token)
    r = _gui(client, user_token, id_cuoc, "Bún bò Huế có nguồn gốc thế nào?")
    assert r.status_code == 200
    body = r.json()
    assert body["tinNhanNguoiDung"]["nguoiGui"] == "NGUOI_DUNG"
    assert body["traLoi"]["nguoiGui"] == "TRO_LY" and body["traLoi"]["loaiNoiDung"] == "text"
    assert body["traLoi"]["noiDung"].startswith("Huế nổi tiếng")
    assert body["monAn"] == [] and body["diaDiem"] == []

    tin = db_session.scalars(select(TinNhan)).all()
    assert len(tin) == 2
    assert {t.nguoiGui for t in tin} == {"NGUOI_DUNG", "TRO_LY"}
    # tiêu đề lấy từ câu hỏi đầu tiên, không gọi thêm AI
    assert db_session.scalar(select(CuocTroChuyen.tieuDe)) == "Bún bò Huế có nguồn gốc thế nào?"
    assert len(gia_gemini.cuoc_goi) == 1
    assert "HueTaste" in gia_gemini.cuoc_goi[0]["system"]
    assert {t["name"] for t in gia_gemini.cuoc_goi[0]["tools"]} == {
        "goi_y_mon_an", "tim_dia_diem", "tim_mon_an", "chi_tiet_mon_an", "chi_tiet_dia_diem",
    }


def test_goi_y_mon_an_luu_tin_goi_y(client, user_token, db_session, gia_gemini, du_lieu):
    gia_gemini.kich_ban = [
        _goi_ham("goi_y_mon_an", {"soThich": "cay", "nganSach": 50000, "soMon": 2, "soDiaDiem": 1}),
        _text("Mình gợi ý bún bò Huế cho bạn nhé!"),
    ]
    id_cuoc = _tao_cuoc(client, user_token)
    r = _gui(client, user_token, id_cuoc, "Gợi ý món ấm bụng ngày mưa, cay cay, tầm 50k", viDo=16.4637, kinhDo=107.5909)
    assert r.status_code == 200
    body = r.json()
    assert body["traLoi"]["noiDung"] == "Mình gợi ý bún bò Huế cho bạn nhé!"
    assert 1 <= len(body["monAn"]) <= 2 and len(body["diaDiem"]) == 1
    assert all(m["idGoiY"] for m in body["monAn"] + body["diaDiem"])
    assert body["monAn"][0]["monAn"]["tenMon"] == "Bún bò Huế"

    # 1 tin người dùng + 1 trả lời + mỗi món/quán một tin goi_y trỏ tới GoiY
    goi_y_tin = db_session.scalars(select(TinNhan).where(TinNhan.loaiNoiDung == "goi_y")).all()
    assert len(goi_y_tin) == len(body["monAn"]) + len(body["diaDiem"])
    ids_goi_y = set(db_session.scalars(select(GoiY.idGoiY)).all())
    assert {t.idGoiY for t in goi_y_tin} == ids_goi_y
    assert all(t.nguoiGui == "TRO_LY" and t.noiDung for t in goi_y_tin)
    assert db_session.scalars(select(TinNhan)).all().__len__() == 2 + len(goi_y_tin)

    # tool nhận kết quả rút gọn, không gửi cả object
    assert "món ấm bụng ngày mưa), dùng goi_y_mon_an" in gia_gemini.cuoc_goi[0]["system"]
    fr = gia_gemini.cuoc_goi[1]["contents"][-1]["parts"][0]["functionResponse"]
    assert fr["name"] == "goi_y_mon_an"
    assert fr["response"]["monAn"][0]["tenMon"] == "Bún bò Huế"
    assert "hinhAnh" not in fr["response"]["monAn"][0]

    # lịch sử: thứ tự thời gian, tin goi_y kèm MonAnOut/DiaDiemOut
    ds = client.get(f"{URL}/{id_cuoc}/tin-nhan", headers=auth_header(user_token)).json()
    assert ds["total"] == 2 + len(goi_y_tin)
    loai = [t["loaiNoiDung"] for t in ds["items"]]
    assert loai[:2] == ["text", "text"] and set(loai[2:]) == {"goi_y"}
    assert [t["nguoiGui"] for t in ds["items"][:2]] == ["NGUOI_DUNG", "TRO_LY"]
    cac_the = ds["items"][2:]
    assert all(t["idGoiY"] and (t["monAn"] or t["diaDiem"]) for t in cac_the)
    assert cac_the[0]["monAn"]["tenMon"] == "Bún bò Huế"
    assert cac_the[-1]["diaDiem"]["tenDiaDiem"]


def test_tim_dia_diem(client, user_token, db_session, gia_gemini, du_lieu):
    gia_gemini.kich_ban = [
        _goi_ham("tim_dia_diem", {"tuKhoa": "bánh bèo"}),
        _text("Bánh bèo có ở hai quán này."),
    ]
    id_cuoc = _tao_cuoc(client, user_token)
    body = _gui(client, user_token, id_cuoc, "Quán nào bán bánh bèo?").json()
    assert {d["diaDiem"]["tenDiaDiem"] for d in body["diaDiem"]} == {"Bánh bèo Bà Đỏ", "Bún bò O Phượng"}
    assert all(d["idGoiY"] is None for d in body["diaDiem"])
    # kết quả tìm kiếm không có GoiY nên chỉ lưu 2 tin text
    assert db_session.scalars(select(TinNhan)).all().__len__() == 2

    fr = gia_gemini.cuoc_goi[1]["contents"][-1]["parts"][0]["functionResponse"]["response"]
    assert {d["tenDiaDiem"] for d in fr["diaDiem"]} == {"Bánh bèo Bà Đỏ", "Bún bò O Phượng"}


def test_tim_dia_diem_gan_toi_can_vi_tri(client, user_token, gia_gemini, du_lieu):
    gia_gemini.kich_ban = [_goi_ham("tim_dia_diem", {"ganToi": True}), _text("Bạn bật định vị giúp mình nhé.")]
    id_cuoc = _tao_cuoc(client, user_token)
    assert _gui(client, user_token, id_cuoc, "Quán nào gần đây?").status_code == 200
    fr = gia_gemini.cuoc_goi[1]["contents"][-1]["parts"][0]["functionResponse"]["response"]
    assert "vị trí" in fr["loi"]

    gia_gemini.kich_ban = [_goi_ham("tim_dia_diem", {"ganToi": True}), _text("Gần bạn có quán này.")]
    body = _gui(client, user_token, id_cuoc, "Quán nào gần đây?", viDo=16.4637, kinhDo=107.5909).json()
    assert [d["diaDiem"]["tenDiaDiem"] for d in body["diaDiem"]] == ["Bún bò O Phượng"]
    assert body["diaDiem"][0]["diaDiem"]["khoangCachKm"] is not None


def test_cuoc_tro_chuyen_cua_nguoi_khac_404(client, user_token, gia_gemini):
    id_cuoc = _tao_cuoc(client, user_token)
    r = client.post(
        "/api/v1/auth/register", json={"email": "khac@test.com", "matKhau": "password123", "hoTen": "Người khác"}
    )
    token_khac = r.json()["accessToken"]

    for r in (
        _gui(client, token_khac, id_cuoc),
        client.get(f"{URL}/{id_cuoc}/tin-nhan", headers=auth_header(token_khac)),
        client.delete(f"{URL}/{id_cuoc}", headers=auth_header(token_khac)),
    ):
        assert r.status_code == 404
        assert r.json()["code"] == "CUOC_TRO_CHUYEN_NOT_FOUND"
    assert gia_gemini.cuoc_goi == []
    assert client.get(URL, headers=auth_header(token_khac)).json()["total"] == 0


def test_gemini_loi_luu_tin_user_khong_luu_tra_loi(client, user_token, db_session, gia_gemini):
    gia_gemini.kich_ban = [ExternalServiceError("Trợ lý ảo đang bận", "CHATBOT_KHONG_KHA_DUNG")]
    id_cuoc = _tao_cuoc(client, user_token)
    r = _gui(client, user_token, id_cuoc, "Hôm nay ăn gì?")
    assert r.status_code == 502
    assert r.json()["code"] == "CHATBOT_KHONG_KHA_DUNG"
    tin = db_session.scalars(select(TinNhan)).all()
    assert [(t.nguoiGui, t.noiDung) for t in tin] == [("NGUOI_DUNG", "Hôm nay ăn gì?")]

    # model trả text rỗng cũng không lưu câu trả lời rỗng
    gia_gemini.kich_ban = [[{"text": "  "}]]
    r = _gui(client, user_token, id_cuoc, "Còn gì nữa không?")
    assert r.json()["code"] == "CHATBOT_TRA_LOI_RONG"
    assert len(db_session.scalars(select(TinNhan)).all()) == 2


def test_nhieu_tool_cung_vong_giu_thu_tu_va_khong_tu_chay_lai_sau_loi(
    client, user_token, db_session, du_lieu, gia_gemini,
):
    cac_parts = [
        *_goi_ham("goi_y_mon_an", {"soMon": 1, "soDiaDiem": 0}, chu_ky="goi-y"),
        *_goi_ham("tim_mon_an", {"tuKhoa": "bánh bèo"}, chu_ky="tim-mon"),
    ]
    gia_gemini.kich_ban = [cac_parts, ExternalServiceError("Gemini lỗi", "CHATBOT_KHONG_KHA_DUNG")]
    id_cuoc = _tao_cuoc(client, user_token)
    r = _gui(client, user_token, id_cuoc, "Trưa ăn gì? Có bánh bèo không?")

    assert r.status_code == 502
    assert r.json()["code"] == "CHATBOT_KHONG_KHA_DUNG"
    assert len(gia_gemini.cuoc_goi) == 2
    contents = gia_gemini.cuoc_goi[1]["contents"]
    assert contents[-2]["parts"] == cac_parts
    responses = [p["functionResponse"] for p in contents[-1]["parts"]]
    assert [response["name"] for response in responses] == ["goi_y_mon_an", "tim_mon_an"]
    assert responses[0]["response"]["monAn"] and responses[1]["response"]["monAn"][0]["tenMon"] == "Bánh bèo"
    assert len(db_session.scalars(select(GoiY)).all()) == 1
    assert [tin.nguoiGui for tin in db_session.scalars(select(TinNhan))] == ["NGUOI_DUNG"]


def test_thu_lai_sau_loi_khong_luu_trung_cau_hoi(client, user_token, db_session, gia_gemini):
    id_cuoc = _tao_cuoc(client, user_token)
    gia_gemini.kich_ban = [ExternalServiceError("Trợ lý ảo đang bận", "CHATBOT_KHONG_KHA_DUNG"), _text("Ăn bún bò nhé.")]
    assert _gui(client, user_token, id_cuoc, "Hôm nay ăn gì?").status_code == 502
    r = _gui(client, user_token, id_cuoc, "  Hôm nay ăn gì? ")
    assert r.status_code == 200 and r.json()["traLoi"]["noiDung"] == "Ăn bún bò nhé."
    tin = db_session.scalars(select(TinNhan).order_by(TinNhan.ngayTao)).all()
    assert [t.nguoiGui for t in tin] == ["NGUOI_DUNG", "TRO_LY"]
    assert str(tin[0].idTinNhan) == r.json()["tinNhanNguoiDung"]["idTinNhan"]
    # Gemini chỉ nhận câu hỏi một lần
    assert len(gia_gemini.cuoc_goi[1]["contents"]) == 1

    # câu hỏi giống hệt nhưng đã được trả lời thì vẫn là một lượt mới
    gia_gemini.kich_ban = [_text("Vẫn là bún bò.")]
    assert _gui(client, user_token, id_cuoc, "Hôm nay ăn gì?").status_code == 200
    assert len(db_session.scalars(select(TinNhan)).all()) == 4


def test_lich_su_10_tin_va_giu_thought_signature(client, user_token, db_session, gia_gemini, du_lieu):
    id_cuoc = _tao_cuoc(client, user_token)
    cuoc = db_session.scalar(select(CuocTroChuyen))
    goc = datetime.now() - timedelta(hours=1)
    for i in range(15):  # u, m, u, ..., u
        db_session.add(
            TinNhan(
                idCuocTroChuyen=cuoc.idCuocTroChuyen,
                nguoiGui="NGUOI_DUNG" if i % 2 == 0 else "TRO_LY",
                noiDung=f"tin {i}",
                loaiNoiDung="text",
                ngayTao=goc + timedelta(minutes=i),
            )
        )
    db_session.commit()

    gia_gemini.kich_ban = [
        _goi_ham("tim_mon_an", {"tuKhoa": "bún bò"}, chu_ky="chu-ky-abc"),
        _text("Có món Bún bò Huế."),
    ]
    assert _gui(client, user_token, id_cuoc, "Có bún bò không?").status_code == 200

    lan_1, lan_2 = gia_gemini.cuoc_goi
    assert len(lan_1["contents"]) == 10  # 10 tin text gần nhất (đã gồm tin mới)
    assert lan_1["contents"][0]["role"] == "user" and lan_1["contents"][-1]["parts"][0]["text"] == "Có bún bò không?"
    assert [c["parts"][0]["text"] for c in lan_1["contents"][:2]] == ["tin 6", "tin 7"]

    # lượt functionResponse: giữ nguyên part functionCall gốc kèm thoughtSignature
    assert len(lan_2["contents"]) == 12
    model_turn, tool_turn = lan_2["contents"][-2:]
    assert model_turn["role"] == "model"
    assert model_turn["parts"][0]["thoughtSignature"] == "chu-ky-abc"
    assert model_turn["parts"][0]["functionCall"]["name"] == "tim_mon_an"
    assert tool_turn["role"] == "user"
    assert tool_turn["parts"][0]["functionResponse"]["name"] == "tim_mon_an"
    assert tool_turn["parts"][0]["functionResponse"]["response"]["monAn"][0]["tenMon"] == "Bún bò Huế"


def test_hai_luot_cung_giay_giu_thu_tu_lich_su(client, user_token, gia_gemini, monkeypatch):
    class DongHoCoDinh(datetime):
        @classmethod
        def now(cls):
            return cls(2026, 12, 11, 12, 0, 0)

    monkeypatch.setattr(tro_chuyen_service, "datetime", DongHoCoDinh)
    gia_gemini.kich_ban = [_text("Trả lời đầu"), _text("Trả lời tiếp")]
    id_cuoc = _tao_cuoc(client, user_token)
    assert _gui(client, user_token, id_cuoc, "Câu hỏi đầu").status_code == 200
    assert _gui(client, user_token, id_cuoc, "Câu hỏi tiếp").status_code == 200

    contents = gia_gemini.cuoc_goi[-1]["contents"]
    assert [c["role"] for c in contents] == ["user", "model", "user"]
    assert [c["parts"][0]["text"] for c in contents] == ["Câu hỏi đầu", "Trả lời đầu", "Câu hỏi tiếp"]
    r = client.get(f"{URL}/{id_cuoc}/tin-nhan", headers=auth_header(user_token))
    assert [t["noiDung"] for t in r.json()["items"]] == [
        "Câu hỏi đầu", "Trả lời đầu", "Câu hỏi tiếp", "Trả lời tiếp",
    ]


def test_toi_da_3_vong_tool_roi_buoc_tra_text(client, user_token, gia_gemini, du_lieu):
    gia_gemini.kich_ban = [
        _goi_ham("tim_mon_an", {"tuKhoa": "bún"}),
        _goi_ham("tim_mon_an", {"tuKhoa": "bánh"}),
        _goi_ham("tim_mon_an", {"tuKhoa": "chè"}),
        _goi_ham("tim_mon_an", {"tuKhoa": "cơm"}) + _text("Tổng hợp xong."),
    ]
    id_cuoc = _tao_cuoc(client, user_token)
    r = _gui(client, user_token, id_cuoc, "Cho mình xem nhiều món")
    assert r.status_code == 200 and r.json()["traLoi"]["noiDung"] == "Tổng hợp xong."
    assert [bool(c["tools"]) for c in gia_gemini.cuoc_goi] == [True, True, True, False]


def test_tool_la_va_tham_so_xau_khong_lam_hong_luot(client, user_token, gia_gemini, du_lieu):
    gia_gemini.kich_ban = [
        _goi_ham("xoa_het_du_lieu", {}) + _goi_ham("chi_tiet_mon_an", {"idMonAn": "khong-phai-uuid"}),
        _text("Mình chưa có thông tin này."),
    ]
    id_cuoc = _tao_cuoc(client, user_token)
    assert _gui(client, user_token, id_cuoc, "Cho mình xem món X").status_code == 200
    phan_hoi = [p["functionResponse"]["response"] for p in gia_gemini.cuoc_goi[1]["contents"][-1]["parts"]]
    assert all("loi" in p for p in phan_hoi)


def test_chi_tiet_mon_an_va_dia_diem(client, user_token, gia_gemini, du_lieu):
    bun_bo, gan = du_lieu["bun_bo"], du_lieu["gan"]
    gia_gemini.kich_ban = [
        _goi_ham("chi_tiet_mon_an", {"idMonAn": str(bun_bo.idMonAn)})
        + _goi_ham("chi_tiet_dia_diem", {"tenDiaDiem": "Bún bò O"}),
        _text("Đây là thông tin chi tiết."),
    ]
    id_cuoc = _tao_cuoc(client, user_token)
    body = _gui(client, user_token, id_cuoc, "Cho mình biết về bún bò và quán O Phượng").json()
    mon, quan = [p["functionResponse"]["response"] for p in gia_gemini.cuoc_goi[1]["contents"][-1]["parts"]]
    assert mon["tenMon"] == "Bún bò Huế" and "Thịt bò" in mon["nguyenLieu"] and mon["quanBan"]
    assert quan["tenDiaDiem"] == "Bún bò O Phượng" and quan["monBan"]
    assert [m["monAn"]["idMonAn"] for m in body["monAn"]] == [str(bun_bo.idMonAn)]
    assert [d["diaDiem"]["idDiaDiem"] for d in body["diaDiem"]] == [str(gan.idDiaDiem)]


def test_danh_sach_xoa_va_validate(client, user_token, db_session, gia_gemini):
    a = _tao_cuoc(client, user_token)
    b = _tao_cuoc(client, user_token)
    gia_gemini.kich_ban = [_text("ok")]
    _gui(client, user_token, b, "câu hỏi")

    ds = client.get(URL, headers=auth_header(user_token)).json()
    assert ds["total"] == 2 and {c["idCuocTroChuyen"] for c in ds["items"]} == {a, b}
    assert ds["items"][0]["idCuocTroChuyen"] == b  # mới nhất trước

    assert _gui(client, user_token, a, "").status_code == 422
    assert client.get(URL).status_code == 401

    assert client.delete(f"{URL}/{b}", headers=auth_header(user_token)).status_code == 200
    assert db_session.scalars(select(TinNhan)).all() == []
    assert client.get(URL, headers=auth_header(user_token)).json()["total"] == 1


def test_gemini_chat_thu_model_ke_tiep(monkeypatch):
    """gemini_service.chat: model đầu lỗi HTTP thì chuyển model dự phòng, giữ nguyên parts (kèm thoughtSignature)."""
    from app.core.config import settings

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "k")
    monkeypatch.setattr(settings, "GEMINI_MODEL_CHAT", "m1,m2")
    parts = [{"functionCall": {"name": "tim_mon_an", "args": {}}, "thoughtSignature": "s"}]
    da_goi = []

    class R:
        def __init__(self, code, data):
            self.status_code, self._d, self.text = code, data, "x"

        def json(self):
            return self._d

    def post(url, **kw):
        da_goi.append((url, kw["json"]))
        if "m1" in url:
            return R(503, {})
        return R(200, {"candidates": [{"content": {"parts": parts}}]})

    monkeypatch.setattr(gemini_service.httpx, "post", post)
    kq = gemini_service.chat("sys", [{"role": "user", "parts": [{"text": "hi"}]}], tro_chuyen_service.TOOLS)
    assert kq == parts
    assert [u.split("/models/")[1].split(":")[0] for u, _ in da_goi] == ["m1", "m2"]
    assert da_goi[0][1]["systemInstruction"]["parts"][0]["text"] == "sys"
    assert len(da_goi[0][1]["tools"][0]["functionDeclarations"]) == len(tro_chuyen_service.TOOLS)

    monkeypatch.setattr(gemini_service.httpx, "post", lambda *a, **k: R(500, {}))
    with pytest.raises(ExternalServiceError) as e:
        gemini_service.chat("sys", [])
    assert e.value.code == "CHATBOT_KHONG_KHA_DUNG"
    # message đi thẳng tới người dùng nên không được lộ tên model/chi tiết lỗi
    assert "m1" not in e.value.message and "m2" not in e.value.message and "HTTP" not in e.value.message
