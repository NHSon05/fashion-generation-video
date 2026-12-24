"use client";

import React, { useEffect, useState } from "react";
import {
  ReactFlow,
  MiniMap,
  BaseEdge,
  getBezierPath,
  useInternalNode,
  type EdgeProps,
  BackgroundVariant,
  type ReactFlowInstance,
  Background,
  Handle,
  Position,
  addEdge,
  type Node,
  type Edge,
  type NodeProps,
  useNodesState,
  useEdgesState,
} from "@xyflow/react";
import {
  Workflow,
  Cpu,
  X,
  Clapperboard,
  BookOpen,
  Boxes,
  LayoutTemplate,
  History,
  CircleHelp,
  Undo2,
  Redo2,
  Minus,
  Maximize,
  Map as MapIcon,
  LayoutGrid,
  Shirt,
  Mountain,
  Film,
  Scan,
  TextCursorInput,
  ArrowDownToLine,
  Focus,
  Layers,
  Scissors,
  Plus,
  Play,
  Download,
  Upload,
  SquareTerminal,
  Monitor,
  Check,
  Files,
} from "lucide-react";
import { TryOn, sampleFromSheet } from "./TryOn";
import { LookVideo } from "./LookVideo";

const kinds = [
  "video",
  "product",
  "background",
  "zone",
  "matte",
  "text",
  "clip",
  "tryon",
  "export",
] as const;
type Kind = (typeof kinds)[number];
type Asset = "video" | "matte" | "product" | "background";
const assets: Asset[] = ["video", "product", "matte", "background"];
const title: Record<Kind, string> = {
  video: "Video gốc",
  product: "Ảnh sản phẩm",
  background: "Ảnh nền",
  zone: "Vùng cố định",
  matte: "Video mask",
  text: "Mô tả",
  clip: "Cắt đoạn",
  tryon: "Thay đồ",
  export: "Xuất MP4",
};
const icons = {
  video: Film,
  product: Shirt,
  background: Mountain,
  zone: Scan,
  matte: Focus,
  text: TextCursorInput,
  clip: Scissors,
  tryon: Layers,
  export: ArrowDownToLine,
};
const sockets: Record<string, Record<string, Kind[]>> = {
  clip: { video: ["video"] },
  tryon: {
    video: ["video", "clip"],
    product: ["product"],
    mask: ["zone", "matte"],
    prompt: ["text"],
    background: ["background"],
  },
  export: { video: ["video", "clip", "tryon"] },
};
const pos: Record<Kind, number[]> = {
  video: [0, 0],
  clip: [310, 0],
  product: [310, 200],
  background: [0, 680],
  matte: [0, 369],
  zone: [0, 369],
  text: [310, 520],
  tryon: [662, 116],
  export: [1032, 116],
};
const colors: Record<string, string> = {
  video: "#6cb7ff",
  product: "#f7adbc",
  mask: "#edbe76",
  prompt: "#bcb1ff",
  background: "#7fd6e8",
  tryon: "#b6ed88",
  export: "#9ce8c5",
};
const outputs: Record<string, string> = {
  product: "product",
  background: "background",
  zone: "mask",
  matte: "mask",
  text: "prompt",
};
const portColor = (k: string) => colors[outputs[k] || "video"];
const init = {
  start: 0,
  size: "compact",
  frames: 17,
  model: "1.3B",
  steps: 20,
  seed: 42,
  roi: [24, 18, 76, 83],
  prompt:
    "The person wears the exact blush pink A-line midi dress in the reference, with two wide shoulder straps, a softly curved neckline raised in the center and vertical princess seams. Hem at mid-calf. Preserve face, hair, hands, pose, lighting and background.",
};
export type Conf = typeof init;
const node = (id: Kind, x = pos[id][0], y = pos[id][1]): Node => ({
  id,
  type: "block",
  position: { x, y },
  data: {},
});
function MaskWire(p: EdgeProps) {
  const panel = useInternalNode("product");
  const [standard] = getBezierPath(p);
  let d = standard;
  const { sourceX: x, sourceY: y, targetX: a, targetY: b } = p;
  if (panel) {
    const { x: left, y: top } = panel.internals.positionAbsolute,
      right = left + (panel.measured.width || 265),
      bottom = top + (panel.measured.height || 297);
    if (
      x < left - 20 &&
      a > right + 38 &&
      y > top &&
      y < bottom + 16 &&
      b < bottom
    ) {
      const lane = bottom + 13,
        mid = right + (a - right) * 0.64;
      d =
        "M " +
        x +
        " " +
        y +
        " C " +
        (left - 10) +
        " " +
        y +
        " " +
        (left - 52) +
        " " +
        lane +
        " " +
        left +
        " " +
        lane +
        " H " +
        (right + 8) +
        " C " +
        mid +
        " " +
        lane +
        " " +
        (mid - 12) +
        " " +
        b +
        " " +
        a +
        " " +
        b;
    }
  }
  return <BaseEdge id={p.id} path={d} style={p.style} interactionWidth={14} />;
}
const edgeTypes = { mask: MaskWire };
const edge = (source: string, target: string, targetHandle: string): Edge => ({
  id: source + "-" + target + "-" + targetHandle,
  source,
  target,
  targetHandle,
  type: targetHandle === "mask" ? "mask" : "default",
  style: { stroke: portColor(source), strokeWidth: 2.6 },
});
const preset = (mask: Kind = "zone") => ({
  nodes: (
    ["video", "clip", "product", mask, "text", "tryon", "export"] as Kind[]
  ).map((id) => node(id)),
  edges: [
    edge("video", "clip", "video"),
    edge("clip", "tryon", "video"),
    edge("product", "tryon", "product"),
    edge(mask, "tryon", "mask"),
    edge("text", "tryon", "prompt"),
    edge("tryon", "export", "video"),
  ],
  settings: { ...init },
});
const valid = (id: Kind) => kinds.includes(id);
function unpack(raw: string) {
  const v = JSON.parse(raw);
  if (
    v.version !== 1 ||
    !Array.isArray(v.nodes) ||
    v.nodes.length > 8 ||
    !v.nodes.every(valid) ||
    new Set(v.nodes).size !== v.nodes.length ||
    !Array.isArray(v.edges) ||
    v.edges.length > 10
  )
    throw Error();
  const s = v.settings;
  if (
    !s ||
    !["1.3B", "14B"].includes(s.model) ||
    ![9, 17, 49].includes(s.frames) ||
    typeof s.prompt !== "string" ||
    !Array.isArray(s.roi) ||
    s.roi.length !== 4 ||
    ![...s.roi, s.seed, s.steps, s.start].every(Number.isFinite)
  )
    throw Error();
  const nodes: Node[] = v.nodes.map((id: Kind) => {
    const p = v.layout?.[id];
    return p && [p.x, p.y].every(Number.isFinite)
      ? node(id, p.x, p.y)
      : node(id);
  });
  const edges: Edge[] = v.edges.map(([a, b, p]: [Kind, Kind, string]) => {
    if (
      !v.nodes.includes(a) ||
      !v.nodes.includes(b) ||
      !Object.hasOwn(sockets[b] || {}, p) ||
      !sockets[b]?.[p]?.includes(a)
    )
      throw Error();
    return edge(a, b, p);
  });
  return {
    nodes,
    edges,
    settings: {
      ...init,
      ...s,
      size: s.size === "compact" ? "compact" : "standard",
    } as Conf,
  };
}
function start() {
  try {
    return unpack(storage.get("fashion.v1") || "");
  } catch {
    return preset(standalone ? "matte" : "zone");
  }
}
const standalone = typeof (window as any).__fashionDemo !== "undefined";
const demo = (window as any).__fashionDemo || {};
const storage = {
  get(k: string) {
    try {
      return localStorage.getItem((standalone ? "sample." : "") + k);
    } catch {
      return null;
    }
  },
  set(k: string, v: string) {
    try {
      localStorage.setItem((standalone ? "sample." : "") + k, v);
    } catch {}
  },
  del(k: string) {
    try {
      localStorage.removeItem((standalone ? "sample." : "") + k);
    } catch {}
  },
};
if (
  standalone &&
  !document
    .createElement("video")
    .canPlayType('video/mp4; codecs="avc1.42E01E"')
) {
  for (const k of ["video", "matte"])
    if (demo[k + "Webm"]) demo[k] = demo[k + "Webm"];
}
const hadGraph = !!storage.get("fashion.v1");
const initial = start();
if (!hadGraph && !standalone) initial.settings.prompt = "";
type Tools = {
  cfg: Conf;
  patch: (s: Partial<Conf>) => void;
  pick: (k: Asset, f: File) => void;
  urls: Partial<Record<Asset, string>>;
  names: Partial<Record<Asset, string>>;
  result: string;
  status: string;
  drop: (id: Kind) => void;
  swap: (kind: "matte" | "zone") => void;
};
const titles: Record<Kind, string> = {
  video: "Load Video",
  product: "Load Image",
  background: "Load Background",
  matte: "Load Mask",
  zone: "Mask Region",
  clip: "Video Clip",
  text: "Positive Prompt",
  tryon: "Wan VACE • Try-On",
  export: "Save Video",
};
const colorOf = (k: Kind) =>
  k === "export" ? "#69d7ac" : k === "tryon" ? "#a599ff" : portColor(k);
