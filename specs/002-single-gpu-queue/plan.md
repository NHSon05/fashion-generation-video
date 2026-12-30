# Kế hoạch gửi nhiều tác vụ trên một GPU

**Ngày** 2026-12-28 · **Đặc tả** [spec.md](spec.md)

## Tóm tắt

Studio nhận nhiều tác vụ độc lập và chạy FIFO trên một GPU. Bản đầu cho phép tối đa bốn tác vụ chưa hoàn tất. Người dùng theo dõi, mở và tải kết quả từng tác vụ từ một danh sách chung.

## Bối cảnh kỹ thuật

- Python và FastAPI xử lý tác vụ trong `gpu/app.py`. Giữ một tiến trình Uvicorn và một worker xử lý tác vụ. Engine CPU dùng để kiểm thử, các engine GPU tiếp tục dùng VACE/ComfyUI hoặc Qwen/Wan/WearAct theo cấu hình hiện có.
- Dùng `STUDIO_DATA/<id>/record.json` và đầu vào đã lưu trên đĩa. Dùng API hiện có để gửi và mở từng tác vụ. Thêm một endpoint đọc danh sách cho Studio.
- Giao diện Next.js/React quản lý form và bản duyệt. Backend quản lý thứ tự, trạng thái và tiến độ thực thi.

## Kiểm tra nguyên tắc dự án

Trước và sau thiết kế, các yêu cầu trong constitution đều được giữ. Đồ thị, kiểm tra media và các bước xử lý hình ảnh giữ nguyên. Kiểm thử tự động mặc định dùng CPU hoặc engine giả lập. Giữ mã yêu cầu, mã prompt và mạng riêng. Cập nhật README và tài liệu kiến trúc cùng hợp đồng API. Các thay đổi này giữ nguyên định dạng workflow nên các JSON workflow mẫu tiếp tục dùng được.

## Trình tự triển khai

1. **Nhận và lưu tác vụ.** Sửa đường nhận chung trong `gpu/app.py` cho cả năm POST. Giữ trả về `202 {id}` và kiểm tra mã yêu cầu trùng trước khi xét sức chứa. Lưu đầu vào và record nhất quán trước khi xác nhận đã nhận. Lưu thứ tự dưới khóa hiện có, rồi để một worker lấy các tác vụ theo thứ tự đó. Giải phóng sức chứa kể cả khi tác vụ lỗi hoặc khâu dọn tệp lỗi. Đưa trạng thái về `preparing` trước khi di chuyển đầu vào khỏi vị trí có thể phục hồi.
2. **Khôi phục và vận hành.** Nạp các record chờ hợp lệ trên cùng engine. Đối soát tác vụ ComfyUI đã gửi trước khi chạy tác vụ mới. Với tiến trình GPU bị gián đoạn, xác nhận công việc cũ đã dừng trước khi tiếp tục. Nếu chưa xác nhận được, hiển thị hàng đợi đang tạm dừng và giữ các lượt chờ trên đĩa. Kiểm tra hành vi của script Vast và notebook Colab khi còn lượt chờ, kể cả lúc kết thúc phiên.
3. **Theo dõi từng tác vụ.** Thêm danh sách tác vụ dùng chung trong Studio và dùng trang chi tiết hiện có theo ID. Tách trạng thái đang gửi form khỏi trạng thái đang xử lý trên server để có thể gửi tác vụ độc lập khác trên cùng màn hình. Thay cập nhật phiên bản cuối bằng cập nhật theo ID hoặc khóa phiên bản để kết quả về muộn vẫn vào đúng lượt. Giữ cơ chế tự gửi Wan của Workflow. Khi hàng đợi đầy, giữ ảnh Qwen và cho gửi lại riêng bước Wan. Khi tải lại trang, nạp danh sách từ API.
4. **Kiểm thử và nghiệm thu.** Thêm ca kiểm thử API cho thứ tự FIFO, giới hạn, gửi trùng, lỗi và khởi động lại. Thêm ca Playwright gửi hai tác vụ trên cùng màn hình, tải lại và lấy đúng kết quả. Sau khi CPU đạt, chạy lượt xác nhận trên A100 với hai loại tác vụ và log thời gian bắt đầu/kết thúc để kiểm tra GPU không xử lý chồng lượt.

## Phạm vi mã và tài liệu

- Backend và trạng thái trong `gpu/app.py`, `gpu/state.py`. Khi kiểm tra phục hồi, rà soát tiến trình model trong `gpu/fashion.py` và vận hành ở `gpu/remote.sh`, notebook A100.
- UI trong `studio/src/Studio.tsx`, `studio/src/LookVideo.tsx` và CSS đi kèm.
- Kiểm thử trong `tests/test_api.py`, `tests/test_fashion.py`, `qa/test_studio.py`. Hướng dẫn vận hành trong `README.md` và `docs/architecture.md`.

## Tài liệu thiết kế

- [Quyết định kỹ thuật](research.md)
- [Dữ liệu và khôi phục](data-model.md)
- [Hợp đồng API và giao diện](contracts/jobs.md)
- [Các bước nghiệm thu](quickstart.md)
