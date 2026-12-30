# Fashion Video AI · GitHub Spec Kit 1.5.1

Đây là bộ khởi tạo cho một dự án mới với 9 skill Codex. Các thư mục ẩn `.agents/skills` và `.specify` đã có sẵn. Mở cả thư mục `fashion-video-ai` trong Codex. Không cần chạy lại `specify init` trong thư mục này. Gói không chứa ComfyUI, model AI, dữ liệu cá nhân hay lịch sử Git.

## 1. Cài trên Mac

Giải nén ZIP bằng Finder. Mở Terminal, gõ `cd ` rồi kéo thư mục vừa giải nén vào Terminal và nhấn Return. Nếu dùng dự án mới, chạy `git init -b main` để tạo repo Git cục bộ. Chọn một cách cài CLI ở dưới.

### Cách A · Đã có uv

```bash
uv tool install 'specify-cli==1.5.1'
uv tool run --from 'specify-cli==1.5.1' specify integration status --json
```

Nếu đã có CLI phiên bản khác, dùng dòng thứ hai để chạy đúng phiên bản mà không phải ghi đè bản hiện tại. Nếu Terminal không tìm được lệnh `specify`, chạy `uv tool update-shell`, sau đó mở cửa sổ Terminal mới.

### Cách B · Đã có Python từ 3.11

Kiểm tra `python3 --version` trước. Có thể dùng Python 3.12 từ Conda để tạo môi trường tách riêng.

```bash
python3 -m venv .venv-speckit
source .venv-speckit/bin/activate
python -m pip install 'specify-cli==1.5.1'
specify integration status --json
```

Khi mở lại Terminal, kích hoạt bằng `source .venv-speckit/bin/activate` trong thư mục dự án. Kiểm tra trạng thái mong đợi gồm `"status": "ok"`, `"default_integration": "codex"` và `"missing_managed_files": 0`.

## 2. Gọi skill trong khung chat Codex

Mở phiên mới trong đúng thư mục dự án và gõ `$speckit`. Các dòng sau gửi lần lượt trong Codex, mỗi lần một dòng. Đọc kết quả của từng bước trước khi tiếp tục.

1. `$speckit-constitution Ưu tiên thử nghiệm trên M1 Pro 32 GB, kiểm tra dữ liệu trước khi render, lưu cấu hình và lỗi từng lần chạy, chỉ thuê GPU khi có giới hạn đã đo.`
2. `$speckit-specify Tạo clip giới thiệu sản phẩm từ một ảnh người mẫu mặc sẵn và video chuyển động tham chiếu. Clip dọc 9:16 dài khoảng 3 giây, giữ khuôn mặt, đúng trang phục và nền ổn định. Đợt này chỉ thử chuyển động A0.`
3. `$speckit-clarify` để làm rõ yêu cầu còn thiếu nếu có.
4. `$speckit-plan Dùng ComfyUI, DWPose và Wan 2.1 Fun Control 1.3B. Thử 17 khung trước, sau đó 49 khung, 16 fps và 288 × 512. Không thay đổi repo Magic-TryOn.`
5. `$speckit-checklist` để kiểm tra mức đầy đủ của yêu cầu.
6. `$speckit-tasks` để chia việc.
7. `$speckit-analyze` để rà soát đặc tả, kế hoạch và công việc.
8. `$speckit-implement` khi sẵn sàng thực thi.
9. `$speckit-converge` để tìm phần còn thiếu sau triển khai.

## 3. Khi đã có sẵn một repo khác

Nếu muốn thêm Spec Kit vào repo đã có code, mở Terminal tại repo đó, kiểm tra `git status` và lưu các thay đổi quan trọng. Chạy `specify init --here --integration codex --integration-options="--skills" --script sh` và xem lại yêu cầu xác nhận. Đừng chép đè thư mục dự án có sẵn bằng ZIP.

## Tham khảo

- [GitHub Spec Kit v1.5.1](https://github.com/github/spec-kit/releases/tag/v1.5.1)
- [Hướng dẫn cài chính thức](https://github.github.com/spec-kit/installation.html)
- [Cách gọi skill từ Codex](https://github.github.com/spec-kit/integrations/cli.html)

Các tệp do GitHub Spec Kit tạo từ bộ mẫu chính thức dùng giấy phép MIT, bản quyền GitHub, Inc.: <https://github.com/github/spec-kit/blob/main/LICENSE>.
