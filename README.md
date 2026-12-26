# Fashion Video AI · Studio 0.3

Studio một người dùng. **Hướng chính:** tab Ảnh → Video, từ ảnh người mẫu và ảnh trang phục tạo ảnh thử đồ bằng Qwen-Image-Edit-2511, duyệt rồi tạo video bằng Wan2.2 I2V A14B trên Colab A100 ([cách chạy](#ảnh--video-trên-colab-a100)). **Phương án phụ:** thay trang phục trên video gốc bằng VACE và trình dựng workflow kéo thả. Tải kết quả qua trình duyệt. Không cần cài model lên Mac.

[Kiến trúc ban đầu](docs/architecture.md) · [Đặc tả MVP](specs/001-video-tryon/spec.md) · [Mốc triển khai](specs/001-video-tryon/tasks.md) · [Notebook A100](notebooks/fashion-colab-a100.ipynb)

## Frontend Next.js

Nhánh `feat/nextjs-studio` kế thừa giao diện và kiểm thử của `feat/ui-first-tdd`. Next.js 16 App Router dùng React 19, TypeScript và React Flow. `studio/src/app/layout.tsx` nạp CSS, `studio/src/app/page.tsx` mở `Studio.tsx` trong trình duyệt để truy cập video, canvas và localStorage. Ba tab dùng chung một cây trạng thái.

`make build` chạy `next build`, xuất tệp tĩnh vào `studio/dist`. FastAPI phục vụ cả giao diện và `/api` ở cùng địa chỉ. Bản ZIP đã có sẵn thư mục này, máy chạy ứng dụng chỉ cần Python và FFmpeg. Mở Studio qua HTTP để nạp đúng các tệp `/_next/static`.

### Sửa frontend trên Mac

Sau `make setup PYTHON=python3.12`, mở hai terminal ở thư mục gốc.

1. Chạy `make dev-api` để mở API CPU trên cổng 8000.
2. Chạy `make dev-ui` rồi mở [Next.js trên cổng 3000](http://127.0.0.1:3000). Next.js chuyển tiếp các yêu cầu `/api` sang FastAPI. Dùng đúng địa chỉ 127.0.0.1 và hai cổng này để gửi tệp.

Chỉ `make dev-api` cho phép nguồn trang web ở cổng 3000 gửi job qua proxy. `make run` và `make gpu` phục vụ trực tiếp bản build ở cổng 8000. Sau khi sửa mã, chạy lại `make build` trước khi dùng bản tĩnh.

## Bản phát triển UI và kế hoạch TDD

Nhánh `feat/ui-first-tdd` tách từ `main` ở `7734a62`. Dùng tab **Kế hoạch** để xem 5 sprint, kiến trúc, lựa chọn model và quy trình TDD. Bấm vào tiêu đề từng task để xem ca thử, thay đổi tối thiểu, bước tái cấu trúc và tiêu chí nghiệm thu. Tiến độ duyệt lưu ở trình duyệt, có thể xuất CSV. Bảng bắt đầu ở 0/20 để người duyệt tự xác nhận, kể cả các chức năng đã có mã.

- Bản HTML riêng có video mẫu. Chọn **Thử video váy hồng → Soi mask** và kéo thanh khung hình. Màu xanh là vùng sửa dự kiến. Thử đổi sang **Workflow** rồi quay lại để kiểm tra tham số.
- Bản repo mở form trống. Nhập MP4, chuyển sang chế độ mask video ở phần vùng sửa, nạp MP4 mask cùng kích thước rồi bấm **Soi mask**. Việc xem ở trình duyệt lấy mẫu theo mốc thời gian 16 fps, có thể chênh một khung khi trình duyệt và FFmpeg giải mã nguồn có tốc độ khung hình biến đổi. Kiểm tra lại trên clip đã chuẩn hóa trước khi đánh giá GPU.
- Kế hoạch hiện hành nằm ở `studio/public/plan.html`. Tài liệu `docs/plan.html` lưu phiên bản kế hoạch trước. Mốc đầu tiên dùng Wan 2.1 VACE 1.3B trong môi trường thử nghiệm. Chưa kiểm chứng VRAM hoặc chất lượng của pipeline này trên GPU thật.

### Chạy test giao diện

Sau khi cài môi trường Python và Node bằng `make setup`, chạy

```sh
make install-ui-test
make test-ui
make check
```

Test Playwright dùng Chromium, FFmpeg có bộ mã hóa libvpx-vp9 và video tổng hợp. Có thể đặt `CHROMIUM_PATH` nếu dùng trình duyệt riêng. CI chạy các test CPU và trình duyệt trên bản xuất Next.js. Test chạy FastAPI tạm trên loopback và không gửi job đến GPU.

### Bằng chứng TDD

Ở commit `5a9c5f2` test tìm nút Soi mask và test tìm 5 sprint thất bại trên giao diện cũ. Test đổi tab giữ 9 frame đã đạt, đóng vai trò kiểm tra hồi quy. Commit `16bb1ca` thêm lớp phủ và tách phần giải mã, vẽ ra `MaskReview.tsx`. Bản kế tiếp thêm bảng sprint, xuất CSV và lưu checklist. Commit `b91e338` thêm test kiểm tra tài nguyên Next.js, tải ảnh thật qua API CPU và nhận lại MP4. Chạy `make test-ui` để xác nhận cả bốn hành vi.

## Bắt đầu trên Mac

Cần Make, Python 3.11 hoặc 3.12, FFmpeg có libx264 và ffprobe. Nếu dùng Homebrew, có thể cài bằng `brew install python@3.12 ffmpeg`. Chạy lệnh tại thư mục chứa Makefile. Nếu `python3` đã là 3.11 hoặc 3.12, có thể bỏ `PYTHON=python3.12`.

**Gói ZIP** có sẵn giao diện đã build và lịch sử Git. Giải nén rồi chạy

```sh
cd fashion-video-ai
make install-api PYTHON=python3.12
make run
```

**Phát triển từ Git** cần thêm Node.js 22.12+ hoặc 24 và npm. Trong thư mục dự án, chạy

```sh
make setup PYTHON=python3.12
make check
make run
```

Mở [Studio trên máy này](http://127.0.0.1:8000). Lệnh `make run` luôn tắt tích hợp ComfyUI cho phiên đó. Chọn clip có người đứng giữa, ảnh sản phẩm và vùng sửa rồi bấm **Kiểm tra workflow**. Kết quả CPU là clip nguồn đã chuẩn hóa. Chỉ chế độ GPU mới thay được trang phục.

## Thay đồ trên video (WearAct)

Tab **Thay đồ**: tải video người mẫu (MP4 hoặc MOV) và ảnh áo, quần hoặc cả bộ, bấm **Thay đồ**. Kết quả là chính video đó với trang phục mới, giữ âm thanh gốc. Không cần mask. Lấy 3, 5, 10 hoặc 15 giây đầu, 24 fps, khung hình cắt về cỡ 480p gần nhất. Mô tả trang phục bằng tiếng Anh là tùy chọn, dạng prompt mà WearAct đã được thử.

- **Giấy phép:** [WearAct-480p](https://github.com/TaobaoTmall-AlgorithmProducts/wearact) là CC BY-NC-ND 4.0, **không dùng cho mục đích thương mại**. Repo này không chứa mã của họ: máy GPU tự tải ở commit ghim và chạy nguyên bản.
- **Chạy thật:** cần engine A100 ở [notebook Colab](notebooks/fashion-colab-a100.ipynb). Đặt `MODE = "swap"` ở ô 1 để chỉ tải 24,2 GB. Trên Mac, tab này chỉ mô phỏng: trả lại video gốc đã cắt (`ai=false`).
- **Chưa kiểm chứng:** thời gian, VRAM và chất lượng trên A100. Benchmark của WearAct chỉ thử 1 ảnh trang phục mỗi lần, nên áo + quần cùng lúc có thể kém ổn định hơn.

## Tiến trình và chạy ngầm

Tác vụ chạy trên máy chủ, nên đổi tab hoặc tải lại trang không làm nó dừng. Chấm vàng cạnh tên tab là đang chạy, chấm xanh là có kết quả mới. Thanh tiến trình hiện % thật của bước đang làm (tải model, rồi các bước hoặc khung hình của model). Lúc nạp model và hoàn thiện video không có số liệu, nên thanh chỉ báo đang chạy. Giữ tab notebook Colab mở: khi Colab ngắt phiên, tác vụ dừng thật.

## Tab VACE

- Kéo thả ảnh PNG, JPG, WebP hoặc MP4 vào ô đầu tiên, hay dán URL HTTPS rồi nhấn Enter. Trình duyệt chỉ lấy tệp từ nguồn hỗ trợ CORS. Tối đa 15 MiB mỗi ảnh và 100 MiB mỗi MP4.
- Add Item lưu tối đa tám ảnh trong phiên. Chọn một ảnh trước khi chạy. Prompt Enhancer áp dụng mẫu văn bản cục bộ, không gọi dịch vụ ngoài. Nếu bỏ trống, hệ thống sử dụng mô tả mặc định yêu cầu giữ người và nền.
- Duration hỗ trợ 9, 17 hoặc 49 khung ở 16 fps. Ảnh tĩnh được lặp lại thành clip, không tự tạo chuyển động từ ảnh. Mở Thông số & vùng sửa để đặt mask hoặc thay đổi seed và số bước.
- Form / JSON chỉnh workflow Studio v1. Preview / JSON phía phải cho xem tệp và thông tin tác vụ. Mỗi job tạo tối đa một MP4. Phần mềm chỉ hiện Generate khi đã chọn backend ComfyUI.
- Studio khởi động với biểu mẫu trống. Dùng ảnh và video bạn có quyền xử lý.

## Trình dựng kiểu ComfyUI

Trang `/` mở Workflow, là trình dựng node. Mở tab Kế hoạch để xem sprint, kiến trúc, điều kiện thuê GPU và cách áp dụng TDD. Chọn VACE để chỉnh mask và xem dữ liệu. Nhấp đúp lên nền hoặc bấm Node để tìm trong thư viện. Chọn một node có sẵn để phóng tới nó. F để vừa màn hình, Ctrl / Cmd + Z hoàn tác thay đổi node và dây, Ctrl / Cmd + S lưu tệp JSON. Tệp Studio v1 không phải định dạng ComfyUI JSON. API biên dịch đồ thị hợp lệ thành các node xử lý trước khi gửi ComfyUI.

## 1. Phát triển và kiểm thử

- `make build` kiểm tra kiểu và build Studio. Sau khi sửa UI, chạy lại để FastAPI phục vụ bản mới.
- `make test` chạy các kiểm thử CPU, có mô phỏng ComfyUI và lỗi hết VRAM. Một số ca lỗi in traceback có chủ ý. Kiểm tra kết luận cuối của unittest.
- `make check` chạy build, kiểm thử và kiểm tra công cụ xử lý video cùng các workflow mẫu. GitHub Actions được cấu hình chạy cùng quy trình khi push hoặc mở pull request.
- Thư mục `.local/jobs`, dữ liệu cá nhân và trọng số không được đóng gói. Notebook Colab là thí nghiệm riêng, chưa kết nối với Studio.

## 2. Dựng workflow

Trang `/` mở Workflow. Mặc định là luồng ảnh bất kỳ → video: chọn 1–6 ảnh, nhập prompt nói rõ dùng ảnh nào làm gì (ví dụ "người ở ảnh 1 và ảnh 2 đi dạo trên bãi biển ảnh 3"), chọn thời lượng, fps, chất lượng rồi bấm **Tạo video**. Số ảnh tính theo thứ tự chọn và hiện trên thẻ. Chưa ưng thì nhập chỗ cần sửa dưới kết quả, bấm **Sửa ảnh**, xem ảnh mới rồi **Duyệt & tạo video** hoặc quay lại bản trước. Studio giữ 20 bản gần nhất, bấm **Quay lại bản trước** nhiều lần sẽ đi hết rồi vòng về bản mới nhất. Chỉ đổi chuyển động, thời lượng, fps hay chất lượng thì chỉ chạy lại video. Tải lại trang vẫn theo dõi tiếp, nhưng cần chọn lại ảnh nếu muốn ghép mới. Đổi model sang VACE để sửa trên video gốc. Kéo dây từ biểu tượng bên phải thẻ vào cổng cùng màu, chọn dây hoặc node rồi bấm Delete để xóa. Mỗi loại dùng một lần. Cấu hình lưu vào localStorage trên trình duyệt. Chọn Lưu JSON trước khi chuyển máy hoặc cổng kết nối. Không nhúng video, ảnh hoặc thông tin SSH vào JSON.

- `workflows/t4.studio.json` dùng mask theo video, 1.3B, 17 frame, 20 bước, seed 42, compact. Tải video, ảnh trang phục và mask khớp video.
- `workflows/zone.studio.json` dùng vùng chữ nhật cố định theo phần trăm khung hình. Hợp với clip ít chuyển động. Vùng này dễ ăn vào tay hoặc nền.
- `workflows/matte.studio.json` dùng video mask đen trắng theo chuyển động. Trắng là phần thay, đen là phần giữ. Mask cần khớp độ phân giải hiển thị và mốc thời gian nguồn. Mặc định chỉ kiểm tra khung, độ dài và vùng trắng, chưa xác minh mask đúng người.
- `workflows/preview.studio.json` chỉ cắt và trả clip, kể cả trên máy thuê.
- `workflows/example.comfy-api.json` là ví dụ API prompt tham khảo, có tên tệp giả định. Không nhập vào Studio. Studio chỉ nhập JSON Studio v1. Không chạy mã hoặc custom node tùy ý từ trình duyệt.

Bản này hỗ trợ 9, 17 hoặc 49 frame ở 16 fps, tương ứng 0,5625, 1,0625 hoặc 3,0625 giây. Chọn video dài hơn khoảng cần lấy, ví dụ ít nhất 3,1 giây khi thử 49 frame. Không lặp hình để bù thiếu. Giới hạn cạnh ngắn và cạnh dài lần lượt là 288 và 512 với compact, 480 và 720 với standard. Giữ tỷ lệ, làm tròn bội 16 và thêm viền. JSON cũ thiếu size dùng standard. Kích thước thực trả trong record. Chưa ghép âm thanh.

## 3. Lần thuê GPU đầu tiên

### Checklist trước phiên Colab T4

Notebook cho phiên: [notebooks/vace-colab-t4.ipynb](notebooks/vace-colab-t4.ipynb). Mở trên Colab bằng File → Upload notebook. Notebook clone repo, cài ComfyUI theo commit ghim bên dưới, tải 1.3B, chạy preflight, gửi 1 job qua `POST /api/jobs`, đo VRAM đỉnh rồi đóng gói MP4, `record.json`, `metrics.json` và log thành ZIP. Trần chi phí nằm trong ô 1: hết `CAP_MINUTES` thì notebook tự xóa runtime.

Làm hết trên Mac trước khi mở runtime GPU, vì thời gian GPU tính từ lúc kết nối.

1. **Máy và UI.** `make check` và `make test-ui` sạch.
2. **Đầu vào.** Clip có quyền sử dụng, mask MP4 cùng kích thước và ảnh trang phục. Chạy `make check-inputs VIDEO=clip.mp4 MASK=mask.mp4 PRODUCT=dress.png FRAMES=9`, rồi lặp lại với `FRAMES=17`. Dòng `Đầu vào · …` phải đạt cho cả hai.
3. **Model.** Chỉ dùng `MODEL=1.3B` trên T4. `make preflight` từ chối 14B khi trọng số lớn hơn VRAM, trước khi băm SHA-256.
4. **Trần chi phí phiên.** Mặc định tối đa 90 phút GPU cho mỗi phiên và chỉ 1 lượt render 9 frame. Ghi số compute unit (nếu dùng Colab Pro) lúc bắt đầu và kết thúc. Khi chạm trần, OOM hoặc lỗi lặp lại, dừng phiên, lưu log và chọn Runtime → Disconnect and delete runtime. Đóng tab không dừng runtime.
5. **Trên GPU.** `make preflight COMFY_ROOT=… MODEL=1.3B` phải in đủ ba dòng `Máy`, `Engine`, `Trọng số`. Preflight chỉ gọi GET, không gửi job.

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
make install-api
.venv/bin/python -m gpu.weights /workspace/ComfyUI --model 1.3B --fetch
cd /workspace/ComfyUI
python main.py --listen 127.0.0.1 --port 8188 --disable-auto-launch --disable-metadata
```

Tại thư mục dự án, chạy `.venv/bin/python -m gpu.weights /workspace/ComfyUI --model 1.3B` để chỉ xem danh sách tệp. Dùng `--verify` để xác minh SHA-256 trên đĩa. Đổi 1.3B thành 14B khi muốn tải bộ lớn rồi khởi động lại ComfyUI và chọn đúng model trong Studio. Tải bằng curl có tiếp tục .partial. Nếu sai checksum, kiểm tra tệp rồi di chuyển bản lỗi ra ngoài trước khi tải lại. Không cần tải model lên Git. Xem nguồn và mã băm đã ghim trong gpu/weights.json.

**Terminal GPU thứ hai.** Dùng một tiến trình API, chạy trên cùng máy, cùng hệ thống tệp với ComfyUI. Nếu chưa có studio/dist, build trước.

```sh
cd /workspace/fashion-video-ai
make gpu COMFY_ROOT=/workspace/ComfyUI MODEL=1.3B
```

`make gpu` kiểm tra thư mục, CUDA, node cần dùng và SHA-256 của ba tệp trước khi mở API. Dùng `make preflight COMFY_ROOT=/workspace/ComfyUI MODEL=1.3B` nếu chỉ cần kiểm tra. Hai lệnh không gửi lệnh render. API do `make gpu` khởi động chỉ nhận tác vụ AI cho bản đã kiểm tra. Muốn đổi sang 14B, chuẩn bị bộ tương ứng rồi khởi động lại với `MODEL=14B`. Chọn cùng model trong giao diện.

**Terminal trên Mac.** Thay thông tin bằng SSH TCP thực tế của máy thuê. Kiểm tra fingerprint SSH theo nhà cung cấp. Có thể dùng SSH config đã có. Không nhập khóa riêng vào web.

```sh
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:8001:127.0.0.1:8000 -p PORT USER@HOST
```

Mở http://127.0.0.1:8001 trên Mac. Kiểm tra nhãn ComfyUI · GPU. Nhãn này cho biết chế độ cấu hình, chưa chứng minh model đã nạp. Tải video và ảnh lên máy thuê qua tunnel. Chọn đúng vùng, nhập mô tả, bấm Chạy trên GPU. Máy trạm chỉ cần trình duyệt và SSH. Chọn input và cấu hình trong UI, kết quả nằm ở cuối bảng điều khiển. Tải MP4 và nhật ký JSON trước khi ngắt hoặc hủy máy. Ngắt SSH không dừng tính phí GPU. Dừng máy bằng bảng điều khiển nhà cung cấp, kiểm tra cả phí volume.

### Ảnh → Video trên Colab A100

Luồng ảnh người mẫu + trang phục → ảnh thử đồ (Qwen-Image-Edit-2511 BF16) → video (Wan2.2 I2V A14B), lấy từ notebook `Fashion-TryOn-Colab-A100`. Mở [notebooks/fashion-colab-a100.ipynb](notebooks/fashion-colab-a100.ipynb) trên Colab với runtime A100 rồi chạy ô 1 → 5. Ô 5 in link Studio qua proxy của Colab: chỉ tài khoản Google đang mở notebook vào được, API vẫn chỉ nghe ở 127.0.0.1. Vào tab **Ảnh → Video**: tải hai ảnh, tạo ảnh thử đồ, duyệt rồi tạo video. Đổi ảnh, prompt thay đồ, seed hoặc số bước sẽ bỏ ảnh đã duyệt.

Phiên mới với `MODE = "look"` tải khoảng 88,9 GB model (Qwen 57,7 GB và Wan 31,2 GB), cần khoảng 100 GB đĩa. `MODE = "all"` thêm WearAct, tổng 113,1 GB và cần khoảng 125 GB đĩa. Trần mặc định 90 phút ở ô 1. Trên Mac, tab này chạy bản mô phỏng CPU (`ai=false`) để kiểm tra luồng.

### Thay đồ, Workflow và Ảnh → Video trên GPU thuê (Vast.ai)

Cách chính vẫn là Colab ở trên. Script này chưa chạy thử trên máy Vast thật.

1. Thêm SSH key vào tài khoản Vast **trước** khi thuê. Chọn On-demand, verified, **A100 PCIE 80 GB**, RAM từ 56 GB, ổ đĩa 150 GB, template PyTorch (CUDA).
2. Lấy IP và cổng SSH của máy, rồi chạy trên Mac:

```sh
make gpu-up GPU=root@IP SSH_PORT=PORT MODE=all      # cài, tải model, mở API; đứt mạng thì chạy lại để tải tiếp
make gpu-tunnel GPU=root@IP SSH_PORT=PORT           # mở http://127.0.0.1:8001, giữ cửa sổ này
make gpu-down GPU=root@IP SSH_PORT=PORT             # tải kết quả về .local/gpu-results rồi tắt API
```

3. **Bấm Destroy trên trang Vast khi xong.** `gpu-down` và ngắt SSH không dừng tính tiền. Khác với notebook Colab, ở đây không có trần thời gian tự tắt máy.

`MODE` giống notebook: `all` (113,1 GB), `look` (88,9 GB), `swap` (24,2 GB, chỉ Thay đồ). `gpu-up` và `gpu-down` từ chối khi còn tác vụ đang chạy. Ngắt tunnel không dừng tác vụ.

## 4. Vận hành và giới hạn

- Chỉ cho một người dùng tin cậy, một tiến trình và một tác vụ đồng thời. Nếu bận, API trả 409. Không đưa dịch vụ này trực tiếp lên Internet. Chưa có auth đa người dùng, hàng đợi bền vững hoặc scheduler tự thuê và tắt GPU.
- POST /api/jobs nhận multipart với graph dạng JSON và video, product, matte theo đồ thị. Gửi header X-Studio bằng 1. GET /api/jobs/{id} trả trạng thái. GET /api/jobs/{id}/video chỉ có khi hoàn tất. Tệp và nhật ký trong .local/jobs/{id} trên máy chạy API. Tệp tham chiếu được xử lý tạm thời. Chưa có bộ dọn theo thời gian. Dọn kết quả sau khi tải.
- Nếu mất kết nối sau khi gửi, mở lại đúng địa chỉ bằng cùng trình duyệt để dò job cuối. Nếu tiến trình API chết, bản ghi có thể kẹt. Kiểm tra lịch sử và hàng đợi ComfyUI bằng prompt_id trước khi chạy lại. Khi hết 30 phút chờ hoặc kết nối không rõ trạng thái, có thể còn tệp ở ComfyUI/input, ComfyUI/output/fashion hoặc lịch sử. Kiểm tra và dọn theo mã job khi đã dừng. Không có cơ chế hủy chi phí từ UI.
- Ảnh, video và prompt đi tới máy GPU do bạn chọn. Chỉ dùng dữ liệu có quyền xử lý. Bản này không gọi dịch vụ AI bên thứ ba. Các bước cài đặt tải mã và model công khai từ nguồn ghi trong dự án.
- Giai đoạn đầu dùng FFmpeg ghép phục hồi vùng ngoài mask rồi mã hóa lại H.264, vì thế không cam kết giữ nguyên từng pixel. Chưa có phân đoạn quần áo tự động, nhận diện dáng, theo dõi bàn tay hay kiểm định danh tính.
- Xem docs/plan.html, specs/001-video-tryon và docs/spec-kit-initial.md. Hướng dẫn Spec Kit cũ giữ để tham khảo, phạm vi mới ưu tiên video đầu vào và máy GPU từ xa. Chưa đổi mã Magic-TryOn hoặc các notebook.
# fashion-video-generation
# video-generation-ai
