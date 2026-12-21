import { MaskReview } from "./MaskReview";
import {
  useEffect,
  useState,
  useRef,
  type ReactNode,
  type Dispatch,
  type SetStateAction,
} from "react";
import {
  Info,
  X,
  Plus,
  Database,
  Pencil,
  Trash2,
  FolderOpen,
  Sparkles,
  History,
  Expand,
  Maximize,
  RotateCw,
  ExternalLink,
  Download,
  Scan,
  ChevronDown,
  Eraser,
  Image as ImageIcon,
  Upload,
  Copy,
  SlidersHorizontal,
  ArrowRight,
  Undo2,
} from "lucide-react";
import type { Conf } from "./Studio";

type Asset = "video" | "matte" | "product";
type Obj<T> = Partial<Record<Asset, T>>;
type State<T> = Dispatch<SetStateAction<T>>;
type Props = {
  cfg: Conf;
  patch: (data: Partial<Conf>) => void;
  files: Obj<File>;
  urls: Obj<string>;
  names: Obj<string>;
  has: (k: string) => boolean;
  bank: File[];
  setBank: State<File[]>;
  onFile: (k: Asset, f?: File) => void;
  sample?: Awaited<ReturnType<typeof sampleFromSheet>>;
  sampleOn: boolean;
  onExample: () => void;
  onT4: () => void;
  promptHistory: string[];
  rememberPrompts: State<string[]>;
  standalone: boolean;
  submit: () => Promise<void>;
  disabled: boolean;
  busy: boolean;
  msg: string;
  message: (s: string) => void;
  ai: boolean;
  result: string;
  job: {
    id: string;
    ai?: boolean;
    error?: string;
    status: string;
    seconds?: number;
  } | null;
  stateText: string;
  config: object;
  applyJSON: (raw: string) => void;
  download: (obj: unknown, name: string) => void;
  reset: () => void;
  workflow: () => void;
  switchMask: (kind: "matte" | "zone") => void;
};
// These three sprites are present only in the private offline mockup.
// Read the existing product and model previews from the supplied UI reference.
export async function sampleFromSheet(url: string) {
  const img = new Image();
  img.src = url;
  await img.decode();
  const extract = async (
    x: number,
    y: number,
    w: number,
    h: number,
    name: string,
  ) => {
    const c = document.createElement("canvas");
    c.width = w;
    c.height = h;
    const g = c.getContext("2d")!;
    if (name === "look") {
      // The UI tooltip occupies a small strip in the empty photo margin.
      g.drawImage(img, x, y, w, h, 0, 0, w, h);
      g.drawImage(img, x + 72, y + 326, 176, 16, 72, 342, 176, 50);
      return c.toDataURL("image/jpeg", 0.94);
    }
    g.drawImage(img, x, y, w, h, 0, 0, w, h);
    const blob = await new Promise<Blob>((ok, no) =>
      c.toBlob((b) => (b ? ok(b) : no()), "image/png"),
    );
    return new File([blob], name + ".png", { type: blob.type });
  };
  return {
    person: (await extract(255, 180, 92, 123, "model")) as File,
    coat: (await extract(255, 469, 122, 123, "blazer")) as File,
    look: (await extract(749, 84, 1008, 1008, "look")) as string,
  };
}
function Icon({
  title,
  children,
  click,
  disabled = false,
}: {
  title: string;
  children: ReactNode;
  click: () => void;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      className="t-icon"
      title={title}
      aria-label={title}
      disabled={disabled}
      onClick={click}
    >
      {children}
    </button>
  );
}
function Thumb({ f }: { f: File }) {
  const [url, set] = useState("");
  useEffect(() => {
    const u = URL.createObjectURL(f);
    set(u);
    return () => URL.revokeObjectURL(u);
  }, [f]);
  return url ? <img src={url} alt={f.name} /> : null;
}
function Label({
  name,
  tip,
  required = false,
  count,
}: {
  name: string;
  tip: string;
  required?: boolean;
  count?: string;
}) {
  return (
    <div className="t-label">
      {name}
      {required && <em>*</em>}
      {count && <small>{count}</small>}
      <span tabIndex={0} title={tip} aria-label={tip}>
        <Info size={15} />
      </span>
    </div>
  );
}
const slots = [9, 17, 49];
const imageTypes = ["image/jpeg", "image/png", "image/webp"];
const extra =
  "Match the garment color, fabric texture, cut and seams to the reference. Preserve the person’s identity, pose, hands, lighting and camera framing. Keep the background stable across frames.";
