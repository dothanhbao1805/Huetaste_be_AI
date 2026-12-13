import os
import sys
import time
from contextlib import contextmanager, nullcontext
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.core.config import settings
from app.core.constants import LoaiThuThap
from app.core.han_thu_thap import han_tac_vu
from app.services import dich_mon_an_service, dinh_duong_service, thu_thap_service, worker_service
from scripts import worker


def test_worker_truyen_han_chot_vao_tac_vu(monkeypatch):
    da_goi = []
    monkeypatch.setattr(thu_thap_service, "chay", lambda loai, *, han_chot_tuyet_doi: da_goi.append(
        (loai, han_chot_tuyet_doi)
    ))
    monkeypatch.setattr(dinh_duong_service, "chay", lambda *, han_chot: da_goi.append(
        (han_tac_vu.get(), han_chot)
    ))
    han_chot = time.monotonic() + 600
    worker_service._chay_tac_vu(LoaiThuThap.MON_AN, han_chot)
    worker_service._chay_tac_vu(LoaiThuThap.DIA_DIEM, han_chot)
    worker_service._chay_tac_vu(None, han_chot)
    assert da_goi == [(LoaiThuThap.MON_AN, han_chot), (LoaiThuThap.DIA_DIEM, han_chot), (han_chot, han_chot)]
    assert han_tac_vu.get() is None


def _tac_vu_treo(loai, han_chot):
    Path(os.environ["HUETASTE_TEST_WORKER_MARKER"]).touch()
    time.sleep(30)


def test_worker_ngat_tien_trinh_treo_khi_het_gio(monkeypatch, tmp_path, caplog):
    assert worker_service._TOI_DA_GIAY == 600
    cho = 15  # tính cả khởi động tiến trình spawn trên Windows
    danh_dau = tmp_path / "started"
    monkeypatch.setenv("HUETASTE_TEST_WORKER_MARKER", str(danh_dau))
    monkeypatch.setattr(worker_service, "_TOI_DA_GIAY", cho)
    monkeypatch.setattr(worker_service, "_chay_tac_vu", _tac_vu_treo)

    bat_dau = time.monotonic()
    worker_service.bo_sung_dinh_duong()
    assert time.monotonic() - bat_dau <= cho + 0.5
    assert danh_dau.is_file()
    assert "dừng lượt này" in caplog.text


@pytest.mark.parametrize(("co", "id_tac_vu", "ham"), [
    ("--chi-dich", "dich_mon_an", worker_service.dich_mon_an),
    ("--chi-dinh-duong", "dinh_duong", worker_service.bo_sung_dinh_duong),
])
def test_worker_rieng_chay_ngay_va_giu_lich(monkeypatch, co, id_tac_vu, ham):
    jobs = {}

    class SchedulerGia:
        def add_job(self, fn, trigger, *, id, **options):
            jobs[id] = fn, trigger, options

        def start(self):
            pass

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "key-gia")
    monkeypatch.setattr(settings, "SERPER_API_KEY", "")
    monkeypatch.setattr(settings, "LICH_DINH_DUONG", "0 4 * * *")
    monkeypatch.setattr(worker, "BlockingScheduler", lambda **_: SchedulerGia())
    monkeypatch.setattr(sys, "argv", ["worker", co])
    bat_dau = datetime.now(timezone.utc)
    worker.main()

    assert set(jobs) == {id_tac_vu}
    fn, trigger, options = jobs[id_tac_vu]
    assert fn == ham and bat_dau <= options["next_run_time"] <= datetime.now(timezone.utc)
    if id_tac_vu == "dich_mon_an":
        assert trigger == "interval" and options["minutes"] == 15
    else:
        lan_sau = trigger.get_next_fire_time(None, datetime(2026, 12, 11, 12, tzinfo=timezone.utc))
        assert str(trigger.timezone) == worker.TZ and (lan_sau.day, lan_sau.hour, lan_sau.minute) == (12, 4, 0)


def test_worker_rieng_dinh_duong_khi_khong_co_lich(monkeypatch):
    da_goi = []
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "key-gia")
    monkeypatch.setattr(settings, "LICH_DINH_DUONG", "")
    monkeypatch.setattr(sys, "argv", ["worker", "--chi-dinh-duong"])
    monkeypatch.setattr(worker_service, "bo_sung_dinh_duong", lambda: da_goi.append(True))
    worker.main()
    assert da_goi == [True]


@pytest.mark.parametrize("co_khoa", [True, False])
def test_cac_worker_dich_dung_chung_khoa(monkeypatch, co_khoa):
    da_goi = []

    @contextmanager
    def khoa_gia(db, ten_khoa):
        assert ten_khoa == "huetaste_dich_mon_an"
        yield co_khoa

    monkeypatch.setattr(worker_service, "SessionLocal", lambda: nullcontext())
    monkeypatch.setattr(thu_thap_service, "khoa_thu_thap", khoa_gia)
    monkeypatch.setattr(dich_mon_an_service, "chay", lambda: da_goi.append(True))
    worker_service.dich_mon_an()
    assert len(da_goi) == int(co_khoa)
