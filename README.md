# Fashion Video AI · Studio 0.3

Studio một người dùng, gồm trang thay trang phục trên video và trình dựng workflow kéo thả. Dùng cùng cấu hình cho cả hai trang. Tải kết quả qua trình duyệt. Không cần cài model lên Mac.

## Thay đồ

- Kéo thả ảnh PNG, JPG, WebP hoặc MP4 vào ô đầu tiên, hay dán URL HTTPS rồi nhấn Enter. Trình duyệt chỉ lấy tệp từ nguồn hỗ trợ CORS. Tối đa 15 MiB mỗi ảnh và 100 MiB mỗi MP4.
- Add Item lưu tối đa tám ảnh trong phiên. Chọn một ảnh trước khi chạy. Prompt Enhancer áp dụng mẫu văn bản cục bộ, không gọi dịch vụ ngoài. Nếu bỏ trống, hệ thống sử dụng mô tả mặc định yêu cầu giữ người và nền.
- Duration hỗ trợ 9, 17 hoặc 49 khung ở 16 fps. Ảnh tĩnh được lặp lại thành clip, không tự tạo chuyển động từ ảnh. Mở Thông số & vùng sửa để đặt mask hoặc thay đổi seed và số bước.
- Form / JSON chỉnh workflow Studio v1. Preview / JSON phía phải cho xem tệp và thông tin tác vụ. Mỗi job tạo tối đa một MP4. Phần mềm chỉ hiện Generate khi đã chọn backend ComfyUI.
- Trong HTML gửi riêng, ví dụ áo khoác lấy từ ảnh giao diện tham khảo. Mũi tên cạnh nút kiểm tra mở mẫu video váy hồng. ZIP mã nguồn mở form trống để tránh đưa ảnh cá nhân vào dự án.

## Trình dựng kiểu ComfyUI

Màn hình mặc định là Thay đồ. Tab Workflow giữ lại trình dựng node. Mở tab Kế hoạch để xem lộ trình, điều kiện thuê máy và bảng chi phí. Chọn Thay đồ để chỉnh mask và xem dữ liệu. Nhấp đúp lên nền hoặc bấm Node để tìm trong thư viện. Chọn một node có sẵn để phóng tới nó. F để vừa màn hình, Ctrl / Cmd + Z hoàn tác thay đổi node và dây, Ctrl / Cmd + S lưu tệp JSON. Tệp Studio v1 không phải định dạng ComfyUI JSON. API biên dịch đồ thị hợp lệ thành các node xử lý trước khi gửi ComfyUI.

Bản ZIP không chứa dữ liệu cá nhân hoặc weights. Bản HTML xem thử được gửi riêng có nhúng video và ảnh váy. Mở Workflow → Mẫu → Tải 3 tệp đầu vào mẫu để lấy source.mp4, mask.mp4 và garment.png rồi chọn đúng ba tệp trong Studio. Notebook riêng Wan-VACE-1.3B-T4-vay-hong.ipynb thử cùng cấu hình mẫu và chưa tự đồng bộ với Studio. Chỉ bấm Generate hoặc Chạy GPU khi backend của Studio đã kết nối với máy của bạn. Kiểm tra bằng CPU không tạo trang phục.

## 1. Chạy thử trên Mac trước khi thuê

Cần Python 3.11 hoặc 3.12 và FFmpeg có libx264 cùng ffprobe. Bản ZIP đã có studio/dist. Nếu dùng repo không chứa dist, build giao diện như bên dưới. Có thể cài FFmpeg bằng `brew install ffmpeg` nếu dùng Homebrew.

```sh
cd fashion-video-ai
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
unset COMFY_ROOT
python -m uvicorn gpu.app:app --host 127.0.0.1 --port 8000
```

Mở http://127.0.0.1:8000. Chọn clip MP4 có một người đứng giữa khung hình, ảnh sản phẩm, vùng thay đồ. Giữ 17 frame, chọn Kiểm tra workflow. Bản kiểm tra trả đoạn video gốc đã chuẩn hóa. Không nạp AI. Các test cố ý mô phỏng lỗi như OOM nên log có thể có traceback, hãy xem trạng thái từng test và dòng OK cuối. Để phát triển UI, dùng Node 22.12+ hoặc 24.

```sh
cd studio
npm ci
npm run build
# Hoặc npm run dev khi API đang ở cổng 8000
```

