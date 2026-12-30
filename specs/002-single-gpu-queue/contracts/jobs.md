# Hợp đồng API và giao diện

| Giao diện | Hành vi |
| --- | --- |
| `POST /api/jobs`, `/api/looks`, `/api/looks/{id}/edits`, `/api/looks/{id}/clips`, `/api/swaps` | `202 {id}` khi đã nhận, kể cả khi GPU đang chạy lượt khác. Giữ `X-Request-ID` và định dạng dữ liệu hiện có. `409` với thông báo hàng đợi đầy nếu đã đạt bốn lượt chưa hoàn tất. Lỗi xung đột mã yêu cầu và ảnh nguồn chưa sẵn sàng vẫn có thông báo riêng. |
| `GET /api/jobs` | Trả lượt đang chạy và các lượt chờ theo thứ tự, cùng tối đa 20 lượt đã kết thúc gần đây. Mỗi mục gồm ID, loại, trạng thái, thời gian và tiến độ hoặc lỗi khi có. Trả lý do nếu quá trình chạy đang tạm dừng để đối soát. |
| `GET /api/jobs/{id}`, `/image`, `/video` | Tiếp tục lấy chi tiết và kết quả theo ID, kể cả các kết quả cũ nằm ngoài danh sách gần đây. |
| Studio | Hiện Đang chờ, Đang chạy, Hoàn tất hoặc Lỗi, cùng nút mở hoặc tải khi phù hợp. Khi hàng đợi đầy, giữ dữ liệu trên form để người dùng gửi lại. Nút duyệt và tạo video dùng ID của đúng ảnh đã chọn. |

Ví dụ, A đang chạy và B được nhận thì B trả `202` và hiện **Đang chờ**. Khi A kết thúc, B chuyển sang xử lý. Tải lại trang giữa hai lượt vẫn cho thấy trạng thái từng ID. Mọi endpoint tiếp tục chạy trong phạm vi Studio một người dùng trên kết nối riêng.
