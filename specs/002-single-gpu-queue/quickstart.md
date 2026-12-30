# Nghiệm thu

Chạy các bước sau khi hoàn thành phần triển khai.

## CPU trên Mac

1. Chuẩn bị Python 3.11 hoặc 3.12, Node.js 22.12 trở lên, npm và FFmpeg. Chạy `make setup PYTHON=python3.12`. Nếu thiếu Chromium kiểm thử, chạy `make install-ui-test`.
2. Chạy `make check` và `make test-ui`. Dùng worker giả có điểm chặn xác định để kiểm tra thứ tự và thời điểm chuyển trạng thái.
3. Chạy `make run` và mở <http://127.0.0.1:8000>. Gửi hai lượt độc lập trên cùng màn hình, sau đó tải lại trang. Kiểm tra cả hai ID xuất hiện, lượt chờ tự bắt đầu và từng link mở đúng kết quả.
4. Kiểm thử giới hạn, mã yêu cầu trùng, lỗi ở lượt đầu, restart khi còn lượt chờ, record cũ, ảnh chưa duyệt và ComfyUI chưa đối soát xong. Sau restart, xác nhận các lượt chờ hợp lệ giữ đúng thứ tự. Khi hàng đợi đầy vào lúc Workflow tự gửi Wan, xác nhận có thể gửi lại bước video từ ảnh Qwen sẵn có.

## Xác nhận trên A100

Mở Studio theo [README](../../README.md), gửi hai lượt nhỏ dùng các pipeline đã chuẩn bị. So mốc và log của hai lượt để xác nhận lượt sau chỉ vào bước GPU khi lượt trước đã kết thúc. Xác minh đầu ra là AI và tải được từng kết quả theo ID. Ghi lại GPU, loại lượt, kết quả và thời gian trước khi kết thúc phiên.