## 2. Dựng workflow

Mở Workflow. Kéo dây từ phía phải của node vào chấm bên trái đúng kiểu, chọn dây hoặc node rồi bấm Delete để xóa. Mỗi loại dùng một lần. Cấu hình lưu vào localStorage trên trình duyệt. Chọn Lưu JSON trước khi chuyển máy hoặc cổng kết nối. Không nhúng video, ảnh hoặc thông tin SSH vào JSON.

- `workflows/t4.studio.json` dùng mask theo video, 1.3B, 17 frame, 20 bước, seed 42, compact. Tải video, ảnh trang phục và mask khớp video.
- `workflows/zone.studio.json` dùng vùng chữ nhật cố định theo phần trăm khung hình. Hợp với clip ít chuyển động. Vùng này dễ ăn vào tay hoặc nền.
- `workflows/matte.studio.json` dùng video mask đen trắng theo chuyển động. Trắng là phần thay, đen là phần giữ. Mask cần khớp độ phân giải hiển thị và mốc thời gian nguồn. Mặc định chỉ kiểm tra khung, độ dài và vùng trắng, chưa xác minh mask đúng người.
- `workflows/preview.studio.json` chỉ cắt và trả clip, kể cả trên máy thuê.
- `workflows/example.comfy-api.json` là ví dụ API prompt tham khảo, có tên tệp giả định. Không nhập vào Studio. Studio chỉ nhập JSON Studio v1. Không chạy mã hoặc custom node tùy ý từ trình duyệt.

Bản này hỗ trợ 9, 17 hoặc 49 frame ở 16 fps, tương ứng 0,5625, 1,0625 hoặc 3,0625 giây. Chọn video dài hơn khoảng cần lấy, ví dụ ít nhất 3,1 giây khi thử 49 frame. Không lặp hình để bù thiếu. Giới hạn cạnh ngắn và cạnh dài lần lượt là 288 và 512 với compact, 480 và 720 với standard. Giữ tỷ lệ, làm tròn bội 16 và thêm viền. JSON cũ thiếu size dùng standard. Kích thước thực trả trong record. Chưa ghép âm thanh.

## 3. Lần thuê GPU đầu tiên

Chỉ cân nhắc thuê sau khi thử trên Mac và đánh giá giới hạn của T4. Ví dụ thuê 1 máy Linux NVIDIA, driver tương thích PyTorch CUDA, SSH hỗ trợ chuyển tiếp cổng, FFmpeg, Python 3.12, Git, curl. Khi T4 không đáp ứng yêu cầu bộ nhớ và cần thử lại 1.3B, có thể chọn GPU 24 GB. Mốc 48–80 GB cho 14B là đề xuất thử, chưa đo. Cân nhắc 80 GB nếu cần giảm offload. Dự trù ổ trống 60 GB cho bản nhỏ và 100 GB nếu lưu cả hai bộ. Không đặt cổng 8000 hay 8188 ở chế độ public. Ví dụ dưới giả định giải nén gói tại /workspace/fashion-video-ai trên máy thuê. Khi sao chép repo tự phát triển, loại trừ .local, .env, .venv, node_modules và dữ liệu cá nhân.

**Terminal GPU thứ nhất.** Dùng môi trường độc lập cho ComfyUI. Chọn bản PyTorch CUDA phù hợp image của nhà cung cấp theo https://pytorch.org/get-started/locally/ và kiểm tra CUDA trước khi nạp trọng số. Nếu image đã có torch CUDA, có thể tạo venv riêng với --system-site-packages. Mốc commit tham khảo được chọn khi tra cứu mã nguồn, chưa chạy thực trên GPU.

```sh
cd /workspace
git clone https://github.com/Comfy-Org/ComfyUI.git
cd ComfyUI
git checkout 12bf1e33532edacf827724735dc40bfe3d306632
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -c "import torch; assert torch.cuda.is_available(); print(torch.cuda.get_device_name(0))"
cd /workspace/fashion-video-ai
python -m gpu.weights /workspace/ComfyUI --model 1.3B --fetch
cd /workspace/ComfyUI
python main.py --listen 127.0.0.1 --port 8188 --disable-auto-launch --disable-metadata
```

