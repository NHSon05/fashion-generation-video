# Fashion Video AI · Nguyên tắc phát triển

Bản dự thảo 0.1.0 · 21/12/2026

## I. Một workflow cho hai giao diện

Thay đồ và Workflow cùng tạo đồ thị Studio có phiên bản. Kiểm tra kết nối và thông số ở backend trước khi gửi đến engine. Tách bố cục giao diện và tài sản người dùng khỏi dữ liệu thực thi.

## II. Kiểm thử trước khi thuê GPU

Mặc định chạy CPU. Giữ kiểm thử tự động độc lập với GPU, kết nối đám mây và trọng số thật. Phân biệt rõ clip nguồn, kết quả mô phỏng và video do model tạo. Ghi rõ điều kiện đo khi công bố chất lượng hoặc chi phí.

## III. Giữ nguyên phần ngoài trang phục

Giữ tỷ lệ ảnh, kiểm tra đồng bộ số frame và mask. Khi đánh giá kết quả, xem cả mặt, tóc, bàn tay, nền, diễn biến chuyển động và độ giống sản phẩm. Từ chối đầu vào lỗi và phân biệt với lỗi hạ tầng.

## IV. Theo dõi tác vụ và dữ liệu

Không commit khóa, media cá nhân hoặc trọng số. Ghim phiên bản và SHA-256 cho từng trọng số. Theo dõi job và prompt của engine để tránh vô tình gửi lại một lượt tính phí. Giữ dịch vụ trong mạng riêng.

## V. Thay đổi có thể kiểm chứng

Khi thay đổi hợp đồng, cập nhật ví dụ workflow, tài liệu và kiểm thử tương ứng. Nếu thay đổi cách triển khai hoặc phạm vi người dùng, ghi lại quyết định và điều kiện áp dụng trong docs/architecture.md.
