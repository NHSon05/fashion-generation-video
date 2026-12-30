# Quyết định kỹ thuật

| Quyết định | Lý do | Phương án đã xem |
| --- | --- | --- |
| Một worker, nhận tối đa bốn tác vụ chưa hoàn tất | Giữ tuần tự trên GPU 0 và tái sử dụng cơ chế đổi model hiện có. Bốn lượt là giới hạn đề xuất để giới hạn dung lượng đầu vào đang chờ. | Nhiều worker có thể tranh VRAM. Ưu tiên theo model sẽ đổi thứ tự người dùng gửi. |
| Dùng record và đầu vào hiện có làm dữ liệu phục hồi | Các POST đã đi qua cùng một đường nhận, ghi JSON bằng đổi tên và lưu đầu vào theo ID. Worker có thể dựng lại công việc từ record. | Hàng đợi chỉ trong bộ nhớ mất lượt khi restart. Một cơ sở dữ liệu mới sẽ thêm phụ thuộc vận hành trong khi đầu vào vẫn nằm trên đĩa. |
| Ưu tiên đối soát khi API chết giữa lượt | ComfyUI có thể vẫn render. Tiến trình CUDA của Fashion cũng có thể tồn tại sau khi API chết. Kết thúc tiến trình API không chứng minh GPU đang rảnh. | Tự gửi lại lượt đang chạy có thể tạo render trùng hoặc chạy chồng trên GPU. |
| API là nguồn trạng thái cho danh sách | Hiện UI theo dõi chủ yếu một kết quả được chọn trên mỗi luồng. API cho phép tải lại danh sách sau refresh và gắn kết quả theo ID. | Chỉ lưu IDs trong trình duyệt sẽ thiếu lượt khi mở từ phiên trình duyệt khác. |
