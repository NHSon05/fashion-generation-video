# Gửi nhiều tác vụ trên một GPU

Người dùng có thể gửi các tác vụ độc lập từ **Workflow**, **Thay đồ** và **Ảnh → Video**. Studio báo đã nhận và lưu đầu vào, rồi thực thi theo thứ tự nhận với một tác vụ tại một thời điểm. Thứ tự giữa các lượt gửi đồng thời được xác định khi backend xác nhận đã nhận tác vụ.

- Khi đang chạy A, có thể gửi B và C trên cùng màn hình, đổi tab hoặc tải lại trang. Danh sách tác vụ hiển thị trạng thái, tiến độ khi có và liên kết đến kết quả của từng tác vụ.
- Nếu một tác vụ lỗi, tác vụ kế tiếp tự chạy khi engine đã rảnh.
- **Ảnh → Video** vẫn yêu cầu hoàn tất và duyệt ảnh trước khi gửi bước tạo video. Bước tạo video được xếp hàng riêng.
- **Workflow** giữ hành vi tự gửi bước Wan khi đủ điều kiện. Nếu hàng đợi đầy lúc gửi bước này, người dùng có thể gửi lại riêng bước tạo video từ ảnh Qwen đã hoàn tất.
- Nếu API khởi động lại và dữ liệu còn trên đĩa, các tác vụ đã nhận và chưa bắt đầu giữ nguyên thứ tự. Studio chỉ tiếp tục khi xác nhận engine đã rảnh hoặc đã đối soát được tác vụ bị gián đoạn.
- Giới hạn đề xuất cho bản đầu là bốn tác vụ chưa hoàn tất trên mỗi Studio, gồm tác vụ đang chạy và tác vụ đang chờ. Khi đầy, yêu cầu mới nhận thông báo rõ ràng và dữ liệu đã nhập vẫn còn trên form.
