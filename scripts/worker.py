"""Worker chạy định kỳ pipeline thu thập dữ liệu (tiến trình riêng, không chạy chung uvicorn).

Chạy từ thư mục be/:  python -m scripts.worker [--chay-ngay | --chi-dich | --chi-dinh-duong | --lap-chi-muc-rag]
Lịch lấy từ .env: LICH_MON_AN, LICH_DIA_DIEM, LICH_DINH_DUONG (cron 5 trường, giờ Việt Nam).
"""
import argparse
import logging
from datetime import datetime, timezone

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from app.core.config import settings
from app.core.constants import LoaiThuThap
from app.core.exceptions import ExternalServiceError
from app.services import thu_thap_service, worker_service

TZ = "Asia/Ho_Chi_Minh"


def main() -> None:
    parser = argparse.ArgumentParser()
    che_do = parser.add_mutually_exclusive_group()
    che_do.add_argument("--chay-ngay", action="store_true", help="Chạy thu thập toàn bộ 1 lần khi khởi động")
    che_do.add_argument("--chi-dich", action="store_true", help="Dịch món ngay rồi chạy mỗi 15 phút")
    che_do.add_argument("--chi-dinh-duong", action="store_true", help="Ước tính dinh dưỡng ngay rồi chạy theo lịch")
    che_do.add_argument("--lap-chi-muc-rag", action="store_true", help="Đồng bộ chỉ mục RAG một lần rồi thoát")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    if args.lap_chi_muc_rag:
        if not settings.GEMINI_API_KEY:
            parser.error("--lap-chi-muc-rag cần GEMINI_API_KEY")
        try:
            worker_service.lap_chi_muc_rag()
        except ExternalServiceError as exc:
            parser.exit(1, f"{exc.message}\n")
        return

    if args.chi_dich and not settings.GEMINI_API_KEY:
        parser.error("--chi-dich cần GEMINI_API_KEY")
    if args.chi_dinh_duong:
        if not settings.GEMINI_API_KEY:
            parser.error("--chi-dinh-duong cần GEMINI_API_KEY")
        if not settings.LICH_DINH_DUONG:
            worker_service.bo_sung_dinh_duong()
            return

    scheduler = BlockingScheduler(timezone=TZ)
    if not args.chi_dich and not args.chi_dinh_duong:
        for loai, lich in ((LoaiThuThap.MON_AN, settings.LICH_MON_AN), (LoaiThuThap.DIA_DIEM, settings.LICH_DIA_DIEM)):
            scheduler.add_job(
                worker_service.thu_thap,
                CronTrigger.from_crontab(lich, timezone=TZ),
                args=[loai],
                id=f"thu_thap_{loai.value}",
                max_instances=1,
                coalesce=True,
                misfire_grace_time=6 * 3600,
            )
    if not args.chi_dinh_duong:
        scheduler.add_job(
            worker_service.dich_mon_an,
            "interval",
            minutes=15,
            id="dich_mon_an",
            max_instances=1,
            coalesce=True,
            **({"next_run_time": datetime.now(timezone.utc)} if args.chi_dich else {}),
        )
    if not args.chi_dich and settings.LICH_DINH_DUONG and settings.GEMINI_API_KEY:
        scheduler.add_job(
            worker_service.bo_sung_dinh_duong,
            CronTrigger.from_crontab(settings.LICH_DINH_DUONG, timezone=TZ),
            id="dinh_duong",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=6 * 3600,
            **({"next_run_time": datetime.now(timezone.utc)} if args.chi_dinh_duong else {}),
        )
    if not (args.chi_dich or args.chi_dinh_duong) and settings.RAG_BAT and settings.GEMINI_API_KEY:
        scheduler.add_job(
            worker_service.lap_chi_muc_rag,
            "interval",
            minutes=15,
            id="rag",
            max_instances=1,
            coalesce=True,
        )
    if args.chay_ngay:
        thu_thap_service.chay(LoaiThuThap.TAT_CA)
    logging.info("Worker chạy theo giờ Việt Nam (%s)", TZ)
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logging.info("Dừng worker")


if __name__ == "__main__":
    main()
