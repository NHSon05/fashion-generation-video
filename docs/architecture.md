# Fashion Video AI · Kiến trúc ban đầu

**Studio 0.3 · 21/12/2026 · MVP một người dùng**

Mục tiêu đầu tiên là thay một bộ đồ trong clip có sẵn, giữ chuyển động, khuôn mặt và bối cảnh. Cấu hình nằm trong trình dựng **Workflow**, chế độ Thay đồ, model VACE. Đầu ra là một MP4 để đánh giá trước khi dựng video sản phẩm.

**Quyết định kiến trúc** — Giữ chung mã nguồn giao diện và API trong một repo. FastAPI điều phối một tác vụ tại một thời điểm. ComfyUI chạy ở tiến trình riêng trên cùng máy Linux với API khi cần GPU. Máy Mac dùng để phát triển, kiểm tra đầu vào và truy cập máy thuê qua SSH. Tách riêng việc thử chất lượng model khỏi việc triển khai dịch vụ nhiều người dùng.

## 1. Đường đi của một tác vụ

```mermaid
flowchart TD
    B["Trình dựng node"] --> C["Workflow Studio v1"]
    C --> D["FastAPI kiểm tra đồ thị và tệp"]
    D --> E["FFmpeg chuẩn hóa clip và mask"]
    E --> F{"Chế độ GPU và có node tryon?"}
    F -->|Không| G["Clip nguồn đã chuẩn hóa"]
    F -->|Có| H["Biên dịch 18 node ComfyUI"]
    H --> I["Wan 2.1 VACE"]
    I --> J["Kiểm tra MP4 và ghép vùng sửa"]
    G --> K["Bản ghi và MP4"]
    J --> K
    K --> L["Xem trước và tải xuống"]
```

**Frontend** — Next.js 16 App Router xuất trang tĩnh vào `studio/dist`. Layout nạp CSS chung và trang chính nạp Studio phía client vì trình dựng dùng localStorage, canvas và video. VACE và Workflow tiếp tục chia sẻ trạng thái. Tab Hướng dẫn nạp `studio/public/guide.html`. Trong khi phát triển, `make dev-ui` chạy cổng 3000 và chuyển tiếp `/api` tới `make dev-api` trên cổng 8000. Khi triển khai, FastAPI phục vụ bản xuất trực tiếp cùng API, không cần tiến trình Node.js trên máy GPU.

**Trên Mac** — `make run` phục vụ bản web đã build cùng API ở cổng 8000. Chế độ này kiểm tra cả nguồn, ảnh và mask nếu workflow có node thay đồ. Trường `ai=false` trong bản ghi xác nhận clip trả về là nguồn đã chuẩn hóa. Ảnh đầu vào được lặp thành clip tĩnh. Tạo chuyển động mới từ một ảnh là bài toán khác.

**Trên máy thuê** — Chạy ComfyUI trên 127.0.0.1 cổng 8188 và API trên 127.0.0.1 cổng 8000. Mở đường hầm SSH từ cổng 8001 của Mac đến 8000 của máy thuê. Trình duyệt gửi tệp thẳng đến API qua đường hầm. API và ComfyUI dùng chung thư mục input và output. Chỉ đổi URL của ComfyUI sang địa chỉ máy khác sẽ làm hỏng bước trao đổi tệp. Notebook Colab độc lập, chưa nhận job từ Studio. Riêng engine `fashion` dùng `gpu/remote.sh` (`make gpu-up`): API nghe ở 127.0.0.1 cổng 18000 của máy thuê, đường hầm vẫn mở ở cổng 8001 của Mac.

## 2. Ranh giới trong repo

