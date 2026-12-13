# API guidelines

- Base path: `/api/v1`. Docs tự sinh: `/docs`. Health: `/health`.
- Xác thực: header `Authorization: Bearer <accessToken>`. Access token 30 phút, refresh token 7 ngày (đổi qua `/auth/refresh`).
- Route admin nằm dưới `/admin/...`; user thường nhận 403 `NOT_ADMIN`.
- Response lỗi thống nhất: `{"code": "EMAIL_EXISTS", "message": "..."}`; lỗi validate 422: `{"code":"VALIDATION_ERROR","message":"...","errors":[{"field","message"}]}`.
- Danh sách phân trang: query `page` (≥1), `size` (1–100); response `Page[T]` = `{items,total,page,size}`.
- Tham số lọc/tìm kiếm đặt tên camelCase như field (`vaiTro`, `trangThai`, `q`).
- Mã HTTP: 201 khi tạo, 400 lỗi nghiệp vụ, 401 chưa/ sai token, 403 không đủ quyền/bị khóa, 404 không thấy, 409 trùng.
- CORS cho origin trong `CORS_ORIGINS` (.env) – thêm origin của web admin React ở đó.
- Chi tiết món `GET /mon-an/{idMonAn}` và `monAn` của kết quả scan dùng chung `dinhDuong`, gồm `khoiLuongG: 100`, bốn chỉ số nullable và `nguon`. `loaiNguon=cong_bo` có nhãn **Số liệu công bố** kèm URL hoặc mã nguồn. `loaiNguon=uoc_tinh_ai` có nhãn **Ước tính AI** kèm tên model Gemini. Món chưa có kết quả trả `dinhDuong: null`.
- Lượt `POST /admin/thu-thap` tra dinh dưỡng cho món vừa thu thập đã `active` trong thời gian còn lại sau khi cào món và quán. `GET /admin/thu-thap/trang-thai` báo `giaiDoan=dinh_duong` và thống kê ở `lanCuoi.ketQua.dinhDuong`, gồm `chuaTra` nếu còn món chưa tra xong.

