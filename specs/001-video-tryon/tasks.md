# Mốc triển khai

## Hướng chính · Ảnh → Video (Qwen-Image-Edit-2511 → Wan2.2 I2V A14B)

- [x] A01 Notebook A100 Qwen BF16 → Wan2.2 chạy thành công trên Colab (xác nhận 2026-12-24).
- [x] A02 Engine `fashion`, `POST /api/looks`, `POST /api/looks/{id}/clips`, tab Ảnh → Video, notebook `notebooks/fashion-colab-a100.ipynb`.
- [ ] A03 Chạy Studio trên Colab A100 lần đầu qua proxy: 1 ảnh 30 bước, 1 video profile test. Ghi Origin/Host thật của proxy, thời gian tải model, ảnh, video, VRAM và compute unit.
- [ ] A04 Giữ model giữa các phiên (Google Drive hoặc ổ gắn ngoài) để không tải lại 88,9 GB. Vẫn kiểm SHA-256 khi nạp.
- [ ] A05 Chấm mù 3 trang phục × 2 người mẫu × 2 seed: trang phục, mặt và tay, chuyển động, nền, nhấp nháy. Tính chi phí trên clip đạt.
- [ ] A06 Phân biệt lỗi ảnh Qwen với lỗi Wan. Prompt mẫu theo loại trang phục.
- [ ] A07 Xem lại giấy phép model và ảnh. Chốt phạm vi MVP.

## Phương án phụ · VACE trên video gốc

- [x] T01 Studio hai màn hình, graph v1, import/export, 4 tệp preset.
- [x] T02 Preflight FFmpeg, mask từng khung, ghi trạng thái và tải kết quả.
- [x] T03 Biên dịch VACE API, ghim SHA-256, test giao thức mô phỏng.
- [ ] T04 Chạy `notebooks/vace-colab-t4.ipynb` trên T4: 9 → 17 → 49 khung với 1.3B. Chỉ làm khi cần giữ chuyển động gốc.
- [ ] T05 So 14B khi đã duyệt chi phí thuê máy.
- [ ] T06 Auto-mask theo trang phục, xem trước và sửa keyframe.
- [ ] T08 Nếu cần nhiều người dùng: hàng đợi bền vững, hủy tác vụ, phân quyền, hạn mức, tự dọn tệp và tắt máy.