export function TryOn(p: Props) {
  const { cfg: c, has, patch, urls, names, files, bank, job } = p;
  const [form, setForm] = useState(true),
    [raw, setRaw] = useState(""),
    [view, setView] = useState("preview");
  const [modal, setModal] = useState(""),
    [more, setMore] = useState(false),
    [editing, setEditing] = useState<Asset>();
  const [drag, dragging] = useState(""),
    [notice, note] = useState(""),
    [undo, setUndo] = useState<string | undefined>();
  const [paths, setPaths] = useState<Obj<string>>({});
  const [loading, setLoading] = useState<Asset>();
  async function fetchAsset(k: Asset) {
    const input = paths[k]?.trim();
    if (!input || loading) return;
    try {
      const url = new URL(input);
      if (url.protocol !== "https:" || url.username || url.password)
        throw Error();
      setLoading(k);
      const res = await fetch(url, {
        mode: "cors",
        credentials: "omit",
        referrerPolicy: "no-referrer",
        signal: AbortSignal.timeout(30000),
      });
      if (!res.ok || !res.body) throw Error();
      const type = res.headers.get("Content-Type")?.split(";")[0] || "";
      const cap = 1024 * 1024 * (type === "video/mp4" ? 100 : 15);
      const reader = res.body.getReader(),
        chunks: Uint8Array<ArrayBuffer>[] = [];
      let total = 0;
      while (true) {
        const part = await reader.read();
        if (part.done) break;
        total += part.value.length;
        if (total > cap) {
          await reader.cancel();
          throw Error();
        }
        chunks.push(new Uint8Array(part.value));
      }
      choose(k, [
        new File(chunks, url.pathname.split("/").at(-1) || k, { type }),
      ]);
    } catch {
      note(
        "Không tải được liên kết. Dùng HTTPS cho phép CORS hoặc chọn tệp từ máy.",
      );
    } finally {
      setLoading(undefined);
    }
  }

  const [expanded, expand] = useState(false);

  const [side, setSide] = useState("main");
  const [codes, setCodes] = useState(false);
  const image = files.video?.type.startsWith("image/");
  const [edited, mark] = useState(false);
  const showSample = p.sampleOn && !edited && p.sample;
  const result = p.result;
  const main = result || (showSample ? p.sample?.look : "") || urls.video;
  const visible =
    side === "garment"
      ? urls.product
      : side === "source"
        ? urls.video
        : side === "mask"
          ? urls.matte
          : main;
  const isVideo =
    side === "mask" ||
    (side === "source"
      ? !image
      : side === "main" && (!!result || (!showSample && !image)));
  const label =
    side === "mask"
      ? "Mask"
      : side === "source"
        ? "Nguồn"
        : side === "garment"
          ? "Trang phục"
          : result
            ? job?.ai
              ? "Kết quả AI"
              : "Clip kiểm tra · chưa thay đồ"
            : showSample
              ? "Ảnh mẫu từ giao diện tham khảo"
              : urls.video
                ? "Đầu vào · chưa thay đồ"
                : "Chưa có đầu vào";
  const canReview = !!(has("matte") && urls.matte && urls.video && !image);
  const reviewing = canReview && view === "mask";
  useEffect(() => {
    if (!canReview && view === "mask") setView("preview");
  }, [canReview, view]);
  const editingPrompt = has("text");
  const currentJob =
    job?.status === "failed"
      ? "Error"
      : p.busy
        ? p.stateText
        : result
          ? "Done"
          : "Idle";
  useEffect(() => {
    if (!notice) return;
    const h = setTimeout(() => note(""), 4500);
    return () => clearTimeout(h);
  }, [notice]);
  useEffect(() => {
    if (result) {
      setSide("main");
      setView("preview");
    }
  }, [result]);
  useEffect(() => {
    const close = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setModal("");
        expand(false);
        setMore(false);
        setCodes(false);
      }
    };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, []);
  function focus(side: string) {
    setSide(side);
    setView("preview");
    setModal("");
    setMore(false);
  }
  function choose(kind: Asset, list: File[], add = false) {
    if (!list.length) return;
    const isValid = (f: File) =>
      ((kind !== "matte" && imageTypes.includes(f.type)) ||
        (kind !== "product" && f.type === "video/mp4")) &&
      f.size > 0 &&
      f.size <= 1024 * 1024 * (f.type.startsWith("image/") ? 15 : 100);
    if (list.some((f) => !isValid(f))) {
      note(
        "Chọn ảnh JPG, PNG, WebP tối đa 15 MiB hoặc video MP4 tối đa 100 MiB đúng ô.",
      );
      return;
    }
    if (kind === "product") {
      const previous = bank.length
        ? bank
        : files.product
          ? [files.product]
          : [];
      const next = add
        ? previous.slice()
        : previous.filter((f) => f !== files.product);
      if (list.length + next.length > 8) {
        note("Tối đa 8 ảnh trang phục. Hãy xóa bớt trước khi thêm.");
        return;
      }
      next.push(...list);
      p.setBank(next);
    }
    setPaths((prev) => ({ ...prev, [kind]: "" }));
    p.onFile(kind, list[0]);
    focus(
      kind === "product" ? "garment" : kind === "video" ? "source" : "mask",
    );
  }
  const inputs = useRef<Partial<Record<string, HTMLInputElement | null>>>({});
  const browse = (k: Asset, add = false) =>
    inputs.current[k + (add ? "Add" : "")]?.click();
  function remove(k: Asset) {
    setPaths((prev) => ({ ...prev, [k]: "" }));
    if (k === "product") {
      const other = bank.filter((f) => f !== files.product);
      p.setBank(other);
      p.onFile("product", other[0]);
    } else p.onFile(k);
    focus(k === "video" ? "source" : "main");
  }
  function tile(k: Asset) {
    const isPic = k === "product" || (k === "video" && image);
    const name = names[k],
      u = urls[k];
    return (
      <div
        className={"t-drop " + (drag === k ? "drag" : "")}
        onDragOver={(e) => {
          e.preventDefault();
          dragging(k);
        }}
        onDragLeave={() => dragging("")}
        onDrop={(e) => {
          e.preventDefault();
          dragging("");
          choose(
            k,
            Array.from(e.dataTransfer.files),
            k === "product" && e.dataTransfer.files.length > 1,
          );
        }}
      >
        <input
          hidden
          type="file"
          aria-label={"Tải " + k}
          ref={(el) => {
            inputs.current[k] = el;
          }}
          accept={
            k === "video"
              ? "video/mp4,image/png,image/jpeg,image/webp"
              : isPic
                ? "image/png,image/jpeg,image/webp"
                : "video/mp4"
          }
          onChange={(e) => {
            choose(k, Array.from(e.target.files || []));
            e.target.value = "";
          }}
        />
        <div className="t-path">
          <input
            type="url"
            aria-label={"URL " + k}
            placeholder={name || "Dán URL HTTPS hoặc chọn tệp"}
            value={paths[k] || ""}
            title={name || "Dán URL HTTPS và nhấn Enter"}
            onChange={(e) =>
              setPaths((prev) => ({ ...prev, [k]: e.target.value }))
            }
            onKeyDown={(e) => {
              if (e.key === "Enter") fetchAsset(k);
            }}
          />
          {paths[k] && (
            <Icon
              title="Tải từ URL"
              disabled={!!loading}
              click={() => fetchAsset(k)}
            >
              <ArrowRight />
            </Icon>
          )}
          <Icon title={"Mở tệp " + k} click={() => browse(k)}>
            <FolderOpen />
          </Icon>
          <Icon
            title="Thư viện phiên này"
            click={() => {
              setEditing(k);
              setModal("lib");
            }}
          >
            <Database />
          </Icon>
          {k === "product" && (
            <Icon
              title="Xóa danh sách trang phục"
              disabled={!u}
              click={() => {
                setPaths((prev) => ({ ...prev, product: "" }));
                p.setBank([]);
                p.onFile(k);
                focus("main");
              }}
            >
              <Trash2 />
            </Icon>
          )}
        </div>
        <button className="t-upload" onClick={() => browse(k)}>
          Kéo thả hoặc bấm để tải lên
        </button>
        {u ? (
          <div className="t-thumbline">
            <button
              title="Xem đầu vào"
              className={"t-thumb " + (k === "product" ? "square" : "")}
              onClick={() =>
                focus(
                  k === "product"
                    ? "garment"
                    : k === "video"
                      ? "source"
                      : "mask",
                )
              }
            >
              {isPic ? (
                <img alt={name || k} src={u} />
              ) : (
                <video key={u} muted playsInline preload="metadata" src={u} />
              )}
            </button>
            <div className="t-flex" />
            <Icon title="Thay tệp" click={() => browse(k)}>
              <Pencil />
            </Icon>
            <Icon title={"Bỏ " + k} click={() => remove(k)}>
              <X />
            </Icon>
          </div>
        ) : (
          <button className="t-placeholder" onClick={() => browse(k)}>
            <Upload />{" "}
            {k === "video"
              ? "Ảnh người mẫu hoặc MP4"
              : k === "product"
                ? "PNG, JPG, WebP"
                : "Video mask MP4"}
          </button>
        )}
        {k === "product" && bank.length > 1 && (
          <div className="t-gallery">
            {bank.map((f, i) => (
              <button
                key={i}
                className={f === files.product ? "picked" : ""}
                title={"Chọn " + f.name}
                onClick={() => {
                  p.onFile("product", f);
                  focus("garment");
                }}
              >
                <Thumb f={f} />
              </button>
            ))}
          </div>
        )}
      </div>
    );
  }
  function changePrompt(val: string) {
    patch({ prompt: val });
    mark(true);
  }
  function memorise() {
    if (c.prompt.trim())
      p.rememberPrompts((h) =>
        [c.prompt, ...h.filter((t) => t !== c.prompt)].slice(0, 8),
      );
  }
  function enhance() {
    if (c.prompt.includes(extra)) {
      note("Prompt đã có hướng dẫn giữ dáng và khung hình.");
      return;
    }
    memorise();
    setUndo(c.prompt);
    changePrompt(
      (
        (c.prompt.trim() ||
          "Dress the person in the selected reference garment.") +
        " " +
        extra
      ).slice(0, 1500),
    );
    note("Đã bổ sung hướng dẫn bằng mẫu cục bộ.");
  }
  function reset() {
    setPaths({});
    setCodes(false);
    if (p.sample) {
      p.onExample();
    } else {
      p.reset();
      p.setBank([]);
      for (const k of ["video", "matte", "product"] as Asset[]) p.onFile(k);
    }
    setUndo(undefined);
    mark(false);
    setForm(true);
    focus("main");
  }
  function asJSON() {
    return JSON.stringify(
      {
        workflow: p.config,
        inputs: {
          source: names.video,
          garment: has("product") ? names.product : undefined,
          mask: has("matte") ? names.matte : undefined,
        },
        preview: label,
        job: job || null,
      },
      null,
      2,
    );
  }
  function downloadVisible() {
    if (view === "json") {
      p.download(JSON.parse(asJSON()), "tryon.json");
      return;
    }
    if (!visible) return;
    const a = document.createElement("a");
    a.href = visible;
    a.download =
      side === "garment"
        ? files.product?.name || "garment.png"
        : side === "mask"
          ? files.matte?.name || "mask.mp4"
          : side === "main" && result
            ? "try-on.mp4"
            : side === "main" && showSample
              ? "example.jpg"
              : files.video?.name || "source.mp4";
    a.click();
  }
  function displayMedia() {
    if (!visible)
      return (
        <div className="t-no">
          <ImageIcon size={38} />
          <b>Chưa có bản xem trước</b>
          <button onClick={() => browse("video")}>Chọn ảnh hoặc video</button>
        </div>
      );
    const region =
      has("zone") &&
      (side === "source" || (side === "main" && !result && !showSample)) &&
      more;
    const [l, t, r, b] = c.roi;
    return (
      <div
        className={
          "t-object " +
          (showSample && !result && side === "main" ? "t-example" : "")
        }
      >
        {isVideo ? (
          <video key={visible} muted playsInline controls loop src={visible} />
        ) : (
          <img alt={label} src={visible} />
        )}
        {region && (
          <div
            className="t-roi"
            style={{
              left: l + "%",
              top: t + "%",
              width: r - l + "%",
              height: b - t + "%",
            }}
          />
        )}
      </div>
    );
  }
  function selectDemo(coat: boolean) {
    note("");
    p.message("");
    setPaths({});
    if (coat) p.onExample();
    else p.onT4();
    mark(false);
    setUndo(undefined);
    focus("main");
    setForm(true);
  }
  const count = bank.length || Number(!!urls.product);
  const err = p.msg || job?.error;
  const promptField = (
    <textarea
      aria-label="Prompt"
      value={c.prompt}
      onChange={(e) => changePrompt(e.target.value)}
      onBlur={memorise}
      maxLength={1500}
      placeholder=""
    />
  );
  const launch = async () => {
    note("");
    if (Object.values(paths).some((v) => v?.trim())) {
      note("Nhấn Enter để tải liên kết hoặc xóa URL còn chờ.");
      return;
    }
    memorise();
    setCodes(false);
    setView("preview");
    setSide("main");
    if (!form) {
      note("Áp dụng JSON trước khi chạy.");
      return;
    }
    await p.submit();
  };
  return (
    <div className="try-desktop">
      <section className="t-left">
        <div className="t-head">
          <strong>Input</strong>
          <div className="t-flex" />
          <select
            aria-label="Chế độ nhập"
            value={form ? "Form" : "JSON"}
            onChange={(e) => {
              setCodes(false);
              note("");
              p.message("");
              setRaw(JSON.stringify(p.config, null, 2));
              setForm(e.target.value === "Form");
            }}
          >
            <option>Form</option>
            <option>JSON</option>
          </select>
        </div>
        <div className="t-scroll">
          {form ? (
            <>
              {has("video") && (
                <div className="t-group">
                  <Label
                    name={image || !urls.video ? "image" : "video"}
                    required
                    tip="Chọn ảnh người mẫu hoặc video MP4. Ảnh sẽ được lặp thành clip tĩnh."
                  />
                  {tile("video")}
                </div>
              )}
              {has("product") && (
                <div className="t-group">
                  <Label
                    name="clothes_images"
                    required
                    count={count + "/8"}
                    tip="Giữ tối đa tám ảnh để chọn. VACE chỉ dùng ảnh đang chọn."
                  />
                  {tile("product")}
                  <input
                    hidden
                    type="file"
                    multiple
                    aria-label="Thêm trang phục"
                    accept="image/png,image/jpeg,image/webp"
                    ref={(el) => {
                      inputs.current.productAdd = el;
                    }}
                    onChange={(e) => {
                      choose("product", Array.from(e.target.files || []), true);
                      e.target.value = "";
                    }}
                  />
                  <button
                    className="t-add"
                    disabled={count >= 8}
                    onClick={() => browse("product", true)}
                  >
                    <Plus size={16} />
                    Add Item
                  </button>
                  {count > 1 && (
                    <small>Chỉ ảnh có viền xanh được dùng cho lượt chạy.</small>
                  )}
                </div>
              )}
              {editingPrompt && (
                <div className="t-group t-prompt">
                  <div className="t-headline">
                    <Label
                      name="prompt"
                      tip="Bổ sung mô tả trang phục và các chi tiết muốn giữ."
                    />
                    <div className="t-flex" />
                    <button
                      className="t-enhance"
                      title="Thêm hướng dẫn bằng mẫu có sẵn"
                      onClick={enhance}
                    >
                      <Sparkles size={16} />
                      Prompt Enhancer
                    </button>
                    {undo !== undefined ? (
                      <Icon
                        title="Hoàn tác prompt"
                        click={() => {
                          changePrompt(undo);
                          setUndo(undefined);
                        }}
                      >
                        <Undo2 />
                      </Icon>
                    ) : (
                      <Icon
                        title="Lịch sử prompt"
                        click={() => setModal("history")}
                      >
                        <History />
                      </Icon>
                    )}
                    <Icon
                      title="Mở rộng prompt"
                      click={() => setModal("prompt")}
                    >
                      <Expand />
                    </Icon>
                  </div>
                  {promptField}
                </div>
              )}
              <div className="t-group t-duration">
                <Label
                  name="duration"
                  tip="Thời lượng thực ở 16 fps, gồm 9, 17 hoặc 49 khung hình."
                />
                <div className="t-slider">
                  <input
                    aria-label="Thời lượng"
                    type="range"
                    min="0"
                    max="2"
                    value={slots.indexOf(c.frames)}
                    onChange={(e) => patch({ frames: slots[+e.target.value] })}
                  />
                  <select
                    aria-label="Số khung hình"
                    value={c.frames}
                    onChange={(e) => patch({ frames: +e.target.value })}
                  >
                    {slots.map((n) => (
                      <option key={n} value={n}>
                        {(n / 16).toFixed(2)} s
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              {has("matte") && (
                <div className="t-group">
                  <Label
                    name="mask"
                    required
                    tip="Màu trắng là vùng sửa, cùng kích thước và thời gian với video gốc."
                  />
                  {tile("matte")}
                </div>
              )}
              <button
                className="t-more"
                aria-expanded={more}
                onClick={() => {
                  setMore(!more);
                  if (!more) {
                    setSide("source");
                    setView("preview");
                  }
                }}
              >
                <SlidersHorizontal size={15} />
                Thông số & vùng sửa
                <div className="t-flex" />
                <ChevronDown size={15} />
              </button>
              {more && (
                <div className="t-options">
                  {has("tryon") && (
                    <>
                      <label>
                        Model
                        <select
                          value={c.model}
                          onChange={(e) => patch({ model: e.target.value })}
                        >
                          <option value="1.3B">Wan VACE 1.3B</option>
                          <option value="14B">Wan VACE 14B</option>
                        </select>
                      </label>
                      <label>
                        Giới hạn khung
                        <select
                          value={c.size}
                          onChange={(e) => patch({ size: e.target.value })}
                        >
                          <option value="compact">288 × 512</option>
                          <option value="standard">480 × 720</option>
                        </select>
                      </label>
                      <label>
                        Steps
                        <input
                          type="number"
                          min="4"
                          max="50"
                          value={c.steps}
                          onChange={(e) => patch({ steps: +e.target.value })}
                        />
                      </label>
                      <label>
                        Seed
                        <input
                          type="number"
                          min="0"
                          value={c.seed}
                          onChange={(e) => patch({ seed: +e.target.value })}
                        />
                      </label>
                    </>
                  )}
                  {has("clip") && !image && (
                    <label>
                      Bắt đầu (s)
                      <input
                        type="number"
                        min="0"
                        step=".01"
                        value={c.start}
                        onChange={(e) => patch({ start: +e.target.value })}
                      />
                    </label>
                  )}
                  {(has("zone") || has("matte")) && (
                    <label>
                      Vùng sửa
                      <select
                        value={has("matte") ? "matte" : "zone"}
                        onChange={(e) =>
                          p.switchMask(e.target.value as "matte" | "zone")
                        }
                      >
                        <option value="zone">Hình chữ nhật</option>
                        <option value="matte">Video mask</option>
                      </select>
                    </label>
                  )}
                  {has("zone") &&
                    ["Trái", "Trên", "Phải", "Dưới"].map((n, i) => (
                      <label key={n}>
                        {n} · {c.roi[i]}%
                        <input
                          type="range"
                          min="0"
                          max="100"
                          value={c.roi[i]}
                          onChange={(e) => {
                            const r = c.roi.slice();
                            r[i] = +e.target.value;
                            if (r[2] - r[0] >= 3 && r[3] - r[1] >= 3)
                              patch({ roi: r });
                          }}
                        />
                      </label>
                    ))}
                  <button onClick={p.workflow}>
                    Mở Workflow <ArrowRight size={15} />
                  </button>
                </div>
              )}
            </>
          ) : (
            <div className="t-config">
              <textarea
                aria-label="Workflow JSON"
                value={raw}
                onChange={(e) => setRaw(e.target.value)}
              />
              <button
                onClick={() => {
                  try {
                    p.applyJSON(raw);
                    setForm(true);
                    note("Đã áp dụng JSON Studio v1.");
                  } catch {
                    note("JSON Studio v1 không hợp lệ.");
                  }
                }}
              >
                Áp dụng JSON
              </button>
            </div>
          )}
        </div>
        <div className="t-actions">
          {(notice || err) && (
            <button
              role="status"
              className="t-message"
              onClick={() => {
                note("");
                p.message("");
              }}
            >
              {notice || err}
              <X size={14} />
            </button>
          )}
          {codes && (
            <div className="t-actions-menu">
              {p.standalone && (
                <>
                  <button
                    onClick={() => {
                      selectDemo(true);
                      setCodes(false);
                    }}
                  >
                    Mẫu áo khoác
                  </button>
                  <button
                    onClick={() => {
                      selectDemo(false);
                      setCodes(false);
                    }}
                  >
                    Mẫu váy hồng · T4
                  </button>
                </>
              )}
              <button
                onClick={() => {
                  p.download(p.config, "workflow.studio.json");
                  setCodes(false);
                }}
              >
                Lưu workflow JSON
              </button>
              <button onClick={p.workflow}>Mở trình dựng node</button>
            </div>
          )}
          <div className="t-run">
            <Icon title="Khôi phục mẫu ban đầu" click={reset}>
              <Eraser />
            </Icon>
            <button disabled={p.disabled} onClick={launch}>
              {p.busy
                ? p.stateText
                : p.ai
                  ? "Generate"
                  : p.standalone
                    ? "Kiểm tra workflow"
                    : "Kiểm tra trên CPU"}
            </button>
            <Icon title="Tùy chọn chạy" click={() => setCodes(!codes)}>
              <ChevronDown />
            </Icon>
          </div>
          <div className="t-fine">
            {p.standalone
              ? "Bản mẫu · Không chạy GPU"
              : p.ai
                ? "Một lượt GPU · Có thể phát sinh phí"
                : "CPU · Kiểm tra đầu vào, chưa thay đồ"}
          </div>
        </div>
      </section>
      <section className={"t-right" + (expanded ? " t-full" : "")}>
        <div className="t-head">
          <span
            className={
              "t-status " + (p.busy ? "running" : job?.error ? "fail" : "")
            }
          >
            <i />
            {currentJob}
          </span>
          <div className="t-flex" />
          <Icon title="Quay về bản xem chính" click={() => focus("main")}>
            <RotateCw />
          </Icon>
          <Icon
            title="Tải xuống"
            disabled={reviewing || (!visible && view !== "json")}
            click={downloadVisible}
          >
            <Download />
          </Icon>
          <Icon
            title="Mở riêng"
            disabled={reviewing || !visible || view === "json"}
            click={() => {
              if (!visible) return;
              if (visible.startsWith("data:")) {
                const target = window.open("about:blank", "_blank");
                if (!target) {
                  note("Trình duyệt đang chặn cửa sổ mới.");
                  return;
                }
                target.opener = null;
                const elem = target.document.createElement(
                  isVideo ? "video" : "img",
                );
                elem.src = visible;
                if (elem instanceof HTMLVideoElement) elem.controls = true;
                elem.style.cssText = "max-width:100%;max-height:100vh";
                target.document.body.style.cssText =
                  "margin:0;display:grid;place-items:center;background:#141416;height:100vh";
                target.document.body.append(elem);
              } else window.open(visible, "_blank", "noopener");
            }}
          >
            <ExternalLink />
          </Icon>
          <Icon
            title={expanded ? "Thu nhỏ" : "Toàn màn hình"}
            click={() => expand(!expanded)}
          >
            <Scan />
          </Icon>
          <div className="t-tabs">
            {["preview", "json"].map((k) => (
              <button
                className={view === k ? "current" : ""}
                key={k}
                onClick={() => setView(k)}
              >
                {k === "preview" ? "Preview" : "JSON"}
              </button>
            ))}
          </div>
        </div>
        {reviewing ? (
          <MaskReview source={urls.video!} mask={urls.matte!}
            start={has("clip") ? c.start : 0} frames={c.frames} />
        ) : view !== "json" ? (
          <div className="t-stage">{displayMedia()}</div>
        ) : (
          <div className="t-json">
            <pre>{asJSON()}</pre>
            <Icon
              title="Sao chép JSON"
              click={async () => {
                try {
                  await navigator.clipboard.writeText(asJSON());
                  note("Đã sao chép JSON.");
                } catch {
                  note("Bấm Tải xuống để lưu JSON.");
                }
              }}
            >
              <Copy />
            </Icon>
          </div>
        )}
        <footer>
          <span>{reviewing ? "Xanh nhạt · Vùng sẽ sửa" : label}</span>
          <div className="t-flex" />
          {canReview && (
            <button className="review-open" onClick={() => setView(reviewing ? "preview" : "mask")}>
              {reviewing ? "Đóng lớp mask" : "Soi mask"}
            </button>
          )}
          {p.standalone && showSample && !result && side === "main" && (
            <button className="review-open" onClick={() => selectDemo(false)}>Thử video váy hồng</button>
          )}
          {!reviewing && (showSample || result || side !== "main") && (
            <button onClick={() => focus(side === "main" ? "source" : "main")}>
              {side === "main" ? "Xem nguồn" : "Về bản chính"}
            </button>
          )}
        </footer>
      </section>
      {modal && (
        <div className="t-modal" onClick={() => setModal("")}>
          <div
            role="dialog"
            aria-modal="true"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="t-head">
              <strong>
                {modal === "prompt"
                  ? "Prompt"
                  : modal === "history"
                    ? "Lịch sử prompt"
                    : "Thư viện phiên này"}
              </strong>
              <div className="t-flex" />
              <Icon title="Đóng" click={() => setModal("")}>
                <X />
              </Icon>
            </div>
            {modal === "prompt" ? (
              promptField
            ) : modal === "history" ? (
              <>
                {p.promptHistory.length ? (
                  p.promptHistory.map((t) => (
                    <button
                      key={t}
                      onClick={() => {
                        changePrompt(t);
                        setModal("");
                      }}
                    >
                      {t}
                    </button>
                  ))
                ) : (
                  <p>Chưa có prompt đã chỉnh.</p>
                )}
              </>
            ) : (
              <>
                {p.sample && (
                  <button onClick={() => selectDemo(true)}>
                    Bộ mẫu · Áo khoác xám
                  </button>
                )}
                {p.standalone && (
                  <button onClick={() => selectDemo(false)}>
                    Bộ mẫu · Video và váy hồng trên T4
                  </button>
                )}
                {editing === "product" &&
                  bank.map((f, i) => (
                    <button
                      key={i}
                      onClick={() => {
                        p.onFile("product", f);
                        focus("garment");
                      }}
                    >
                      <Thumb f={f} />
                      {f.name}
                    </button>
                  ))}
                {editing && (
                  <button
                    onClick={() => {
                      setModal("");
                      browse(editing);
                    }}
                  >
                    <FolderOpen size={16} /> Chọn tệp từ máy
                  </button>
                )}
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
