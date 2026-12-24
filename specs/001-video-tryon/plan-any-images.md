# Trang `/`: ảnh bất kỳ + 1 prompt → video, chưa ưng thì sửa bằng prompt

**Mục tiêu:** mở `/` là thấy Workflow, giữ bố cục như ảnh bạn gửi. Chọn ảnh, nhập prompt, bấm một lần là ra MP4.

## Đã chốt
- Mặc định chạy thẳng ra video. Chỉ dừng để duyệt khi bạn sửa lại bằng prompt.
- Tải ảnh bất kỳ. Một người, hai người, có nền hay không là do prompt quyết định.

## Các bước
1. **Trang chủ:** `/` mở thẳng Workflow, kể cả trên Colab A100.
2. **Thẻ ảnh tự do:** các thẻ đổi tên thành "Ảnh 1" đến "Ảnh 6", không còn vai trò cố định. Cần ít nhất 1 ảnh, bấm **+** để thêm. Số thứ tự khớp với prompt, ví dụ: "Người ở ảnh 1 và người ở ảnh 2 mặc váy ảnh 3, đứng ở bãi biển ảnh 4".
3. **Prompt bắt buộc:** Qwen ghép theo prompt của bạn, kèm một câu ngắn yêu cầu giữ đúng khuôn mặt và thiết kế trang phục. Bỏ câu "chỉ sửa một người mẫu" ở luồng này.
4. **Một lần bấm:** hiện "1/2 Ghép ảnh", rồi tự chạy "2/2 Tạo video". Ô "Chuyển động" vẫn còn nhưng tùy chọn; để trống thì Wan dùng prompt chính.
5. **Sửa khi chưa ưng:** dưới kết quả có ô "Muốn sửa gì?", ví dụ "đổi nền sang buổi tối". Qwen sửa trên ảnh ghép hiện tại và dừng cho bạn xem. Bạn chọn **Duyệt & tạo video**, sửa tiếp, hoặc quay lại bản trước.
6. **Chỉ sửa chuyển động:** đổi ô "Chuyển động", thời lượng, fps hoặc chất lượng thì chạy lại video, không ghép lại ảnh.
7. **Không mất việc, không chạy trùng:** tải lại trang vẫn theo dõi tiếp và không tạo hai video. Mất kết nối thì có thông báo. Video của cấu hình cũ được ghi rõ.

## Tệp sẽ sửa
- `gpu/app.py`, `gpu/fashion.py`: `/api/looks` nhận danh sách ảnh tự do và nhận yêu cầu sửa từ một ảnh ghép đã có. Tab Ảnh → Video vẫn gọi API như cũ.
- `studio/src/Studio.tsx`, `studio/src/LookVideo.tsx`, `studio/src/style.css`
- `tests/test_fashion.py`, `qa/test_studio.py`, `README.md`, `docs/architecture.md`, `specs/001-video-tryon/spec.md`

## Kiểm tra
- Test: 1 ảnh; 2 người + nền; thiếu prompt; sửa → duyệt → video; quay lại bản trước; tải lại giữa chừng chỉ ra một video; ghép lỗi thì không chạy video.
- Chạy lại toàn bộ test hiện có. Tôi cần khoảng 10 phút cho code và test, chưa tính chạy GPU.
- Máy bạn chỉ mô phỏng CPU, không ghép ảnh thật. Cần chạy thử trên Colab A100: 1 người trước, rồi 2 người + nền, 1 giây, mức "Nháp".

## Rủi ro
- Qwen tốt nhất với 1–3 ảnh. Hai người + hai bộ đồ + nền là 5 ảnh, dễ lẫn mặt hoặc trang phục.
- Khung hình vẫn dọc 2:3. Hai người ở mức 320p sẽ có khuôn mặt nhỏ, dễ méo; nên dùng mức cao hơn.
- Mỗi lần sửa dựa trên ảnh ghép trước, nên sửa nhiều lần có thể giảm chi tiết. Muốn đổi theo ảnh gốc thì sửa prompt chính và chạy lại.
- Ảnh ghép hỏng ở lượt đầu vẫn tốn GPU cho video, vì chưa có nút hủy. Đóng tab lúc đang ghép thì bước video chỉ chạy khi mở lại trang.

## Không làm lần này
Video chuyển động mẫu (cần Wan2.2-Animate), nút hủy, khung ngang, hàng đợi nhiều video.
