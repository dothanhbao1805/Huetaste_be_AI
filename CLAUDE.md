# Backend – Hệ thống gợi ý món ăn theo ngữ cảnh (TP Huế)

FastAPI + MySQL + SQLAlchemy 2.0 + Alembic. Client: app Android (Kotlin) cho user, ReactJS cho Admin.

**Trước khi sửa code, đọc các rules trong thư mục [`claude/`](claude/README.md)** (kiến trúc, quy ước, cách thêm tính năng).

Quy tắc cốt lõi:
- Luồng: `endpoint -> service -> repository -> model`. Endpoint mỏng, service chứa nghiệp vụ và `commit`, repository chỉ truy vấn (`flush`, không `commit`).
- Tên bảng/cột giữ đúng tài liệu đồ án (vd `NguoiDung.matKhauMaHoa`); tên file/hàm Python dùng snake_case.
- Thay đổi schema DB => luôn tạo Alembic migration (viết tay, xem 04-...md); thêm model => import vào `app/models/__init__.py`.
- Lỗi nghiệp vụ ném `AppException` (app/core/exceptions.py), trả JSON `{code, message}`.
- Mỗi tính năng mới phải có test trong `tests/`; chạy `.venv\Scripts\python -m pytest`.
- DB `huetaste` có đủ 24 bảng và đã có model (xem `claude/04-database-and-migrations.md`); PK dạng `id<TênBảng>` kiểu `UUIDChar36`.
- Dữ liệu món/quán do pipeline tự động (LLM: liệt kê món Gemini → Groq, trích tag Groq → Gemini; + Wikipedia + Serper, worker `scripts/worker.py`) và gợi ý `POST /goi-y`: xem `claude/08-pipeline-va-goi-y.md`.
- Nhiều ảnh cho món/quán: pipeline gọi Serper Images lưu vào `AnhMonAn`/`AnhDiaDiem` (`thu_thap_service._luu_anh_mon/_luu_anh_quan`), chi tiết trong `claude/08-pipeline-va-goi-y.md`. Ảnh chỉ được lưu khi app tải được (`kiem_tra_anh_service.kiem_tra`); dọn ảnh cũ bằng `scripts/don_anh_hong.py`.
- Dịch vụ ngoài gọi qua `app/services/*_service.py` (httpx), test luôn mock bằng `monkeypatch`, không gọi mạng thật.
- Ảnh upload lưu ở `UPLOAD_DIR` qua `luu_tru_service.luu_anh`, phục vụ tại `/uploads/...`.
- Báo cáo: món `VI_PHAM` bị gỡ khỏi quán (xóa `MonAnDiaDiem`), pipeline kiểm tra `bao_cao_repo.mon_bi_go` để không gắn lại; admin có thể ẩn quán.
- Scan ảnh `POST /scan` (`scan_service`, dùng chung model/timeout với chatbot: `GEMINI_MODEL_CHAT`, `CHAT_TIMEOUT_GIAY`): món Huế chưa có -> tạo `unverified` + `thu_thap_service.lam_giau_mon` chạy nền; xem `claude/08-pipeline-va-goi-y.md`.
- Món scan không lưu (`/admin/scan/mon-khong-luu`): admin bỏ qua (cờ `LichSuScan.daBoQua`) hoặc thêm vào hệ thống (`/them` – tạo món `unverified` + làm giàu nền, gán các lượt scan cùng tên vào món).
- Chatbot `/tro-chuyen` (`tro_chuyen_service`, Gemini function calling, model `GEMINI_MODEL_CHAT`) tìm món/quán trong DB và gợi ý theo ngữ cảnh qua các tool. Xem `claude/09-chatbot.md`.
- Đăng nhập Google `POST /auth/google` (`google_service` kiểm ID token qua tokeninfo, `auth_service.login_google`): định danh theo email, không thêm cột DB; cần `GOOGLE_CLIENT_ID` (Web Client ID).
- Thông báo `/users/me/thong-bao` (`thong_bao_service`, bảng `ThongBao`): báo cáo đã xử lý (`bao_cao_service.xu_ly`) và món scan được xác minh (`thu_thap_service._bao_mon_scan`) tạo ngay; nhắc bữa ăn (30 phút trước `gioAn`), ngày rằm/mùng 1 (từ 6h) và gợi ý theo thời tiết (từ 7h, 1 lần/ngày, gọi `goi_y`) tạo khi app hỏi (`tao_den_han`), `khoaChongTrung` chặn lặp. App tự hỏi định kỳ (không có FCM).
- Món ăn hỗ trợ Tiếng Việt và English theo Accept-Language. Migration 0011 thêm MonAn.tenHienThiEn và MonAn.moTaEn. Xem claude/08-pipeline-va-goi-y.md để chạy bổ sung bản dịch.
