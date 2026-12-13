"""Thông báo cho người dùng.

Báo cáo đã xử lý và món scan được bổ sung tạo ngay lúc sự việc xảy ra. Nhắc bữa ăn, ngày rằm và gợi ý theo
thời tiết phụ thuộc giờ giấc nên được tạo khi app hỏi (`tao_den_han`): không cần tiến trình chạy lịch riêng,
`khoaChongTrung` chặn tạo lặp.
"""
import uuid
from datetime import datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.am_lich import duong_sang_am, la_ngay_ram
from app.core.config import settings
from app.core.constants import (
    GIO_GUI_NGAY_RAM,
    GIO_GUI_THOI_TIET,
    NHAC_BUA_AN_TRUOC_PHUT,
    TEN_BUOI,
    Buoi,
    LoaiThongBao,
)
from app.core.exceptions import NotFoundError
from app.models.nguoi_dung import NguoiDung
from app.repositories import goi_y_repo, nhu_cau_repo, thong_bao_repo
from app.schemas.common import Page
from app.schemas.goi_y import YeuCauGoiY
from app.schemas.thong_bao import SoChuaDocOut, ThongBaoOut
from app.services import goi_y_service, thoi_tiet_service
from app.services.ngu_canh_service import TZ_VN

TEN_THOI_TIET = {"nong": "Trời nắng nóng", "mat": "Trời mát", "lanh": "Trời se lạnh", "mua": "Trời mưa"}


def tao(
    db: Session,
    id_nguoi_dung: uuid.UUID,
    loai: LoaiThongBao,
    khoa: str,
    tieu_de: str,
    noi_dung: str,
    **lien_ket: uuid.UUID | None,
) -> bool:
    """Thêm thông báo nếu khóa chưa có. Không commit: thông báo đi cùng giao dịch của việc gây ra nó."""
    if thong_bao_repo.co_khoa(db, id_nguoi_dung, khoa):
        return False
    thong_bao_repo.create(
        db,
        idNguoiDung=id_nguoi_dung,
        loai=loai.value,
        khoaChongTrung=khoa,
        tieuDe=tieu_de[:255],
        noiDung=noi_dung,
        **lien_ket,
    )
    return True


def _vnd(n: float) -> str:
    return f"{int(n):,}".replace(",", ".") + "đ"


def _ngay_ram(db: Session, user: NguoiDung, now: datetime) -> None:
    hom_nay = now.date()
    if now.hour < GIO_GUI_NGAY_RAM or not la_ngay_ram(hom_nay):
        return
    tieu_de = "Hôm nay là ngày rằm" if duong_sang_am(hom_nay)[0] == 15 else "Hôm nay là mùng 1 âm lịch"
    tao(
        db,
        user.idNguoiDung,
        LoaiThongBao.NGAY_RAM,
        f"ngay_ram:{hom_nay.isoformat()}",
        tieu_de,
        "Nhiều người Huế ăn chay vào ngày này. Mở HueTaste để xem các món chay hợp khẩu vị của bạn.",
    )


