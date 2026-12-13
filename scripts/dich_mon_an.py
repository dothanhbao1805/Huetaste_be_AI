"""Bổ sung bản dịch cho món đã xác minh: python -m scripts.dich_mon_an."""

import logging

from app.services import dich_mon_an_service


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    print(dich_mon_an_service.chay())


if __name__ == "__main__":
    main()