## Endpoint hiện có
| Method | Path | Quyền |
|---|---|---|
| POST | /auth/register, /auth/login, /auth/admin/login, /auth/refresh | public |
| POST | /auth/google (body `{idToken}`; xác thực qua `google_service`, tìm/tạo user theo email, cần `GOOGLE_CLIENT_ID`) | public |
| POST | /auth/forgot-password `{email}` (gửi OTP 6 số), /auth/verify-otp `{email, otp}` (kiểm tra, không dùng mã), /auth/reset-password `{email, otp, matKhauMoi}` | public |
| GET, PATCH | /users/me | user |
| GET | /users/me/thong-bao (page, size; tạo luôn thông báo theo giờ đã đến hạn), /users/me/thong-bao/chua-doc `{soChuaDoc}` | user |
| POST | /users/me/thong-bao/{idThongBao}/da-doc, /users/me/thong-bao/da-doc-tat-ca | user |
| POST | /users/me/change-password | user |
| GET | /admin/users (q, vaiTro, trangThai, page, size), /admin/users/{idNguoiDung} | admin |
| PATCH | /admin/users/{idNguoiDung}/status | admin |
| GET | /danh-muc, /so-thich, /che-do-an, /nguyen-lieu (`?q=&size=`) | public |
| GET | /mon-an (q không dấu, idDanhMucMonAn, nguyenLieu lặp lại = món có đủ tất cả, `sapXep=ten\|pho_bien\|gia_thap` mặc định `ten`, page, size; mỗi món kèm `soQuan` (quán ACTIVE đang bán), `laMonTieuBieu` (món đặc trưng của ít nhất một quán)), /mon-an/{idMonAn} | public |
| GET | /dia-diem (q, viDo, kinhDo, banKinhKm, idMonAn, `khuVuc=co_do\|bo_bac\|bo_nam`, page, size), /dia-diem/{idDiaDiem} (`anhUrl` là URL ảnh công khai; mọi `DiaDiemOut` kèm `khuVuc` tính từ tọa độ bằng `app.core.geo.khu_vuc`, null khi thiếu tọa độ/ngoài TP Huế) | public |
| GET | /dia-diem/noi-bat (`size` 1–20, mặc định 5): quán ACTIVE có điểm, quán có ảnh trước, xếp theo điểm có trọng số số lượt đánh giá | public |
| GET, PUT | /users/me/so-thich `{soThich:[{idSoThich,mucDo}]}`, /users/me/che-do-an `{cheDoAn:[{idCheDoAn,ghiChu}]}` | user |
| POST | /goi-y `{viDo,kinhDo,buaAn,nganSach,ghiChu,nguyenLieuTranh,soMon,soDiaDiem}` | user |
| POST | /admin/thu-thap `{loai: mon_an\|dia_diem\|tat_ca, soMon?}` → 202. `mon_an` tối đa 10 món, `tat_ca` tối đa 5, bỏ trống dùng mức tối đa. `dia_diem` bỏ qua `soMon`. Đang chạy → 409 `THU_THAP_DANG_CHAY`. Cả lượt tối đa 5 phút, gồm tra dinh dưỡng. Hết giờ trả `ketQua.hetGio=true` và giữ kết quả đã lưu | admin |
| GET | /admin/thu-thap/trang-thai → `{dangChay, lanCuoi: {loai, soMon, batDau, ketThuc, giaiDoan, ketQua} \| null}`; `dangChay` theo `IS_FREE_LOCK` (thấy cả worker), `lanCuoi` có thống kê dịch tại ketQua.dichMonAn và chỉ nhớ trong RAM tiến trình API (mất khi restart) | admin |
| GET | /admin/thu-thap/ket-qua → `{monAn: [{idMonAn, tenMon, hinhAnh, tenDanhMuc, trangThai, moi}], diaDiem: [{idDiaDiem, tenDiaDiem, diaChi, anhUrl, trangThai, moi}]}`: món/quán lần chạy gần nhất tạo mới (`moi=true`) hoặc cập nhật, mới trước; xem được cả lúc đang chạy; ghi nhận bằng `ContextVar` trong `chay()` (không tính món làm giàu từ scan) | admin |
| GET | /admin/thu-thap/mon-an/{id}, /admin/thu-thap/dia-diem/{id} → chi tiết như `/mon-an/{id}`, `/dia-diem/{id}` kèm `trangThai`; xem được cả `unverified`/`hidden` (API công khai trả 404) | admin |
| GET | /admin/mon-an (q theo tên, idDanhMucMonAn, trangThai, page, size) | admin |
| GET | /admin/dia-diem (q theo tên hoặc địa chỉ, trangThai, page, size) | admin |
| GET, POST | /admin/danh-muc (`soMon` kèm theo; trùng tên 409 `DANH_MUC_EXISTS`) | admin |
| PATCH, DELETE | /admin/danh-muc/{idDanhMucMonAn} (còn món → 409 `DANH_MUC_IN_USE`) | admin |
| GET, PUT | /users/me/nhu-cau (`?ngay=`, mặc định hôm nay) `{ngay?, buaAn, gioAn?, nganSach?, ghiChu?, nguyenLieuTranh?:[idNguyenLieu]}` upsert theo ngày+bữa (PUT ghi đè toàn bộ) | user |
| DELETE | /users/me/nhu-cau/{idNhuCauTheoNgay} | user |
| POST | /anh/bao-hong `{url}` → 202: app báo ảnh không tải được; chạy nền, server tải thử lại (chờ tối đa 3 phút) rồi mới xoá khỏi gallery/ảnh bìa; chỉ xét URL https đang có trong DB | public |
| POST | /uploads (multipart `file`, `?loai=avatar\|mon_an`) → 201 `{url}`; JPEG/PNG/WEBP ≤ `UPLOAD_MAX_MB` | user |
| POST | /users/me/avatar (multipart `file`) → `NguoiDungOut` | user |
| POST | /scan (multipart `file`) → `ScanOut` `{trangThai: CO_TRONG_HE_THONG\|DANG_CAP_NHAT\|CHUA_XAC_MINH\|KHONG_LUU, monAn?, monTuongTu}`; không phải món ăn → 422 `KHONG_NHAN_DIEN_DUOC`; quá `SCAN_TOI_DA_MOI_NGAY` → 429 `SCAN_QUA_GIOI_HAN`; model lỗi hết → 502 `SCAN_KHONG_KHA_DUNG`. App nên thu ảnh về ~1024px trước khi gửi | user |
| GET | /scan/{idLichSuScan} (gọi lại ~3s/lần khi `DANG_CAP_NHAT`), /users/me/lich-su-scan (`page`, `size`, `loc=tat_ca\|dac_san\|dang_cap_nhat\|da_luu`) → `{trangThai, moTaNgan, laMonDacTrungHue, daLuu, ...}`; bỏ ảnh không phải món và lượt đã xóa | user |
| DELETE, POST | /users/me/lich-su-scan/{id} (xóa mềm, vẫn tính giới hạn scan/ngày), /users/me/lich-su-scan/{id}/khoi-phuc (hoàn tác) | user |
| GET | /users/me/yeu-thich (`?loai=mon_an\|dia_diem`) → `{monAn, diaDiem}` | user |
| POST | /users/me/yeu-thich `{idMonAn}` hoặc `{idDiaDiem}` → 201 (lặp lại không lỗi) | user |
| DELETE | /users/me/yeu-thich/mon-an/{idMonAn}, /users/me/yeu-thich/dia-diem/{idDiaDiem} | user |
| POST | /danh-gia `{idMonAn\|idDiaDiem, diemSo 1-5, noiDung?}` → 201 (viết lại = cập nhật) | user |
| DELETE | /danh-gia/{idDanhGia} (chỉ chủ đánh giá) | user |
| GET | /mon-an/{id}/danh-gia, /dia-diem/{id}/danh-gia (`page`, `size`) → `{items,total,page,size,diemTrungBinh}` | public |
| POST | /bao-cao `{idDiaDiem, lyDo, moTa?, idMonAn: [..]}` → 201; món phải có ở quán (400 `MON_KHONG_THUOC_QUAN`); đang có báo cáo chờ cho quán → 409 `BAO_CAO_DANG_CHO` | user |
| GET | /users/me/bao-cao (`page`, `size`) | user |
| GET | /admin/bao-cao (`trangThai=CHO_XU_LY\|DA_XU_LY`, `page`, `size`), /admin/bao-cao/{idBaoCao} | admin |
| GET | /admin/bao-cao/cho-xu-ly → `{soChoXuLy}` để hiển thị huy hiệu | admin |
| GET | /admin/bao-cao/su-kien (`sau` nhận ID SSE cuối) → luồng SSE gồm `dong_bo`, `bao_cao_moi`, `bao_cao_da_xu_ly`. Hai sự kiện báo cáo chỉ chứa `{idBaoCao}`. Gửi access token qua Authorization | admin |
| POST | /admin/bao-cao/{idBaoCao}/xu-ly `{chiTiet:[{idChiTietBaoCao, ketQua: VI_PHAM\|KHONG_VI_PHAM}], anQuan, ketQuaXuLy?}` (đủ mọi món; đã xử lý → 409) | admin |
| GET | /admin/scan/mon-khong-luu (`?daBoQua=true` xem món đã bỏ qua) → `[{tenMon, soLanScan, soNguoiScan, lanCuoi}]` (món scan không đặc trưng Huế) | admin |
| PUT | /admin/scan/mon-khong-luu/bo-qua `{tenMon, boQua}` → `Message`; ẩn/hiện lại món trong danh sách (đặt `LichSuScan.daBoQua`); tên không có trong danh sách → 404 `MON_SCAN_NOT_FOUND` | admin |
| POST | /admin/scan/mon-khong-luu/them `{tenMon}` → 201 `{idMonAn, tenMon, trangThai, daTonTai, soLuotScanDaGan}`: tạo món `unverified` từ kết quả scan rồi `lam_giau_mon` chạy nền, gán các lượt scan cùng tên vào món. Món cùng tên đã có → `daTonTai=true`, chỉ gán lượt scan và **không** đổi trạng thái món (kể cả `hidden`) | admin |
| GET | /admin/thong-ke (`soNgay` 1–90, mặc định 7) → `{tongQuan, goiYTheoNgay, topMonGoiY}` | admin |
| POST, GET | /tro-chuyen (tạo cuộc trò chuyện → 201; danh sách `page`, `size`, mới nhất trước) | user |
| GET, POST | /tro-chuyen/{id}/tin-nhan (GET: `Page[TinNhanOut]`; POST `{noiDung, viDo?, kinhDo?}` → `{tinNhanNguoiDung, traLoi, monAn, diaDiem}`; Gemini lỗi → 502 `CHATBOT_KHONG_KHA_DUNG`) | user |
| DELETE | /tro-chuyen/{id} (không phải của mình → 404 `CUOC_TRO_CHUYEN_NOT_FOUND`) | user |
| GET | /uploads/{đường dẫn} (ảnh đã tải lên, ngoài `/api/v1`) | public |

`GET /mon-an/{id}`, `GET /dia-diem/{id}` trả thêm `daYeuThich` (true khi gửi token của người đã yêu thích).

`register/login/refresh` trả `TokenOut`: `accessToken`, `refreshToken`, `tokenType`, `nguoiDung`.