function Block({ id, data, selected }: NodeProps) {
  const kind = id as Kind,
    I = icons[kind],
    {
      cfg: c,
      patch,
      pick,
      urls,
      names,
      result,
      status,
      drop,
      swap,
    } = data.t as Tools;
  const input = Object.keys(sockets[id] || {}),
    asset = kind as Asset;
  const numeric = (
    label: string,
    key: "start" | "steps" | "seed",
    min: number,
    max: number,
  ) => (
    <label className="widget">
      {label}
      <input
        aria-label={label}
        type="number"
        min={min}
        max={max}
        step={key === "start" ? 0.01 : 1}
        value={c[key]}
        onChange={(e) => patch({ [key]: Number(e.target.value) })}
      />
    </label>
  );
  const [playing, play] = useState(false);
  const upload = (assets as string[]).includes(id);
  const still = id === "product" || id === "background";
  const out = id === "tryon" ? "video" : outputs[id] || "video";
  return (
    <div
      className={"block n-" + id + (selected ? " chosen" : "")}
      style={{ "--accent": colorOf(kind) } as React.CSSProperties}
    >
      <div className="nodeLabel">
        <I size={16} />
        {titles[kind]}
        <button
          className="nodrag"
          title={"Xóa " + title[kind]}
          onClick={() => drop(kind)}
        >
          <X size={14} />
        </button>
      </div>
      {id !== "export" && (
        <>
          <Handle
            type="source"
            position={Position.Right}
            style={{ top: 56, background: portColor(id) }}
          />
          <span className="outLabel">{out.toUpperCase()}</span>
        </>
      )}
      {input.map((p, i) => (
        <div key={p} className="socket">
          <Handle
            type="target"
            id={p}
            position={Position.Left}
            style={{ top: 56 + i * 25, background: colors[p] }}
          />
          {p === "product"
            ? "reference_image"
            : p === "background"
              ? "background_image"
              : p === "mask"
                ? "control_mask"
                : p === "video" && id === "tryon"
                  ? "control_video"
                  : p}
        </div>
      ))}
      {input.length === 0 && (
        <div className="socket">{id === "text" ? "Văn bản" : title[kind]}</div>
      )}
      <div className="fields nodrag nowheel nopan">
        {upload && (
          <>
            <label className="slot">
              <Upload size={14} />
              <span>{names[asset] || "Chọn tệp"}</span>
              <input
                type="file"
                hidden
                aria-label={title[kind]}
                accept={
                  still
                    ? "image/jpeg,image/png,image/webp"
                    : id === "video"
                      ? "image/jpeg,image/png,image/webp,video/mp4"
                      : "video/mp4"
                }
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) pick(asset, f);
                  e.target.value = "";
                }}
              />
            </label>
            <div className="media">
              {urls[asset] ? (
                still || (id === "video" && Boolean(data.still)) ? (
                  <img
                    alt={id === "video" ? "Ảnh người mẫu" : title[kind]}
                    src={urls[asset]}
                  />
                ) : standalone &&
                  names[asset]?.startsWith("Mẫu · ") &&
                  !playing ? (
                  <button
                    className="poster"
                    title="Phát video mẫu"
                    onClick={() => play(true)}
                  >
                    <img src={demo[asset + "Poster"]} alt={title[kind]} />
                    <Play fill="currentColor" size={28} />
                  </button>
                ) : (
                  <video
                    autoPlay={playing}
                    key={urls[asset]}
                    src={urls[asset]}
                    poster={
                      !names[asset]?.startsWith("Mẫu · ")
                        ? undefined
                        : demo[asset + "Poster"]
                    }
                    preload="metadata"
                    muted
                    loop
                    playsInline
                    controls
                  />
                )
              ) : (
                <label className="placeholder">
                  <I size={30} />
                  {id === "product"
                    ? "Chọn ảnh trang phục"
                    : id === "background"
                      ? "Chọn ảnh nền"
                      : "Chọn video MP4"}
                  <input
                    hidden
                    type="file"
                    accept={
                      still ? "image/jpeg,image/png,image/webp" : "video/mp4"
                    }
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) pick(asset, f);
                    }}
                  />
                </label>
              )}
            </div>
          </>
        )}
        {id === "matte" && (
          <button onClick={() => swap("zone")} className="minor">
            <Scan size={14} />
            Dùng vùng cố định
          </button>
        )}
        {id === "zone" && (
          <>
            {["Trái", "Trên", "Phải", "Dưới"].map((name, i) => (
              <label className="widget" key={name}>
                {name}
                <input
                  type="range"
                  value={c.roi[i]}
                  onChange={(e) => {
                    const r = c.roi.slice();
                    r[i] = +e.target.value;
                    if (r[0] + 3 <= r[2] && r[1] + 3 <= r[3]) patch({ roi: r });
                  }}
                />
                {c.roi[i]}%
              </label>
            ))}
            <button className="minor" onClick={() => swap("matte")}>
              Dùng video mask
            </button>
          </>
        )}
        {id === "clip" && (
          <>
            {numeric("start (s)", "start", 0, 600)}
            <label className="widget">
              frames
              <select
                value={c.frames}
                onChange={(e) => patch({ frames: +e.target.value })}
              >
                {[9, 17, 49].map((f) => (
                  <option key={f}>{f}</option>
                ))}
              </select>
            </label>
            <div className="sub">{(c.frames / 16).toFixed(2)} s · 16 fps</div>
          </>
        )}
        {id === "text" && (
          <textarea
            aria-label="Prompt"
            rows={5}
            maxLength={1500}
            value={c.prompt}
            onChange={(e) => patch({ prompt: e.target.value })}
          />
        )}
        {id === "tryon" && (
          <>
            <label className="widget">
              model
              <select
                aria-label="Model"
                value={c.model}
                onChange={(e) => patch({ model: e.target.value })}
              >
                <option value="1.3B">Wan 2.1 VACE 1.3B</option>
                <option value="14B">Wan 2.1 VACE 14B</option>
              </select>
            </label>
            <label className="widget">
              max size
              <select
                aria-label="Khung xử lý"
                value={c.size}
                onChange={(e) => patch({ size: e.target.value })}
              >
                <option value="compact">288 × 512</option>
                <option value="standard">480 × 720</option>
              </select>
            </label>
            {numeric("seed", "seed", 0, 2147483647)}
            {numeric("steps", "steps", 4, 50)}
            <div className="widget">
              cfg<span>5.0</span>
            </div>
            <div className="widget">
              sampler<span>uni_pc</span>
            </div>
            <div className="widget">
              scheduler<span>simple</span>
            </div>
            <div className="sub">
              <Cpu size={14} />
              {c.model === "1.3B" ? "1.3B · Thử nghiệm" : "14B · Cần GPU lớn"}
            </div>
          </>
        )}
        {id === "export" && (
          <>
            <div className="widget">
              format<span>MP4 / H.264</span>
            </div>
            <div className="widget">
              fps<span>16</span>
            </div>
            <div className="media">
              {result ? (
                <video controls playsInline src={result} />
              ) : (
                <div className="placeholder">
                  <Clapperboard size={30} />
                  {status || "Chưa có kết quả"}
                  <small>
                    {standalone
                      ? "Bản mẫu ngoại tuyến"
                      : "MP4 · Không âm thanh"}
                  </small>
                </div>
              )}
            </div>
            {result && (
              <a className="minor" href={result} download="fashion.mp4">
                {status} ↓
              </a>
            )}
          </>
        )}
      </div>
    </div>
  );
}
const nodeTypes = { block: Block };
function useURL(f?: File) {
  const [url, set] = useState("");
  useEffect(() => {
    const u = f ? URL.createObjectURL(f) : "";
    set(u);
    return () => {
      if (u) URL.revokeObjectURL(u);
    };
  }, [f]);
  return url;
}
function download(obj: unknown, name: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([JSON.stringify(obj, null, 2)], { type: "application/json" }),
  );
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
const states: Record<string, string> = {
  sending: "Đang tải tệp",
  queued: "Đang đợi",
  preparing: "Kiểm tra khung hình",
  validated: "Đã kiểm tra",
  submitting: "Gửi tới ComfyUI",
  rendering: "Đang chạy ComfyUI",
  failed: "Tác vụ lỗi",
  done: "Đã xong",
};
export default function Studio() {
  const [nodes, setNodes, onNodesChange] = useNodesState(initial.nodes),
    [edges, setEdges, onEdgesChange] = useEdgesState(initial.edges);
  const [cfg, setCfg] = useState<Conf>(initial.settings),
    [tab, setTab] = useState("video"),
    [epoch, reset] = useState(0);
  const [info, setInfo] = useState<{ engine: string; ffmpeg: boolean }>(),
    [msg, message] = useState(""),
    [files, setFiles] = useState<Partial<Record<Asset, File>>>({});
  const [job, setJob] = useState<{
    id: string;
    status: string;
    ai?: boolean;
    error?: string;
    seconds?: number;
  } | null>(() => {
    const id = storage.get("fashion.job");
    return id ? { id, status: "queued" } : null;
  });
  const [bank, setBank] = useState<File[]>([]);
  const [sample, setSample] =
    useState<Awaited<ReturnType<typeof sampleFromSheet>>>();
  const [sampleOn, setSampleOn] = useState(false);
  const [removed, setRemoved] = useState<Partial<Record<Asset, boolean>>>(() =>
    storage.get("fashion.edited")
      ? { video: true, product: true, matte: true }
      : {},
  );
  const [historyPrompts, setHistoryPrompts] = useState<string[]>([]);

  useEffect(() => {
    if (!demo.sheet) return;
    const fresh = !storage.get("fashion.coat.v3");
    let alive = true;
    sampleFromSheet(demo.sheet)
      .then((s) => {
        if (!alive) return;
        setSample(s);
        if (fresh && !hadGraph && !storage.get("fashion.edited")) {
          showExample(s);
          storage.set("fashion.coat.v3", "yes");
        } else if (
          storage.get("fashion.coat.v3") === "yes" &&
          !storage.get("fashion.edited")
        ) {
          setFiles({ video: s.person, product: s.coat });
          setBank([s.coat]);
          setSampleOn(true);
        }
      })
      .catch(() => message("Không thể mở bộ ảnh mẫu."));
    return () => {
      alive = false;
    };
  }, []);
  function showExample(s: Awaited<ReturnType<typeof sampleFromSheet>>) {
    setRemoved({});
    setFiles({ video: s.person, product: s.coat });
    setBank([s.coat]);
    setSampleOn(true);
    storage.set("fashion.coat.v3", "yes");
    storage.del("fashion.edited");
    const base = preset("zone");
    base.settings = { ...init, prompt: "", roi: [14, 13, 86, 66] };
    apply(base);
  }
  function showT4() {
    const dress = demo.product
      ? new File(
          [
            Uint8Array.from(atob(demo.product.split(",")[1]), (q) =>
              q.charCodeAt(0),
            ),
          ],
          "vay-hong.png",
          { type: "image/png" },
        )
      : undefined;
    setRemoved({});
    setFiles({ product: dress });
    setBank(dress ? [dress] : []);
    setSampleOn(false);
    storage.set("fashion.coat.v3", "no");
    storage.del("fashion.edited");
    apply(preset("matte"));
  }
  function choose(k: Asset, f?: File) {
    setSampleOn(false);
    storage.set("fashion.edited", "yes");
    if (!busy && job) {
      setJob(null);
      storage.del("fashion.job");
    }
    setFiles((old) => ({ ...old, [k]: f }));
    setRemoved((old) => ({ ...old, [k]: !f }));
    if (k === "video" && f) {
      if (
        has("matte") &&
        (f.type.startsWith("image/") || (!files.matte && standalone))
      )
        mask("zone");
      patch({ start: 0 });
    }
    message("");
  }
  const ids = nodes.map((n) => n.id),
    has = (s: string) => ids.includes(s),
    isAI = info?.engine === "comfy" && has("tryon");
  const busy = !!job && !["done", "failed"].includes(job.status);
  const video =
      useURL(files.video) || (!removed.video ? demo.video : undefined),
    product =
      useURL(files.product) || (!removed.product ? demo.product : undefined),
    matte = useURL(files.matte) || (!removed.matte ? demo.matte : undefined),
    background = useURL(files.background);
  const graph = {
    version: 1,
    nodes: ids,
    edges: edges.map((e) => [e.source, e.target, e.targetHandle]),
    settings: {
      ...cfg,
      prompt:
        cfg.prompt.trim() ||
        "The person wears the exact reference garment. Preserve face, hair, hands, pose, framing and background.",
    },
  };
  const doc = {
    ...graph,
    settings: cfg,
    layout: Object.fromEntries(nodes.map((n) => [n.id, n.position])),
  };
  const patch = (s: Partial<Conf>) => setCfg((c) => ({ ...c, ...s }));
  useEffect(() => {
    message("");
  }, [edges, cfg, files]);
  useEffect(() => {
    storage.set("fashion.v1", JSON.stringify(doc));
  }, [nodes, edges, cfg]);
  useEffect(() => {
    if (standalone) return;
    fetch("/api/info")
      .then((r) => r.json())
      .then((i) => {
        setInfo(i);
        // The A100 machine only runs the look → video flow.
        if (i.engine === "fashion") setTab("look");
      })
      .catch(() => message("Mất kết nối với Studio API."));
  }, []);
  useEffect(() => {
    if (!job?.id || !busy) return;
    let ended = false,
      t: number;
    async function poll() {
      try {
        const r = await fetch("/api/jobs/" + job!.id);
        if (ended) return;
        if (r.status === 404) {
          storage.del("fashion.job");
          setJob(null);
          return;
        }
        if (!r.ok) throw Error();
        const j = await r.json();
        if (!ended) {
          setJob(j);
          message("");
          if (["done", "failed"].includes(j.status)) return;
        }
      } catch {
        if (!ended) message("Đang thử kết nối lại. Không gửi lại tác vụ.");
      }
      if (!ended) t = window.setTimeout(poll, 1800);
    }
    poll();
    return () => {
      ended = true;
      clearTimeout(t);
    };
  }, [job?.id, busy]);
  function apply(p: typeof initial) {
    setNodes(p.nodes);
    setEdges(p.edges);
    setCfg(p.settings);
    reset((x) => x + 1);
    message("");
  }
  function mask(kind: "matte" | "zone") {
    remember();
    const prev = kind === "matte" ? "zone" : "matte";
    if (has(prev)) {
      setNodes(
        nodes.map((n) =>
          n.id === prev ? node(kind, n.position.x, n.position.y) : n,
        ),
      );
      setEdges(
        edges.map((e) =>
          e.source === prev ? edge(kind, e.target, "mask") : e,
        ),
      );
    }
  }
  async function run() {
    message("");
    for (const id of assets)
      if (has(id) && !files[id]) {
        message("Hãy chọn " + title[id].toLowerCase() + ".");
        return;
      }
    if (
      isAI &&
      !window.confirm(
        "Chạy 1 lượt trên GPU thuê với cấu hình hiện tại? Máy thuê có thể tính phí cho tới khi bạn dừng máy.",
      )
    )
      return;
    const body = new FormData();
    body.set("graph", JSON.stringify(graph));
    for (const [k, v] of Object.entries(files)) if (has(k) && v) body.set(k, v);
    setJob({ id: "", status: "sending" });
    // One id per click: a resend after a lost response gets the same job back.
    const headers = { "X-Studio": "1", "X-Request-Id": crypto.randomUUID() };
    const send = async (tries: number): Promise<Response> => {
      try {
        return await fetch("/api/jobs", { method: "POST", headers, body });
      } catch (e) {
        if (tries <= 1) throw e;
        await new Promise((ok) => setTimeout(ok, 1500));
        return send(tries - 1);
      }
    };
    try {
      const res = await send(3),
        j = await res.json();
      if (!res.ok)
        throw Error(
          typeof j.detail === "string"
            ? j.detail
            : "Kiểm tra workflow và tệp đầu vào.",
        );
      storage.set("fashion.job", j.id);
      setJob({ id: j.id, status: "queued" });
    } catch (e) {
      message(String(e));
      setJob(null);
    }
  }
  const result = job?.status === "done" && job.id;
  const [panel, setPanel] = useState(""),
    [query, setQuery] = useState("");
  const [flow, setFlow] = useState<ReactFlowInstance<Node, Edge>>();
  const [map, showMap] = useState(true);
  const [zoom, setZoom] = useState(1);
  const [hist, setHist] = useState<string[]>([]);
  const [future, setFuture] = useState<string[]>([]);
  function remember() {
    setHist((h) => [...h.slice(-29), JSON.stringify(doc)]);
    setFuture([]);
  }
  function undo(redo = false) {
    const stack = redo ? future : hist;
    if (!stack.length) return;
    (redo ? setHist : setFuture)((a) => [...a, JSON.stringify(doc)]);
    (redo ? setFuture : setHist)(stack.slice(0, -1));
    apply(unpack(stack.at(-1)!));
  }
  const drop = (id: Kind) => {
    remember();
    setNodes((ns) => ns.filter((n) => n.id !== id));
    setEdges((es) => es.filter((e) => e.target !== id && e.source !== id));
  };
  const open = (id: string) => {
    setQuery("");
    setPanel((p) => (p === id ? "" : id));
  };
  const insert = (id: Kind) => {
    if (has(id)) {
      flow?.fitView({ nodes: [{ id }], maxZoom: 1.25, duration: 250 });
    } else {
      if ((id === "zone" && has("matte")) || (id === "matte" && has("zone")))
        mask(id as "zone" | "matte");
      else {
        remember();
        setNodes((ns) => [...ns, node(id)]);
      }
      reset((x) => x + 1);
    }
    setPanel("");
  };
  const change = (p: typeof initial) => {
    remember();
    apply(p);
    setPanel("");
  };
  const check = () => {
    if (!has("video") || !has("export")) return "Cần Load Video và Save Video.";
    const seen = new Set<string>();
    function visit(id: string): string {
      if (seen.has(id)) return "";
      seen.add(id);
      for (const port of Object.keys(sockets[id] || {})) {
        const links = edges.filter(
          (e) => e.target === id && e.targetHandle === port,
        );
        // Prompt and background are optional ports.
        if ((port === "prompt" || port === "background") && !links.length)
          continue;
        if (links.length !== 1)
          return titles[id as Kind] + " cần một dây ở cổng " + port + ".";
        const err = visit(links[0].source);
        if (err) return err;
      }
      return "";
    }
    const err = visit("export");
    if (err) return err;
    if (seen.size !== nodes.length)
      return "Có node rời. Nối hoặc xóa trước khi chạy.";
    if (
      !Number.isInteger(cfg.steps) ||
      cfg.steps < 4 ||
      cfg.steps > 50 ||
      cfg.start < 0 ||
      cfg.start > 600 ||
      !Number.isInteger(cfg.seed) ||
      cfg.seed < 0 ||
      cfg.seed > 2147483647
    )
      return "Kiểm tra lại steps (4–50), seed hoặc thời gian bắt đầu.";
    if (has("text") && cfg.prompt.length > 1500)
      return "Mô tả tối đa 1500 ký tự.";
    const [l, t, r, b] = cfg.roi;
    if (
      has("zone") &&
      (!(
        0 <= l &&
        l + 3 <= r &&
        r <= 100 &&
        0 <= t &&
        t + 3 <= b &&
        b <= 100
      ) ||
        (r - l) * (b - t) >= 9000)
    )
      return "Kiểm tra giới hạn vùng sửa.";
    return "";
  };
  async function submitFlow() {
    const error = check();
    if (error) {
      message(error);
      return;
    }
    if (!standalone) {
      setPanel("");
      await run();
      return;
    }
    for (const k of assets)
      if (has(k) && !urls[k]) {
        message("Thiếu " + title[k]);
        return;
      }
    if (
      (!files.video || (has("matte") && !files.matte)) &&
      ((has("clip") && cfg.start > 0) || cfg.frames > 17)
    ) {
      message("Clip mẫu chỉ có 17 khung. Chọn 9 hoặc 17 khung, bắt đầu từ 0.");
      return;
    }
    message(
      "Đồ thị hợp lệ. Bản HTML chỉ kiểm tra kết nối và tham số. Dùng notebook T4 hoặc Studio có GPU để render.",
    );
  }
  const urls = {
    video,
    matte,
    product,
    background,
  };
  const names = Object.fromEntries(
    assets.map((k) => [
      k,
      files[k]?.name ||
        (demo[k] && !removed[k]
          ? "Mẫu · " +
            {
              video: "video.mp4",
              matte: "mask.mp4",
              product: "vay-hong.png",
              background: "nen.png",
            }[k]
          : ""),
    ]),
  );
  const tools: Tools = {
    cfg,
    patch,
    pick: (id, f) => {
      choose(id, f);
      if (id === "product") setBank([f]);
      message("");
    },
    urls,
    names,
    drop,
    swap: mask,
    result: result ? "/api/jobs/" + result + "/video" : "",
    status: result
      ? job?.ai
        ? "Tải MP4 AI"
        : "Tải clip kiểm tra · chưa thay đồ"
      : job
        ? states[job.status]
        : "",
  };
  const runLabel = busy ? states[job!.status] : isAI ? "Chạy GPU" : "Kiểm tra";
  const fit = () =>
    flow?.fitView({ padding: 0.1, maxZoom: 1.3, duration: 250 });
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (tab !== "flow") return;
      if (e.key === "Escape") {
        setPanel("");
        message("");
        return;
      }
      if ((e.target as HTMLElement)?.closest("input,textarea,select,button"))
        return;
      if (e.ctrlKey || e.metaKey) {
        if (e.key === "Enter") {
          e.preventDefault();
          if (!busy && (standalone || info?.ffmpeg)) submitFlow();
        }
        if (e.key.toLowerCase() === "z") {
          e.preventDefault();
          undo(e.shiftKey);
        }
        if (e.key.toLowerCase() === "s") {
          e.preventDefault();
          download(doc, "workflow.studio.json");
        }
      } else if (e.key === "Tab") {
        if (e.target === document.body) {
          e.preventDefault();
          open("nodes");
        }
      } else if (e.key.toLowerCase() === "f") fit();
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  });
  const io = (
    <>
      <label className="button tool" title="Nhập JSON Studio v1">
        <Upload size={16} />
        <span>Nhập</span>
        <input
          type="file"
          hidden
          accept=".json"
          onChange={async (e) => {
            const f = e.target.files?.[0];
            e.target.value = "";
            if (f)
              try {
                if (f.size > 500000) throw Error();
                change(unpack(await f.text()));
              } catch {
                message("Cần tệp JSON Studio v1 hợp lệ.");
              }
          }}
        />
      </label>
      <button
        className="tool"
        title="Lưu JSON Studio v1"
        onClick={() => download(doc, "workflow.studio.json")}
      >
        <Download size={16} />
        <span>Lưu JSON</span>
      </button>
    </>
  );
  return (
    <div className={"shell " + tab}>
      <header className="appbar">
        <div className="brand">
          <div className="mark">
            <Workflow size={21} />
          </div>
          <strong>
            Fashion Video <em>AI</em>
          </strong>
        </div>
        <nav>
          {(
            [
              ["flow", "Workflow", Workflow],
              ["video", "Thay đồ", Shirt],
              ["look", "Ảnh → Video", Clapperboard],
              ["plan", "Kế hoạch", BookOpen],
            ] as const
          ).map(([id, label, I]) => (
            <button
              key={id}
              className={tab === id ? "active" : ""}
              onClick={() => {
                setTab(id);
                setPanel("");
                message("");
              }}
            >
              <I size={16} />
              {label}
            </button>
          ))}
        </nav>
        <div className="right">
          <span className="badge">
            <i />
            {standalone
              ? "Ngoại tuyến"
              : info?.engine === "comfy"
                ? "ComfyUI · GPU"
                : info?.engine === "fashion"
                  ? "Qwen → Wan · GPU"
                  : info
                    ? "CPU · Kiểm tra"
                    : "API chưa kết nối"}
          </span>
          {tab === "flow" && (
            <button
              className="run"
              disabled={busy || (!standalone && !info?.ffmpeg)}
              onClick={submitFlow}
              title="Ctrl / Cmd + Enter"
            >
              <Play fill="currentColor" size={15} />
              {runLabel}
            </button>
          )}
        </div>
      </header>
      {tab === "plan" ? (
        <iframe title="Kế hoạch dự án" className="planFrame" src="/plan.html" />
      ) : tab === "look" ? (
        <LookVideo engine={info?.engine} />
      ) : tab === "flow" ? (
        <div className="editor">
          <div className="rail">
            {(
              [
                ["nodes", "Node", Boxes],
                ["presets", "Mẫu", LayoutTemplate],
                ["jobs", "Tác vụ", History],
                ["help", "Trợ giúp", CircleHelp],
              ] as const
            ).map(([id, label, I]) => (
              <button
                key={id}
                title={label}
                className={panel === id ? "sel" : ""}
                onClick={() => open(id)}
              >
                <I size={21} />
                {label}
              </button>
            ))}
          </div>
          <div className="studio">
            <div className="strip">
              <span className="crumb">
                <Workflow size={16} />{" "}
                {has("tryon") ? "Video Try-On" : "Video Clip"}{" "}
                <small>
                  {" "}
                  / {has("tryon") ? "VACE " + cfg.model : "FFmpeg"}
                </small>
              </span>
              <div className="row">
                <button
                  title="Hoàn tác thao tác với node"
                  disabled={!hist.length}
                  onClick={() => undo()}
                >
                  <Undo2 size={16} />
                </button>
                <button
                  title="Làm lại"
                  disabled={!future.length}
                  onClick={() => undo(true)}
                >
                  <Redo2 size={16} />
                </button>
                <i />
                {io}
                <button className="add tool" onClick={() => open("nodes")}>
                  <Plus size={16} />
                  Node
                </button>
              </div>
            </div>
            <div
              className="canvas"
              onDoubleClick={(e) => {
                if (
                  (e.target as HTMLElement).classList.contains(
                    "react-flow__pane",
                  )
                )
                  open("nodes");
              }}
            >
              <ReactFlow
                key={epoch}
                nodes={nodes.map((n) => ({
                  ...n,
                  data: {
                    t: tools,
                    still: files.video?.type.startsWith("image/"),
                  },
                }))}
                edges={edges}
                nodeTypes={nodeTypes}
                edgeTypes={edgeTypes}
                onInit={setFlow}
                onNodeClick={(_, n) => {
                  if (zoom < 0.59)
                    flow?.fitView({
                      nodes: [n],
                      maxZoom: 1.15,
                      padding: 0.13,
                      duration: 260,
                    });
                }}
                onMove={(_, v) => setZoom(v.zoom)}
                onPaneClick={() => {
                  setPanel("");
                  message("");
                }}
                onNodeDragStart={remember}
                onBeforeDelete={async () => {
                  remember();
                  return true;
                }}
                onNodesChange={onNodesChange}
                onEdgesChange={onEdgesChange}
                minZoom={0.15}
                maxZoom={2}
                fitView
                fitViewOptions={{
                  padding: 0.1,
                  maxZoom: 1.25,
                  ...(window.innerWidth < 700 && has("video")
                    ? {
                        nodes: [
                          { id: "video" },
                          { id: has("matte") ? "matte" : "zone" },
                        ],
                      }
                    : {}),
                }}
                deleteKeyCode={["Delete", "Backspace"]}
                colorMode="dark"
                isValidConnection={(c) =>
                  !!c.targetHandle &&
                  !!sockets[c.target]?.[c.targetHandle]?.includes(
                    c.source as Kind,
                  )
                }
                onConnect={(c) => {
                  remember();
                  setEdges((es) =>
                    addEdge(
                      edge(c.source, c.target, c.targetHandle!),
                      es.filter(
                        (e) =>
                          e.target !== c.target ||
                          e.targetHandle !== c.targetHandle,
                      ),
                    ),
                  );
                  message("");
                }}
              >
                <Background
                  variant={BackgroundVariant.Lines}
                  gap={24}
                  lineWidth={0.8}
                  color="#27282c"
                />
                {map && (
                  <MiniMap
                    pannable
                    zoomable
                    nodeColor={(n) => colorOf(n.id as Kind)}
                    maskColor="#101216a8"
                    bgColor="#26282e"
                    style={{ width: 146, height: 88, borderRadius: 8 }}
                  />
                )}
              </ReactFlow>
              <div className="zoombar">
                <button title="Thu nhỏ" onClick={() => flow?.zoomOut()}>
                  <Minus size={16} />
                </button>
                <button onClick={() => flow?.zoomTo(1)}>
                  {Math.round(zoom * 100)}%
                </button>
                <button title="Phóng to" onClick={() => flow?.zoomIn()}>
                  <Plus size={16} />
                </button>
                <button title="Vừa màn hình (F)" onClick={fit}>
                  <Maximize size={16} />
                </button>
                <button title="Bản đồ" onClick={() => showMap(!map)}>
                  <MapIcon size={16} />
                </button>
                <button
                  title="Sắp xếp node"
                  onClick={() =>
                    change({
                      ...initial,
                      nodes: nodes.map((n) => node(n.id as Kind)),
                      edges,
                      settings: cfg,
                    })
                  }
                >
                  <LayoutGrid size={16} />
                </button>
              </div>
              {panel && (
                <div className="drawer">
                  <h3>
                    {
                      (
                        {
                          nodes: "Thư viện node",
                          presets: "Workflow mẫu",
                          jobs: "Tác vụ gần nhất",
                          help: "Thao tác nhanh",
                        } as Record<string, string>
                      )[panel]
                    }
                    <button onClick={() => setPanel("")}>
                      <X size={16} />
                    </button>
                  </h3>
                  {panel === "nodes" && (
                    <>
                      <input
                        autoFocus
                        placeholder="Tìm node…"
                        value={query}
                        onChange={(e) => setQuery(e.target.value)}
                      />
                      {kinds
                        .filter((k) =>
                          (title[k] + " " + titles[k])
                            .toLowerCase()
                            .includes(query.toLowerCase()),
                        )
                        .map((k) => {
                          const I = icons[k];
                          return (
                            <button key={k} onClick={() => insert(k)}>
                              <I color={colorOf(k)} size={17} />
                              {titles[k]}
                              {has(k) ? (
                                <Focus size={15} />
                              ) : (
                                <Plus size={15} />
                              )}
                            </button>
                          );
                        })}
                      <p>
                        Mỗi loại dùng một lần. Chọn node có sẵn để phóng tới vị
                        trí của nó. Hai loại mask thay thế nhau.
                      </p>
                    </>
                  )}
                  {panel === "presets" && (
                    <>
                      {standalone && demo.pack && (
                        <a
                          className="minor"
                          href={demo.pack}
                          download="inputs-t4.zip"
                        >
                          Tải 3 tệp đầu vào mẫu ↓
                        </a>
                      )}

                      <button onClick={() => change(preset("matte"))}>
                        T4 · Video mask
                      </button>
                      <button onClick={() => change(preset("zone"))}>
                        Vùng cố định
                      </button>
                      <button
                        onClick={() =>
                          change({
                            nodes: [
                              node("video"),
                              node("clip"),
                              node("export", 630, 0),
                            ],
                            edges: [
                              edge("video", "clip", "video"),
                              edge("clip", "export", "video"),
                            ],
                            settings: { ...init },
                          })
                        }
                      >
                        Cắt thử · CPU
                      </button>
                      <button
                        onClick={() =>
                          change({
                            nodes: [],
                            edges: [],
                            settings: { ...init },
                          })
                        }
                      >
                        Workflow trống
                      </button>
                      <p>Thay bố cục và thông số. Có thể hoàn tác.</p>
                    </>
                  )}
                  {panel === "jobs" && (
                    <>
                      {job ? (
                        <div className="receipt">
                          <b>
                            {states[job.status]} · {job.id.slice(0, 8)}
                          </b>
                          <p>
                            {job.error ||
                              (result
                                ? job.ai
                                  ? "Đã thay đồ bằng AI"
                                  : "Clip kiểm tra, chưa thay đồ"
                                : "Theo dõi tiến trình máy chủ.")}
                          </p>
                          <button onClick={() => download(job, "job.json")}>
                            Nhật ký JSON
                          </button>
                        </div>
                      ) : (
                        <p>
                          {standalone
                            ? "HTML chỉ thử giao diện. Chạy notebook T4 riêng để tạo MP4."
                            : "Chưa có tác vụ trong phiên này."}
                        </p>
                      )}
                    </>
                  )}
                  {panel === "help" && (
                    <>
                      <p>
                        Kéo thanh tiêu đề để di chuyển node. Kéo chấm bên phải
                        tới cổng bên trái cùng màu. Chọn dây hoặc node, nhấn
                        Delete để xóa.
                      </p>
                      <p>
                        Nhấp đúp nền để mở thư viện. Cuộn để zoom, kéo nền để di
                        chuyển. Nhấn F để vừa màn hình.
                      </p>
                      <p>
                        Ctrl / ⌘ + Z hoàn tác bố cục và kết nối. Ctrl / ⌘ + S
                        lưu JSON Studio v1. Tệp media được chọn lại khi mở phiên
                        mới.
                      </p>
                      <button onClick={() => setTab("plan")}>
                        Xem kế hoạch T4
                      </button>
                    </>
                  )}
                </div>
              )}
              {msg && (
                <button
                  role="status"
                  className="toast"
                  onClick={() => message("")}
                >
                  {msg}
                  <X size={15} />
                </button>
              )}
            </div>
            <div className="foot">
              <span>
                {nodes.length} nodes　{edges.length} links
              </span>
              <span>
                {standalone
                  ? "Mô phỏng UI · Chưa kết nối GPU"
                  : job
                    ? states[job.status]
                    : "Sẵn sàng"}
              </span>
              <span>16 fps　{cfg.frames} frames</span>
            </div>
          </div>
        </div>
      ) : (
        <TryOn
          cfg={cfg}
          patch={patch}
          standalone={standalone}
          has={has}
          files={files}
          urls={urls}
          names={names}
          onFile={choose}
          bank={bank}
          setBank={setBank}
          sample={sample}
          sampleOn={sampleOn}
          onExample={() => sample && showExample(sample)}
          onT4={showT4}
          promptHistory={historyPrompts}
          rememberPrompts={setHistoryPrompts}
          submit={submitFlow}
          disabled={busy || (!standalone && !info?.ffmpeg)}
          busy={busy}
          msg={msg}
          message={message}
          switchMask={mask}
          ai={isAI}
          result={tools.result}
          job={job}
          stateText={job ? states[job.status] : ""}
          config={doc}
          applyJSON={(raw) => change(unpack(raw))}
          download={download}
          reset={() => {
            const base = preset("zone");
            base.settings.prompt = "";
            change(base);
            setSampleOn(false);
          }}
          workflow={() => {
            setTab("flow");
            message("");
          }}
        />
      )}
    </div>
  );
}