| Thành phần | Trách nhiệm | Điểm cần giữ khi mở rộng |
| --- | --- | --- |
| `studio/src/Studio.tsx` | React, TypeScript, React Flow, lịch sử chỉnh sửa và gọi API | Tách dần trạng thái workflow, upload và theo dõi job thành các module có test |
| `gpu/app.py` | FastAPI nhận multipart, giữ một lượt chạy, cập nhật trạng thái và phục vụ MP4 | Một tiến trình Uvicorn. Khóa trong bộ nhớ chỉ có hiệu lực trong tiến trình |
| `gpu/graph.py` | Pydantic kiểm tra 8 loại node, cổng và tham số. Biên dịch sang đồ thị ComfyUI | Chỉ chấp nhận Studio v1. Không chạy Python, đường dẫn hay node tùy ý từ trình duyệt |
| `gpu/media.py` | ffprobe đọc kích thước hiển thị, FFmpeg chọn đoạn, giữ tỷ lệ và thêm viền | Áp dụng cùng phép biến đổi cho nguồn và mask. Đầu ra H.264 chưa có âm thanh |
| `gpu/comfy.py` | Kiểm tra node, chuyển tệp, gửi prompt, đọc lịch sử và xác thực đường dẫn kết quả | Giữ `job.id` và `prompt_id` riêng để đối soát khi đứt kết nối |
| `gpu/fashion.py` · `gpu/workers/` · `gpu/fashion.json` | Engine ảnh → video lấy từ notebook A100: Qwen-Image-Edit-2511 BF16 tạo ảnh thử đồ từ ảnh người mẫu và trang phục, Wan2.2 I2V A14B GGUF Q4_K_M tạo video từ ảnh đã duyệt. Tải model ghim revision và SHA-256, có tiếp tục khi đứt. Mỗi model chạy trong tiến trình riêng bằng Python có CUDA của Colab (`FASHION_PYTHON`) và thư viện ghim trong thư mục riêng | Bật khi có `FASHION_ROOT`; không chạy chung với ComfyUI. Cần GPU BF16 ≥ 40 GB. Chuyển động do prompt tạo mới, không giữ video gốc |
| `gpu/workers/wearact_swap.py` | Video người mẫu + ảnh áo quần → cùng video với đồ mới, bằng WearAct-480p trên engine `fashion`. Mã WearAct tải ở commit ghim, chạy nguyên bản | Giấy phép CC BY-NC-ND 4.0, phi thương mại. Muốn dùng thương mại phải đổi model, ví dụ Wan2.2-Animate (Apache 2.0) |
| `gpu/state.py` | Bảng chuyển trạng thái job, quyết định khi API khởi động lại, phân loại lỗi `connection`, `media`, `oom`, `engine`, `reconcile`, `system` | Chuyển sai thứ tự là lỗi. Job `failed` có thêm trường `kind` |
| `gpu/doctor.py`, `gpu/weights.py` | Kiểm tra môi trường và ba trọng số theo `gpu/weights.json` | Chỉ tải khi chủ động dùng `--fetch`. Kiểm tra trước khi chạy không đo VRAM đỉnh |
| `workflows/`, `tests/`, `specs/` | Cấu hình chạy lại, kiểm thử, tiêu chí chấp nhận | Cố định seed, mốc bắt đầu, mask và đầu vào khi so hai model |

Bố cục, prompt, cấu hình và mã tác vụ gần nhất có thể còn trong trình duyệt. Tệp media được giữ trong phiên. JSON xuất từ Studio có thể chứa `cards` (vị trí thẻ) và `out` (cấu hình luồng nhiều ảnh → video). Khi gửi API, giao diện loại bỏ các trường này. Nếu viết client riêng, dùng cấu trúc ở `workflows/t4.studio.json`.

## 3. Hợp đồng API và vòng đời

| Yêu cầu | Phản hồi và cách xử lý |
| --- | --- |
| `GET /api/info` | Trả `engine` và tình trạng tìm thấy ffmpeg, ffprobe. Nhãn comfy chỉ cho biết cấu hình |
| `POST /api/jobs` | Header `X-Studio: 1`, multipart gồm `graph` dạng chuỗi JSON, `video`, `product` nếu thay đồ, `matte` nếu dùng mask video, `background` nếu nối node Ảnh nền (ghép cạnh ảnh trang phục thành một ảnh tham chiếu vì VACE chỉ đọc một ảnh; chỉ có tác dụng trong vùng mask, prompt mô tả vai trò của ảnh). Header `X-Request-Id` (UUID, tùy chọn): gửi lại cùng mã và cùng nội dung trả lại job cũ, khác nội dung trả 409. 202 trả `id` |
| `GET /api/jobs` | Liệt kê tác vụ đang chạy, hàng chờ theo thứ tự nhận và tối đa 20 lượt kết thúc gần đây. Trả thêm lý do tạm dừng nếu engine cần đối soát. |
| `POST /api/queue/resume` | Bỏ tạm dừng sau khi người dùng đã kiểm tra GPU, rồi chạy các lượt còn chờ theo thứ tự. |
| `GET /api/jobs/{id}` | Giao diện đọc trạng thái khoảng 1,8 giây/lần. `progress` (0–99 hoặc null) là % của bước đang chạy trên engine `fashion`. 404 nếu không có bản ghi |
| `GET /api/jobs/{id}/video` | 200 trả MP4 khi hoàn tất, 409 khi chưa có kết quả hoặc job là ảnh thử đồ |
| `POST /api/looks` | Header `X-Studio: 1`, `X-Request-Id` như trên. Multipart theo một trong hai dạng: 1–6 `images` với `settings` (JSON: `prompt` bắt buộc, `seed`, `steps` 20/30/40), "ảnh N" trong prompt là ảnh thứ N gửi lên; hoặc `person` và `garment` với `settings` (JSON: `edit` thay chỉ dẫn thử đồ có sẵn, `seed`, `steps`). Ảnh PNG, JPG, WebP, cạnh ≥ 240 px, ≤ 24 MP, ≤ 20 MiB. 202 trả `id` của job `kind=look`. Máy ComfyUI trả 422 |
| `POST /api/looks/{id}/edits` | Sửa một ảnh `look` đã xong bằng `settings` (JSON: `prompt`, `seed`, `steps`). Qwen chỉ đọc ảnh ghép đó, không đọc lại ảnh gốc. 202 trả job `kind=look` mới, ảnh cũ giữ nguyên |
| `POST /api/swaps` | Thay đồ trên video. Multipart gồm `video` (MP4 hoặc MOV, ≤ 100 MiB), 1–6 `images` (ảnh trang phục, theo thứ tự ảnh 1, ảnh 2…) và `settings` (JSON: `prompt`, `seconds` 3/5/10/15/20/30, `seed`). Header như trên. 202 trả job `kind=swap`, lấy MP4 ở `/api/jobs/{id}/video`. Trong `prompt`, "ảnh 2" hoặc "image 2" được đổi thành `[image2]` của WearAct; ảnh không được nhắc tới dùng câu mặc định. |
| `GET /api/jobs/{id}/image` | PNG ảnh thử đồ khi job `look` hoàn tất, 409 nếu chưa có |
| `POST /api/looks/{id}/clips` | `settings` (JSON: `motion`, `profile` test/3s/3s_HQ, `seconds` 1–5 thay độ dài của profile, `fps` 16/24/32, `seed`; Wan luôn tạo 16 fps, mức cao hơn do FFmpeg nội suy) cho một job `look` đã xong. 202 trả job `kind=clip`, video tải ở `/video`. Trên CPU cả hai job là bản mô phỏng `ai=false` |