Chạy `python -m gpu.weights /workspace/ComfyUI --model 1.3B` để chỉ xem danh sách tệp. Dùng `--verify` để xác minh SHA-256 trên đĩa. Đổi 1.3B thành 14B khi muốn tải bộ lớn rồi khởi động lại ComfyUI và chọn đúng model trong Studio. Tải bằng curl có tiếp tục .partial. Nếu sai checksum, kiểm tra tệp rồi di chuyển bản lỗi ra ngoài trước khi tải lại. Không cần tải model lên Git. Xem nguồn và mã băm đã ghim trong gpu/weights.json.

**Terminal GPU thứ hai.** Dùng một tiến trình API, chạy trên cùng máy, cùng hệ thống tệp với ComfyUI. Nếu chưa có studio/dist, build trước.

```sh
cd /workspace/fashion-video-ai
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export COMFY_ROOT=/workspace/ComfyUI
python -m uvicorn gpu.app:app --host 127.0.0.1 --port 8000 --workers 1
```

**Terminal trên Mac.** Thay thông tin bằng SSH TCP thực tế của máy thuê. Kiểm tra fingerprint SSH theo nhà cung cấp. Có thể dùng SSH config đã có. Không nhập khóa riêng vào web.

```sh
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8001:127.0.0.1:8000 -p PORT USER@HOST
```

Mở http://127.0.0.1:8001 trên Mac. Kiểm tra nhãn ComfyUI · GPU. Nhãn này cho biết chế độ cấu hình, chưa chứng minh model đã nạp. Tải video và ảnh lên máy thuê qua tunnel. Chọn đúng vùng, nhập mô tả, bấm Chạy trên GPU. Máy trạm chỉ cần trình duyệt và SSH. Chọn input và cấu hình trong UI, kết quả nằm ở cuối bảng điều khiển. Tải MP4 và nhật ký JSON trước khi ngắt hoặc hủy máy. Ngắt SSH không dừng tính phí GPU. Dừng máy bằng bảng điều khiển nhà cung cấp, kiểm tra cả phí volume.

## 4. Vận hành và giới hạn

- Chỉ cho một người dùng tin cậy, một tiến trình và một tác vụ đồng thời. Nếu bận, API trả 409. Không đưa dịch vụ này trực tiếp lên Internet. Chưa có auth đa người dùng, hàng đợi bền vững hoặc scheduler tự thuê và tắt GPU.
- POST /api/jobs nhận multipart với graph dạng JSON và video, product, matte theo đồ thị. Gửi header X-Studio bằng 1. GET /api/jobs/{id} trả trạng thái. GET /api/jobs/{id}/video chỉ có khi hoàn tất. Tệp và nhật ký trong .local/jobs/{id} trên máy chạy API. Tệp tham chiếu được xử lý tạm thời. Chưa có bộ dọn theo thời gian. Dọn kết quả sau khi tải.
- Nếu mất kết nối sau khi gửi, mở lại đúng địa chỉ bằng cùng trình duyệt để dò job cuối. Nếu tiến trình API chết, bản ghi có thể kẹt. Kiểm tra lịch sử và hàng đợi ComfyUI bằng prompt_id trước khi chạy lại. Khi hết 30 phút chờ hoặc kết nối không rõ trạng thái, có thể còn tệp ở ComfyUI/input, ComfyUI/output/fashion hoặc lịch sử. Kiểm tra và dọn theo mã job khi đã dừng. Không có cơ chế hủy chi phí từ UI.
- Ảnh, video và prompt đi tới máy GPU do bạn chọn. Chỉ dùng dữ liệu có quyền xử lý. Bản này không gọi dịch vụ AI bên thứ ba. Các bước cài đặt tải mã và model công khai từ nguồn ghi trong dự án.
- Giai đoạn đầu dùng FFmpeg ghép phục hồi vùng ngoài mask rồi mã hóa lại H.264, vì thế không cam kết giữ nguyên từng pixel. Chưa có phân đoạn quần áo tự động, nhận diện dáng, theo dõi bàn tay hay kiểm định danh tính.
- Xem docs/plan.html, specs/001-video-tryon và docs/spec-kit-initial.md. Hướng dẫn Spec Kit cũ giữ để tham khảo, phạm vi mới ưu tiên video đầu vào và máy GPU từ xa. Chưa đổi mã Magic-TryOn hoặc các notebook.
