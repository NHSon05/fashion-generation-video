# Mốc triển khai

- [x] T01 Studio hai màn hình, graph v1, import/export, 4 tệp preset.
- [x] T02 Preflight FFmpeg, mask từng khung, ghi trạng thái và tải kết quả.
- [x] T03 Biên dịch VACE API, ghim SHA-256, test giao thức mô phỏng.
- [ ] T04 Chạy thử trên Colab T4 với notebook riêng sau khi chuẩn bị clip có quyền sử dụng. Đo 17 frame với 1.3B. Kiểm tra model, kích thước, metadata, mask và chi phí. Chạy 49 frame nếu đạt.
- [ ] T05 Khi cần so chất lượng và đã duyệt chi phí thuê máy, dùng cùng clip và mask để chấm 14B. Ghi SHA, VRAM, chi phí mỗi lượt, lỗi, điểm. Dừng nếu không giữ đúng sản phẩm.
- [ ] T06 Auto-mask theo áo/quần/váy và theo dõi, trừ tay, bảo vệ tóc, xem trước mask, sửa keyframe. Phát hiện pose trống nếu dùng DensePose.
- [ ] T07 Đo 3 loại trang phục × 2 chuyển động × 2 seed. Xem lại giấy phép toàn pipeline.
- [ ] T08 Nếu cần nhiều người dùng, thiết kế hàng đợi bền vững, hủy tác vụ, phân quyền, hạn mức, tự dọn tệp và tắt máy.