def _thoi_tiet(db: Session, user: NguoiDung, now: datetime) -> None:
    khoa = f"thoi_tiet:{now.date().isoformat()}"
    if now.hour < GIO_GUI_THOI_TIET or thong_bao_repo.co_khoa(db, user.idNguoiDung, khoa):
        return
    vi_do, kinh_do = goi_y_repo.vi_tri_gan_nhat(db, user.idNguoiDung) or (settings.HUE_VI_DO, settings.HUE_KINH_DO)
    thoi_tiet = thoi_tiet_service.lay_thoi_tiet(vi_do, kinh_do)
    if thoi_tiet is None:
        return  # không lấy được thời tiết: lần hỏi sau thử lại
    # goi_y dùng lại thời tiết vừa lấy (cache 15 phút) và ghi lại lượt gợi ý như khi người dùng tự bấm
    kq = goi_y_service.goi_y(db, user, YeuCauGoiY(viDo=vi_do, kinhDo=kinh_do, soMon=1, soDiaDiem=0))
    mo_dau = f"{TEN_THOI_TIET.get(thoi_tiet['thoiTiet'], 'Thời tiết hôm nay')}, {round(thoi_tiet['nhietDo'])}°C"
    mon = kq.monAn[0] if kq.monAn else None
    if mon is None:
        noi_dung, id_mon = f"{mo_dau}. Mở HueTaste để xem gợi ý món hợp thời tiết.", None
    else:
        noi_dung, id_mon = f"{mo_dau}. Thử {mon.monAn.tenMon}: {mon.lyDoGiaiThich}", mon.monAn.idMonAn
    tao(db, user.idNguoiDung, LoaiThongBao.THOI_TIET, khoa, "Gợi ý món hôm nay", noi_dung, idMonAn=id_mon)


def _nhac_bua_an(db: Session, user: NguoiDung, now: datetime) -> None:
    hom_nay = now.date()
    gio_hien_tai = now.replace(tzinfo=None)
    for nc in nhu_cau_repo.list_theo_ngay(db, user.idNguoiDung, hom_nay):
        if nc.gioAn is None:
            continue
        gio_an = datetime.combine(hom_nay, nc.gioAn)
        if not gio_an - timedelta(minutes=NHAC_BUA_AN_TRUOC_PHUT) <= gio_hien_tai < gio_an:
            continue
        ten_bua = TEN_BUOI.get(Buoi(nc.buaAn), "bữa ăn") if nc.buaAn in {b.value for b in Buoi} else "bữa ăn vặt"
        noi_dung = f"Bạn hẹn {ten_bua} lúc {nc.gioAn:%H:%M}"
        if nc.nganSach:
            noi_dung += f", ngân sách {_vnd(float(nc.nganSach))}"
        tao(
            db,
            user.idNguoiDung,
            LoaiThongBao.NHAC_BUA_AN,
            f"bua_an:{nc.idNhuCauTheoNgay}:{hom_nay.isoformat()}",
            f"Sắp đến {ten_bua}",
            noi_dung + ". Mở HueTaste để xem gợi ý phù hợp.",
        )


def tao_den_han(db: Session, user: NguoiDung, now: datetime | None = None) -> None:
    """Tạo các thông báo theo giờ đã đến hạn. Hai lần hỏi cùng lúc trùng khóa thì bỏ lần sau."""
    now = now or datetime.now(TZ_VN)
    _ngay_ram(db, user, now)
    _nhac_bua_an(db, user, now)
    _thoi_tiet(db, user, now)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()


def list_cua_toi(db: Session, user: NguoiDung, page: int, size: int, now: datetime | None = None) -> Page[ThongBaoOut]:
    tao_den_han(db, user, now)
    items, total = thong_bao_repo.list_of_user(db, user.idNguoiDung, page, size)
    return Page[ThongBaoOut](items=[ThongBaoOut.model_validate(t) for t in items], total=total, page=page, size=size)


def so_chua_doc(db: Session, user: NguoiDung, now: datetime | None = None) -> SoChuaDocOut:
    tao_den_han(db, user, now)
    return SoChuaDocOut(soChuaDoc=thong_bao_repo.dem_chua_doc(db, user.idNguoiDung))


def danh_dau_da_doc(db: Session, user: NguoiDung, id_thong_bao: uuid.UUID) -> None:
    tb = thong_bao_repo.get_of_user(db, user.idNguoiDung, id_thong_bao)
    if tb is None:
        raise NotFoundError("Không tìm thấy thông báo", "THONG_BAO_NOT_FOUND")
    tb.daDoc = True
    db.commit()


def doc_tat_ca(db: Session, user: NguoiDung) -> None:
    thong_bao_repo.doc_tat_ca(db, user.idNguoiDung)
    db.commit()