API nhận tối đa 220 MiB cho cả yêu cầu, 100 MiB cho nguồn, 15 MiB cho sản phẩm và 100 MiB cho mask. Giao diện giới hạn mỗi ảnh ở 15 MiB. Lỗi 413 báo kích thước yêu cầu, 422 báo cấu hình hoặc tệp thiếu, 409 khi hàng đợi đầy, mã yêu cầu xung đột hoặc đầu ra chưa sẵn sàng. Lỗi giải mã và lỗi inference có thể phát sinh sau 202, cần xem trạng thái cuối.

`queued → preparing → validated` là phần chung. Nhánh CPU đi thẳng đến `done`. Nhánh AI đi qua `submitting → rendering → done`. Lỗi trong quá trình xử lý dẫn đến `failed`. Chỉ xem là render AI thành công khi `status=done`, `ai=true` và MP4 tải được.

API ghi `record.json` bằng cách thay tệp tạm trong `.local/jobs/{id}/`, có thể đổi thư mục gốc bằng `STUDIO_DATA`. Kết quả thành công lưu ở `result.mp4`. Chưa có tự dọn theo thời gian. Tệp trung gian nằm ở `work/` cho tới khi job kết thúc. Một worker chạy tối đa một lượt tại một thời điểm. API nhận tối đa bốn lượt chưa hoàn tất. Khi khởi động lại, API nạp các lượt còn chờ theo thứ tự đã lưu. Lượt ComfyUI đang thực thi được đối soát qua `prompt_id`, `client_id` hoặc MP4 mang mã tác vụ. Nếu không xác nhận được trạng thái của engine, hoặc API dừng giữa lượt Fashion, API giữ hàng đợi ở trạng thái tạm dừng để người vận hành kiểm tra tiến trình GPU.

## 4. Đánh giá lựa chọn kỹ thuật

**Vì sao dùng một API và một engine riêng?** FastAPI và FFmpeg chạy được trên máy phát triển. ComfyUI giữ môi trường PyTorch, CUDA và model độc lập. Cách này giảm số thành phần phải vận hành khi chỉ có một người và một GPU. Chi phí đánh đổi là cần cùng hệ thống tệp, xử lý tuần tự và phục hồi thủ công khi máy chết.

**Vì sao dùng Studio v1?** Cả hai màn hình cùng sửa một đồ thị có kiểu. Người dùng có thể thử nhanh bằng form rồi mở Workflow để chỉnh đường nối. Nếu đổi model, thêm bộ biên dịch hoặc bộ thực thi tương ứng sau bước kiểm tra đồ thị. Chỉ nâng phiên bản khi đầu vào hoặc ý nghĩa của node thay đổi. Không hỗ trợ nhập mọi workflow ComfyUI.

