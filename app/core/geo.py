import math

_BAN_KINH_TRAI_DAT_KM = 6371.0088
_KM_MOI_DO_VI = 111.32


def haversine_km(vi_do_1: float, kinh_do_1: float, vi_do_2: float, kinh_do_2: float) -> float:
    p1, p2 = math.radians(vi_do_1), math.radians(vi_do_2)
    dp = p2 - p1
    dl = math.radians(kinh_do_2 - kinh_do_1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * _BAN_KINH_TRAI_DAT_KM * math.asin(math.sqrt(a))


def bounding_box(vi_do: float, kinh_do: float, ban_kinh_km: float) -> tuple[float, float, float, float]:
    """(viDoMin, viDoMax, kinhDoMin, kinhDoMax) để lọc thô bằng SQL trước khi tính Haversine."""
    d_vi = ban_kinh_km / _KM_MOI_DO_VI
    d_kinh = ban_kinh_km / (_KM_MOI_DO_VI * max(math.cos(math.radians(vi_do)), 0.01))
    return vi_do - d_vi, vi_do + d_vi, kinh_do - d_kinh, kinh_do + d_kinh


# Tọa độ (viDo, kinhDo) lấy từ OpenStreetMap (11/2026): đường tâm sông Hương theo chiều nước chảy, từ chùa Thiên Mụ
# qua cầu Trường Tiền, rẽ bắc qua Gia Hội tới Bao Vinh
_SONG_HUONG = [
    (16.4486, 107.5328), (16.4515, 107.5401), (16.4519, 107.5424), (16.4513, 107.5445), (16.4508, 107.5473),
    (16.4524, 107.5525), (16.4571, 107.5642), (16.4594, 107.5705), (16.4601, 107.5723), (16.4611, 107.5767),
    (16.4622, 107.5797), (16.4634, 107.5822), (16.4662, 107.5860), (16.4714, 107.5911), (16.4738, 107.5925),
    (16.4760, 107.5919), (16.4812, 107.5914), (16.4865, 107.5916), (16.4914, 107.5927), (16.4972, 107.5912),
    (16.4984, 107.5885), (16.4979, 107.5858), (16.4957, 107.5839), (16.4945, 107.5811), (16.4950, 107.5783),
    (16.4963, 107.5774), (16.4999, 107.5761), (16.5078, 107.5766), (16.5159, 107.5746), (16.5274, 107.5744),
]
# Vùng Kinh thành + phố cổ Gia Hội: bao bởi hào Kẻ Vạn, sông đào Cửa Hậu và đoạn sông Hương từ Kẻ Vạn tới Cửa Hậu
_CO_DO = [
    (16.4594, 107.5705), (16.4631, 107.5676), (16.4670, 107.5648), (16.4700, 107.5624), (16.4741, 107.5594),
    (16.4766, 107.5572), (16.4789, 107.5559), (16.4811, 107.5591), (16.4854, 107.5651), (16.4914, 107.5740),
    (16.4950, 107.5783), (16.4945, 107.5811), (16.4957, 107.5839), (16.4979, 107.5858), (16.4984, 107.5885),
    (16.4972, 107.5912), (16.4914, 107.5927), (16.4865, 107.5916), (16.4812, 107.5914), (16.4760, 107.5919),
    (16.4738, 107.5925), (16.4714, 107.5911), (16.4662, 107.5860), (16.4634, 107.5822), (16.4622, 107.5797),
    (16.4611, 107.5767), (16.4601, 107.5723),
]
# Khung TP Huế; ngoài khung thì không xếp khu vực
_KHUNG_HUE = (16.38, 16.56, 107.50, 107.68)


def _trong_da_giac(vi_do: float, kinh_do: float, da_giac: list[tuple[float, float]]) -> bool:
    trong = False
    j = len(da_giac) - 1
    for i, (yi, xi) in enumerate(da_giac):
        yj, xj = da_giac[j]
        if (yi > vi_do) != (yj > vi_do) and kinh_do < (xj - xi) * (vi_do - yi) / (yj - yi) + xi:
            trong = not trong
        j = i
    return trong


def khu_vuc(vi_do: float | None, kinh_do: float | None) -> str | None:
    """`co_do` (Kinh thành, Gia Hội), `bo_bac` hoặc `bo_nam` sông Hương; None khi thiếu tọa độ hay ngoài TP Huế.

    shortcut: xếp theo đường sông xấp xỉ nên quán sát bờ hoặc ở khúc quanh có thể lệch; khi cần chính xác thì
    thêm cột DiaDiem.khuVuc do admin chỉnh.
    """
    if vi_do is None or kinh_do is None:
        return None
    vi_min, vi_max, kinh_min, kinh_max = _KHUNG_HUE
    if not (vi_min <= vi_do <= vi_max and kinh_min <= kinh_do <= kinh_max):
        return None
    if _trong_da_giac(vi_do, kinh_do, _CO_DO):
        return "co_do"
    he_so = math.cos(math.radians(vi_do))  # quy kinh độ về cùng thang với vĩ độ
    px, py = kinh_do * he_so, vi_do
    gan_nhat: tuple[float, float] | None = None  # (khoảng cách², tích có hướng)
    for (ay, ax), (by, bx) in zip(_SONG_HUONG, _SONG_HUONG[1:]):
        ax, bx = ax * he_so, bx * he_so
        dx, dy = bx - ax, by - ay
        t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
        kc = (px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2
        if gan_nhat is None or kc < gan_nhat[0]:
            gan_nhat = (kc, dx * (py - ay) - dy * (px - ax))
    # Bên trái theo chiều nước chảy là bờ bắc (phía Kinh thành)
    return "bo_bac" if gan_nhat[1] > 0 else "bo_nam"
