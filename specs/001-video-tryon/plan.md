# Thiết kế MVP

Hướng chính từ 2026-12-24: ảnh người mẫu + trang phục → Qwen-Image-Edit-2511 BF16 tạo ảnh thử đồ → duyệt → Wan2.2 I2V A14B GGUF Q4_K_M tạo video. Chạy trên Colab A100 bằng `notebooks/fashion-colab-a100.ipynb`: FastAPI, Studio và model chung một runtime, mở qua proxy riêng của Colab. Engine nằm ở `gpu/fashion.py`, hai worker ở `gpu/workers/`, model ghim revision và SHA-256 trong `gpu/fashion.json`. Đo thời gian, VRAM và chi phí phiên trước khi đổi profile hoặc model.

Phần dưới là thiết kế VACE ban đầu, giữ làm phương án phụ khi cần giữ chuyển động của video gốc.

Bắt đầu với notebook độc lập trên Colab T4, Wan2.1 VACE 1.3B, 288 × 512, 17 khung ở 16 fps, seed 42, 20 bước. Giảm còn 9 khung nếu thiếu VRAM. Kiểm tra biến dạng tay, quai và vùng ngoài mask trước khi tăng độ dài. Chỉ thuê khi đã biết mục tiêu so sánh.

Dùng React Flow trong trình duyệt, FastAPI và ComfyUI chạy trên cùng GPU host qua SSH tunnel. Bản local kiểm tra FFmpeg và hợp đồng API. Mục tiêu một người dùng, một máy, một job, không cần cơ sở dữ liệu hoặc dịch vụ lưu trữ ngoài. Xem docs/plan.html về các lựa chọn model và chi phí.

Graph v1 dùng các cạnh [source,target,targetPort], một node mỗi loại. Kiểu cổng buộc luồng đi từ nguồn qua bước cắt, điều kiện và thao tác thay đồ tới xuất MP4. Dữ liệu người dùng không chỉ định đường dẫn hệ thống hay lớp Python. Trạng thái queued → preparing → validated → submitting → rendering → done. Có thể chuyển failed. Nhánh kiểm tra và xuất trực tiếp bỏ qua bước gửi model.

Khi thực sự cần chạy bất đồng bộ dù máy GPU tắt, tách service điều phối bền vững, bucket riêng tư có signed URL thời hạn ngắn, hàng đợi với lease, idempotency key, heartbeat, deadline, và tự tắt worker sau khi upload thành công. Lúc này mới cân nhắc Redis hoặc RabbitMQ.
