"""Tìm và dọn ảnh món/quán mà app không tải được (403, trang HTML, http://...).

Chạy từ thư mục be/:
  python -m scripts.don_anh_hong             # chỉ thống kê, không đổi dữ liệu
  python -m scripts.don_anh_hong --ap-dung   # xoá ảnh hỏng, tìm bổ sung, thay ảnh bìa
"""
import argparse
import json
import logging

from app.db.session import SessionLocal
from app.services import thu_thap_service


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ap-dung", action="store_true", help="Thực sự sửa DB (mặc định chỉ thống kê)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # mỗi ảnh một dòng log, quá nhiều

    with SessionLocal() as db:
        ket_qua = thu_thap_service.don_anh_hong(db, ap_dung=args.ap_dung)
    print(json.dumps({"apDung": args.ap_dung, **ket_qua}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
