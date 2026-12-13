"""Hạn chót của lượt thu thập, dùng chung cho các lời gọi dịch vụ ngoài."""

import time
from contextvars import ContextVar

han_tac_vu: ContextVar[float | None] = ContextVar("han_thu_thap", default=None)


class HetGioThuThap(TimeoutError):
    pass


def kiem_tra() -> None:
    han = han_tac_vu.get()
    if han is not None and time.monotonic() >= han:
        raise HetGioThuThap


def timeout_ngoai(mac_dinh: float) -> float:
    han = han_tac_vu.get()
    if han is None:
        return mac_dinh
    con_lai = han - time.monotonic()
    if con_lai <= 0:
        raise HetGioThuThap
    return min(mac_dinh, con_lai)


def cho(giay: float) -> None:
    time.sleep(timeout_ngoai(giay))
    kiem_tra()
