# Chatbot (trợ lý ảo) `/api/v1/tro-chuyen`

Đáp ứng chức năng Người dùng 2.12 và Trợ lý ảo 3.1, 3.2, 3.3, 3.5, 3.6. Lịch sử dùng hai bảng `CuocTroChuyen` và `TinNhan`.

## Nguyên tắc
- **Dùng Gemini function calling**, không tự phân loại ý định. Model `GEMINI_MODEL_CHAT` (mặc định `gemini-3.5-flash-lite`, liệt kê nhiều model cách nhau dấu phẩy để dự phòng; lỗi/timeout `CHAT_TIMEOUT_GIAY` chuyển ngay model kế, không sleep). Hết model → 502 `CHATBOT_KHONG_KHA_DUNG`.
- **Món/quán lấy từ DB**. Khi bật `RAG_BAT`, Gemini gọi tool kiến thức cho câu hỏi về ẩm thực Huế và backend đính URL tham khảo nếu có. Khi tắt RAG, Gemini tự trả lời câu hỏi ẩm thực chung theo prompt.
- `gemini_service.chat(system, contents, tools)` trả **parts thô**. Gemini 3.x gắn `thoughtSignature` vào part `functionCall`: `hoi_dap` nối nguyên parts đó vào `contents` rồi mới thêm `functionResponse`, nếu không API trả 400.

## Điều phối một lượt

`CHAT_LANGGRAPH_BAT=true` trong `.env` chuyển sang LangGraph. Mặc định `false` dùng vòng lặp tuần tự. Hai chế độ dùng chung các bước gọi Gemini, thực thi tool và lấy câu trả lời trong `tro_chuyen_graph.py`. Cờ này độc lập với `RAG_BAT`.

Graph gọi Gemini, chạy các tool theo thứ tự phản hồi rồi quay lại Gemini. Khi có câu trả lời hoặc đã hết vòng tool, graph chuyển sang bước lấy text và kết thúc. Mỗi lần chạy nhận phiên tool riêng qua runtime context. `tro_chuyen_service.py` quản lý việc lưu tin nhắn và thẻ. LangGraph dùng state trong phạm vi một lượt, nên bật cờ không cần migration.

Tối đa `MAX_VONG_TOOL`=3 vòng gọi tool; vòng cuối không đưa tool để buộc model trả text. Tool lạ hoặc tham số xấu trả `{"loi": ...}` cho model, không làm hỏng lượt. Kết quả tool là JSON rút gọn (id, tên, giá, địa chỉ, điểm, lý do).

| Tool | Làm gì |
|---|---|
| `goi_y_mon_an` (`nganSach`, `soThich`, `buaAn`, `soMon`, `soDiaDiem`) | Gọi `goi_y_service.goi_y`; `soThich` đi vào `ghiChu` (cùng bộ từ khoá "cay", "ít cay", "nước dùng"…), vị trí lấy từ request. Tạo `NguCanh` + `GoiY` như `POST /goi-y` |
| `tim_dia_diem` (`tuKhoa`, `ganToi`) | `dia_diem_service.search`: theo tên quán, gộp thêm quán bán món có tên đó; `ganToi` (bán kính 3 km) cần `viDo/kinhDo`, không có thì báo model nhờ người dùng bật định vị |
| `tim_mon_an` (`tuKhoa`, `nguyenLieu`) | `mon_an_service.search` |
| `chi_tiet_mon_an` / `chi_tiet_dia_diem` (id hoặc tên) | `get_chi_tiet` |
| `tra_cuu_kien_thuc` (`truyVan`, `tenMon`) | Khi bật RAG, đọc mô tả, nguyên liệu, hương vị và nguồn tham khảo theo tên món hoặc truy xuất theo ngữ nghĩa |

Khi người dùng mô tả khẩu vị hoặc hoàn cảnh, Gemini dùng `goi_y_mon_an`. Khi người dùng cung cấp tên món, nguyên liệu hoặc tên quán, Gemini dùng công cụ tra cứu tương ứng.

## Lưu tin nhắn
- Người dùng: `nguoiGui="NGUOI_DUNG"`, `loaiNoiDung="text"`. Lưu và commit **trước** khi gọi Gemini nên Gemini lỗi thì tin vẫn còn, không lưu câu trả lời (text rỗng cũng coi là lỗi `CHATBOT_TRA_LOI_RONG`). Nếu tin text cuối của cuộc là chính câu hỏi này (chưa được trả lời, app đang "Thử lại") thì dùng lại tin đó, không lưu thêm.
- Trả lời: `nguoiGui="TRO_LY"`, `loaiNoiDung="text"`.
- Mỗi món/quán do `goi_y_mon_an` tạo là **một `TinNhan`** `loaiNoiDung="goi_y"`, `idGoiY` trỏ GoiY, `noiDung` = lý do. Kết quả tìm/chi tiết (không có GoiY) chỉ trả thẻ trong response, không lưu.
- Lịch sử gửi model: `SO_TIN_LICH_SU`=10 tin text gần nhất (gồm tin mới; bỏ tin `TRO_LY` đứng đầu vì Gemini cần lượt đầu là của người dùng).
- `tieuDe` = 50 ký tự đầu của câu hỏi đầu tiên.
- MySQL lưu `ngayTao` tới giây. Lượt mới bắt đầu ở giây sau tin trước nếu hai lượt nối nhau trong cùng giây. Trong một lượt, lịch sử xếp người dùng → trả lời → thẻ (món trước quán, theo `thuHang`). Tin vừa nhận luôn đứng cuối lịch sử gửi lần đầu sang Gemini.

## API
Xem bảng trong `05-api-guidelines.md`. Mọi API cần token và chỉ thao tác trên cuộc trò chuyện của chính mình (khác chủ → 404 như không tồn tại). Mỗi lượt POST mất ~2–8 giây (1 lượt model, +1 nếu có tool) nên app cần hiện loading.

`POST /tro-chuyen/{id}/tin-nhan` body `{"noiDung": "Trưa nay ăn gì cay cay?", "viDo": 16.46, "kinhDo": 107.59}` → 
```json
{
  "tinNhanNguoiDung": {"idTinNhan": "…", "nguoiGui": "NGUOI_DUNG", "loaiNoiDung": "text", "noiDung": "…", "ngayTao": "…"},
  "traLoi": {"idTinNhan": "…", "nguoiGui": "TRO_LY", "loaiNoiDung": "text", "noiDung": "Trời se lạnh, bạn thử bún bò Huế nhé…", "ngayTao": "…"},
  "monAn": [{"idGoiY": "…", "monAn": {MonAnOut}, "diemSo": 0.82, "lyDoGiaiThich": "Hợp bữa trưa · …"}],
  "diaDiem": [{"idGoiY": "…", "diaDiem": {DiaDiemOut}, "diemSo": 0.7, "lyDoGiaiThich": "Có Bún bò Huế · …"}]
}
```
`idGoiY` là `null` ở thẻ đến từ tìm kiếm/chi tiết. `GET /tro-chuyen/{id}/tin-nhan` trả `Page[TinNhanOut]` theo thứ tự thời gian (mặc định `size=50`); tin `goi_y` kèm `monAn` hoặc `diaDiem` và `diemSo` để app vẽ lại thẻ.

## Test
`tests/test_tro_chuyen.py` chạy cùng bộ kịch bản Gemini giả lập qua vòng lặp và LangGraph, gồm các ca tra cứu RAG, nhiều tool trong một vòng và lỗi sau khi đã chạy tool. Chạy thử thật với Gemini chỉ làm thủ công để kiểm prompt.
