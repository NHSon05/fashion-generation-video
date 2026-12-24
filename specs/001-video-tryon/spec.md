# 001 · Video try-on

## Hướng chính · Ảnh → Video

Là người làm video sản phẩm, tôi muốn đưa ảnh người mẫu và ảnh trang phục vào Studio, duyệt ảnh thử đồ rồi lấy video ngắn của người mẫu mặc đúng trang phục đó.

1. Ảnh PNG, JPG hoặc WebP, cạnh ≥ 240 px, ≤ 24 MP, ≤ 20 MiB. Lỗi đầu vào phân biệt với lỗi model và hết VRAM.
2. Ở tab Ảnh → Video, chỉ tạo video từ ảnh thử đồ đã tạo xong và đã duyệt. Đổi ảnh, prompt thay đồ, seed hoặc số bước bỏ ảnh đã duyệt.
3. Một job tại một thời điểm, gửi lại cùng `X-Request-Id` không tạo job mới. Trên CPU cả hai bước là bản mô phỏng `ai=false`.
4. Duyệt ảnh: đúng màu, phom, cổ áo, dây vai, đường may, chất liệu, độ dài; mặt, tóc, tay và tư thế giữ nguyên. Duyệt video: trang phục không đổi theo thời gian, tay không méo, nền không nhấp nháy. Chuyển động do prompt tạo mới, không yêu cầu khớp video gốc.
5. Tab Workflow là màn hình chính, nhận 1–6 ảnh bất kỳ và một prompt bắt buộc; prompt quyết định số người, trang phục và nền. Một lần bấm chạy ghép ảnh rồi video, không dừng duyệt. Sửa bằng prompt tạo bản ảnh mới từ ảnh ghép hiện tại và phải duyệt trước khi tạo video; bản trước vẫn mở lại được. Tải lại trang không tạo video lần hai. Có thời lượng 1–5 giây, fps và chất lượng. Chưa nhận video chuyển động: Wan2.2 I2V không đọc được, cần engine Wan2.2-Animate.
6. Studio chỉ mở qua proxy riêng của Colab hoặc localhost, không có cổng công khai.

## Phương án phụ · VACE trên video gốc

Là người làm video sản phẩm, tôi muốn đưa một video người thật cùng ảnh trang phục vào Studio, xác định vùng sửa và lấy MP4. Là người thử model, tôi muốn dùng lại cấu hình, prompt và seed trên máy GPU khác mà không chuyển trọng số qua Mac.

## Tiêu chí

1. Hai chế độ dùng chung đồ thị. JSON v1 ghi node, cổng, vị trí và cấu hình. Từ chối cổng sai kiểu, chu kỳ, cạnh trùng và node rời trước khi chạy. Tệp cá nhân và thông tin kết nối không nằm trong JSON.
2. Chấp nhận ảnh người mẫu lặp thành clip hoặc MP4, ảnh JPG/PNG/WebP, vùng cố định hoặc MP4 mask. Kiểm tra 9/17/49 khung, mask rỗng, video ngang, video ngắn. Lỗi hạ tầng phải phân biệt với lỗi đầu vào.
3. Kiểm tra local không nạp trọng số. Khi có máy GPU, gửi một API prompt tới ComfyUI, chỉ nhận kết quả của prompt_id tương ứng. Tải được video và cấu hình riêng.
4. Điều kiện duyệt video AI gồm đúng thiết kế, mặt và tóc ổn định, giữ chuyển động, bàn tay không lẫn vào váy, nền ổn định và không nhấp nháy. Chưa đủ bằng chứng nếu chỉ có test phần mềm.
5. Chưa hỗ trợ tài khoản đa người dùng, dựng hậu kỳ, lồng tiếng, arbitrary Comfy JSON hoặc huấn luyện.

6. Thay đồ là màn hình chính của phương án phụ. Tab Workflow mở trình dựng, với tham số và xem trước ngay trong node, dây có kiểu, thư viện tìm kiếm, hoàn tác bố cục và chuyển sang tab Thay đồ giữ nguyên dữ liệu. Tab Kế hoạch hiển thị tiến độ và ước tính chi phí.

7. Biểu mẫu chọn một trong tối đa tám trang phục cho mỗi lần chạy. Hiện tách biệt ảnh tham khảo, nguồn, clip kiểm tra CPU và kết quả AI.
