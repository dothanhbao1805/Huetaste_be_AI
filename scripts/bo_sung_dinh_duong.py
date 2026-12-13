"""Bổ sung một lô món ăn: python -m scripts.bo_sung_dinh_duong [--so-mon 20]."""

import argparse
import logging
import uuid

from app.core.exceptions import ExternalServiceError
from app.services import dinh_duong_service


def main() -> int:
    parser = argparse.ArgumentParser(description="Bổ sung dinh dưỡng cho món đã có trong danh mục")
    parser.add_argument("--so-mon", type=int, help="Số món tối đa, mặc định theo DINH_DUONG_SO_MON")
    parser.add_argument("--id-mon", action="append", type=uuid.UUID, help="Tra lại món theo UUID, có thể lặp")
    args = parser.parse_args()
    if args.so_mon is not None and args.so_mon < 1:
        parser.error("--so-mon phải lớn hơn 0")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    try:
        so_mon = args.so_mon if args.so_mon is not None else (len(set(args.id_mon)) if args.id_mon else None)
        thong_ke = dinh_duong_service.chay(so_mon=so_mon, ids_mon=args.id_mon)
    except ExternalServiceError as e:
        parser.exit(1, f"{e.message}\n")
    print(thong_ke)
    return int(bool(thong_ke["loiGemini"]))


if __name__ == "__main__":
    raise SystemExit(main())