**Điểm yếu lớn nhất là mask.** Vùng chữ nhật cố định dễ cắt vào tay hoặc bỏ sót chân váy lúc xoay. Với clip có chuyển động, ưu tiên MP4 đen trắng cùng kích thước và mốc thời gian với nguồn. Hiện hệ thống chỉ đo tỷ lệ vùng trắng từng frame trên lưới 64 × 64, chấp nhận từ 0,1% đến dưới 92%. Mask hợp lệ về diện tích vẫn có thể lệch người. Chưa có tự tách đồ, DensePose hoặc theo dõi bàn tay. Ghép lại nền bằng mask có làm mềm biên và mã hóa lại nên có thể sai khác pixel.

**Rủi ro chi phí là gửi trùng.** API đọc lịch sử ComfyUI khoảng 2 giây/lần, tối đa 30 phút. Hết thời gian chờ có thể vẫn còn tác vụ chạy ở ComfyUI. Tra lịch sử theo `prompt_id`, kiểm tra hàng đợi và thư mục trước khi chạy lại. Ngắt SSH không tắt máy thuê. Giữ hai cổng trên loopback. Header của Studio không thay thế đăng nhập.

## 5. Kế hoạch kiểm chứng trước khi tăng chi phí

| Mốc | Thao tác | Điều kiện đi tiếp |
| --- | --- | --- |
| 01 · Mac | Chạy `make check`. Thử `preview.studio.json`, sau đó `zone.studio.json` và `matte.studio.json` với cùng clip | MP4 đúng hướng, không méo, đúng số frame. Kiểm tra trực quan mask ở đầu, giữa và cuối đoạn |
| 02 · GPU thử nghiệm | Chọn Wan 2.1 VACE 1.3B, chạy `make preflight` với đường dẫn ComfyUI rồi `make gpu`. Dùng preset T4, giảm còn 9 frame ở lượt đầu | Có `prompt_id`, `ai=true`, MP4 tải được. Ghi GPU, VRAM đỉnh, thời gian tải model và thời gian xử lý riêng |
| 03 · Đánh giá sản phẩm | Thử 17 frame, seed 42, 20 bước, compact. So nguồn và kết quả cùng thời điểm. Lặp với tay che áo và người xoay | Đúng kiểu dáng, màu, đường may. Mặt, tay, tóc, nền và hình in ổn định. Nếu sai vùng, chỉnh mask trước |
| 04 · Mở rộng | Tăng lên 49 frame rồi thử standard riêng. Đo lại với cùng clip, seed và model | Chỉ thử 14B hoặc engine khác khi có lỗi chất lượng lặp lại với mask tốt và ngân sách phù hợp |

Compact giới hạn cạnh ngắn/dài ở 288/512, standard ở 480/720, làm tròn theo bội 16. Với nguồn 9:16, compact cho 288 × 512. Ở 16 fps, 49 frame chiếm 3,0625 giây. Chuẩn bị clip dài ít nhất 3,1 giây tính từ mốc cắt. Tên preset T4 biểu thị mục tiêu thử nghiệm. Khả năng chạy và chất lượng trên T4 cần đo thực tế.

**Chỉ số quyết định** — Chia tổng tiền máy trong toàn bộ phiên, ổ đĩa và truyền dữ liệu cho số clip đạt tiêu chí. Tính cả thời gian khởi động và các lần thất bại. Nếu chưa có clip đạt, ghi số lần thử và tổng tiền đã chi. Tải MP4 và bản ghi trước khi dừng máy, kiểm tra cả phí lưu trữ.

## 6. Thứ tự phát triển sau bản này

1. **P0 · Kiểm chứng một lần chạy thật.** Ghi lại phiên bản ComfyUI, hash model, kích thước, thời gian từng bước, VRAM và kết quả duyệt. Thêm xem chồng mask lên nguồn theo từng frame trước khi bấm chạy.
2. **P0 · Chống tính tiền hai lần.** Thêm mã yêu cầu chống gửi trùng, trạng thái cần đối soát và phục hồi job theo lịch sử ComfyUI khi API khởi động lại. Kiểm thử cắt kết nối sau khi gửi prompt.
3. **P1 · Nâng chất lượng thay đồ.** Tự động phân đoạn, bảo vệ tay và mặt, cảnh báo frame mất người. Nếu thêm DensePose, kiểm tra pose rỗng độc lập với mask. So sánh VACE với Magic-TryOn trên cùng bộ clip trước khi chọn engine tiếp theo.
4. **P2 · Khi cần phục vụ nhiều người.** Thêm xác thực và quyền sở hữu tệp, chuyển trạng thái sang cơ sở dữ liệu, lưu media bằng URL ký có hạn và tách worker nhận việc có thời hạn. Chỉ thêm hàng đợi phân tán khi có nhiều worker hoặc cần tiếp tục sau khi máy hỏng.

Phạm vi đã kiểm tra gồm build giao diện, xử lý media CPU, đồ thị mẫu và giao thức ComfyUI mô phỏng. Chưa có số đo GPU thật cho bản tích hợp này.
