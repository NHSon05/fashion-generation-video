"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  ReactFlow,
  MiniMap,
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
  ArrowUp,
  Settings2,
  ImagePlus,
} from "lucide-react";
import { TryOn, sampleFromSheet } from "./TryOn";
import { SwapVideo } from "./SwapVideo";
import { LookVideo, Progress, ended, post, usePoll, words, type Job } from "./LookVideo";

const kinds = [
  "video",
  "product",
  "background",
  "ref1",
  "ref2",
  "ref3",
  "zone",
  "matte",
  "text",
  "clip",
  "tryon",
  "export",
] as const;
type Kind = (typeof kinds)[number];
const refs = ["ref1", "ref2", "ref3"] as const;
type Asset = "video" | "matte" | "product" | "background" | (typeof refs)[number];
const assets: Asset[] = ["video", "product", "background", ...refs, "matte"];
// Reading order of the cards on the canvas; empty ones are numbered this way.
const photos = ["video", "product", "ref1", "background", "ref2", "ref3"] as const;
const isRef = (id: string) => (refs as readonly string[]).includes(id);
const title: Record<Kind, string> = {
  video: "Video gốc",
  product: "Ảnh sản phẩm",
  background: "Ảnh nền",
  ref1: "Ảnh thêm 1",
  ref2: "Ảnh thêm 2",
  ref3: "Ảnh thêm 3",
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
  ref1: ImagePlus,
  ref2: ImagePlus,
  ref3: ImagePlus,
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
    refs: [...refs],
  },
  export: { video: ["video", "clip", "tryon"] },
};
const pos: Record<Kind, number[]> = {
  video: [0, 0],
  matte: [0, 430],
  zone: [0, 430],
  product: [330, 0],
  background: [330, 430],
  ref1: [0, 430],
  ref2: [0, 860],
  ref3: [330, 860],
  clip: [330, 0],
  text: [0, 0],
  tryon: [700, 0],
  export: [700, 0],
};
const colors: Record<string, string> = {
  video: "#6cb7ff",
  product: "#f7adbc",
  mask: "#edbe76",
  prompt: "#bcb1ff",
  background: "#7fd6e8",
  refs: "#c9a7ff",
  tryon: "#b6ed88",
  export: "#9ce8c5",
};
const outputs: Record<string, string> = {
  product: "product",
  background: "background",
  ref1: "refs",
  ref2: "refs",
  ref3: "refs",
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
// Output settings of the photos → video flow (Qwen then Wan 2.2).
const outInit = {
  pipe: "wan" as "wan" | "vace",
  motion: "",
  profile: "test",
  seconds: 3,
  fps: 16,
};
type Out = typeof outInit;
const profiles: Record<string, string> = {
  test: "Nháp · 320p",
  "3s": "Chuẩn · 320p",
  "3s_HQ": "Nét · 480p",
};
const node = (id: Kind, x = pos[id][0], y = pos[id][1]): Node => ({
  id,
  type: "block",
  position: { x, y },
  data: {},
});
const edge = (source: string, target: string, targetHandle: string): Edge => ({
  id: source + "-" + target + "-" + targetHandle,
  source,
  target,
  targetHandle,
  style: { stroke: portColor(source), strokeWidth: 2 },
});
// The Try-On card shows these itself; they stay in the graph the API receives.
const inCard: string[] = ["clip", "text", "export"];
function absorb(nodes: Node[], edges: Edge[]) {
  const has = (id: string) => nodes.some((n) => n.id === id);
  if (!has("tryon"))
    return {
      nodes: nodes.filter((n) => n.id !== "text"),
      edges: edges.filter((e) => e.source !== "text"),
    };
  const linked = edges.some(
    (e) => e.source === "video" && ["clip", "tryon"].includes(e.target),
  );
  return {
    nodes: [
      ...nodes,
      ...inCard.filter((id) => !has(id)).map((id) => node(id as Kind)),
    ],
    edges: [
      ...edges.filter(
        (e) =>
          !inCard.includes(e.target) &&
          !(
            e.target === "tryon" &&
            ["video", "prompt"].includes(e.targetHandle!)
          ),
      ),
      ...(linked ? [edge("video", "clip", "video")] : []),
      edge("clip", "tryon", "video"),
      edge("text", "tryon", "prompt"),
      edge("tryon", "export", "video"),
    ],
  };
}
const preset = (
  mask: Kind = "zone",
): { nodes: Node[]; edges: Edge[]; settings: Conf; out?: Out } => ({
  nodes: (
    [
      "video",
      "clip",
      "product",
      "background",
      "ref1",
      mask,
      "text",
      "tryon",
      "export",
    ] as Kind[]
  ).map((id) => node(id)),
  edges: [
    edge("video", "clip", "video"),
    edge("clip", "tryon", "video"),
    edge("product", "tryon", "product"),
    edge("background", "tryon", "background"),
    edge("ref1", "tryon", "refs"),
    edge(mask, "tryon", "mask"),
    edge("text", "tryon", "prompt"),
    edge("tryon", "export", "video"),
  ],
  settings: { ...init },
});
const valid = (id: Kind) => kinds.includes(id);
// Files from before this flow have no "out" and stay VACE workflows.
function readOut(o: any): Out {
  if (!o) return { ...outInit, pipe: "vace" };
  return {
    pipe: o.pipe === "vace" ? "vace" : "wan",
    motion: typeof o.motion === "string" ? o.motion.slice(0, 1500) : "",
    profile: Object.hasOwn(profiles, o.profile) ? o.profile : outInit.profile,
    seconds: [1, 2, 3, 4, 5].includes(o.seconds) ? o.seconds : outInit.seconds,
    fps: [16, 24, 32].includes(o.fps) ? o.fps : outInit.fps,
  };
}
function unpack(raw: string): ReturnType<typeof preset> {
  const v = JSON.parse(raw);
  if (
    v.version !== 1 ||
    !Array.isArray(v.nodes) ||
    v.nodes.length > kinds.length ||
    !v.nodes.every(valid) ||
    new Set(v.nodes).size !== v.nodes.length ||
    !Array.isArray(v.edges) ||
    v.edges.length > 15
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
    const p = v.cards?.[id];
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
    ...absorb(nodes, edges),
    settings: {
      ...init,
      ...s,
      // Without a clip node the API always starts at 0.
      start: v.nodes.includes("clip") ? s.start : 0,
      size: s.size === "compact" ? "compact" : "standard",
    } as Conf,
    out: readOut(v.out),
  };
}
function start() {
  try {
    const raw = storage.get("fashion.v1") || "";
    const saved = unpack(raw);
    // Browsers with an older saved graph get the new cards once.
    if (!JSON.parse(raw).out && saved.nodes.some((n) => n.id === "tryon"))
      for (const [id, port] of [
        ["background", "background"],
        ["ref1", "refs"],
      ] as const)
        if (!saved.nodes.some((n) => n.id === id)) {
          saved.nodes.push(node(id));
          saved.edges.push(edge(id, "tryon", port));
        }
    if (!JSON.parse(raw).out) saved.out = { ...outInit };
    return saved;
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
// One picture of the photos → video flow and the video made from it.
type Version = {
  look: Job;
  shot: Job | null;
  prompt: string;
  seed: number;
  files: string;
  text: string; // the prompt and every correction so far
  note: string; // the correction that made it, empty for the first one
  want: string; // clip settings to run once the look is done; empty waits for approval
  req: string; // request id of that clip, kept so a reload cannot start it twice
};
// Versions, oldest first; the last one is on screen.
function savedRuns(): Version[] {
  try {
    // A look without an id was still uploading; its files are gone.
    return JSON.parse(storage.get("fashion.runs") || "[]").filter(
      (v: Version) => v.look.id,
    );
  } catch {
    return [];
  }
}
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
  has: (id: string) => boolean;
  focus: (id: Kind) => void;
  addRef?: () => void;
  sent: Asset[]; // images in the order the prompt counts them
  out: Out;
  setOut: (o: Partial<Out>) => void;
  engine?: string;
  version?: Version;
  versions: number;
  label: (k: Kind) => string;
  edit: (text: string) => void;
  back: () => void;
  approve: () => void;
  busy: boolean;
  run: () => void;
  runLabel: string;
  locked: boolean;
  step: Job | null; // the running picture or video job
};
const titles: Record<Kind, string> = {
  video: "Load Video",
  product: "Load Image",
  background: "Load Background",
  ref1: "Reference 1",
  ref2: "Reference 2",
  ref3: "Reference 3",
  matte: "Load Mask",
  zone: "Mask Region",
  clip: "Video Clip",
  text: "Positive Prompt",
  tryon: "Wan VACE • Try-On",
  export: "Save Video",
};
const colorOf = (k: Kind) =>
  k === "export" ? "#69d7ac" : k === "tryon" ? "#a599ff" : portColor(k);
const portNames: Record<string, string> = {
  video: "Người mẫu",
  product: "Trang phục",
  mask: "Vùng thay đồ",
  background: "Ảnh nền (tùy chọn)",
  refs: "Ảnh thêm: giày, túi, đạo cụ… (tùy chọn)",
};
const portIcons: Record<string, typeof Film> = {
  video: Film,
  product: Shirt,
  mask: Scan,
  background: Mountain,
  refs: ImagePlus,
};
function Composer({ t, still }: { t: Tools; still: boolean }) {
  const { cfg: c, patch, out, setOut } = t,
    wan = out.pipe === "wan";
  const shown = wan
    ? t.sent
    : assets.filter((k) => t.has(k) && t.urls[k]);
  const [more, setMore] = useState(false);
  const numeric = (
    label: string,
    key: "start" | "steps" | "seed",
    min: number,
    max: number,
  ) => (
    <Numeric label={label} min={min} max={max} value={c[key]}
      onChange={(v) => patch({ [key]: v })} />
  );
  return (
    <div className="composer nodrag nowheel nopan">
      <div className="refs">
        {wan && (
          <button
            title={t.addRef ? "Thêm ảnh" : "Tối đa 6 ảnh"}
            aria-label="Thêm ảnh"
            disabled={!t.addRef}
            onClick={t.addRef}
          >
            <Plus size={18} />
          </button>
        )}
        {shown.map((k, i) => (
            <button
              key={k}
              title={t.label(k)}
              aria-label={"Tới " + t.label(k)}
              onClick={() => t.focus(k)}
            >
              {k !== "matte" && (wan || k !== "video" || still) ? (
                <img src={t.urls[k]} alt="" />
              ) : (
                <video src={t.urls[k]} muted playsInline preload="metadata" />
              )}
              <small>{i + 1}</small>
            </button>
          ))}
      </div>
      <textarea
        aria-label="Prompt"
        placeholder={
          wan
            ? "Ví dụ: người ở ảnh 1 và người ở ảnh 2 mặc váy ảnh 3, đi dạo trên bãi biển ảnh 4"
            : "Mô tả trang phục và những gì cần giữ nguyên…"
        }
        rows={4}
        maxLength={1500}
        value={c.prompt}
        onChange={(e) => patch({ prompt: e.target.value })}
      />
      <span className="count">{c.prompt.length}/1500</span>
      {wan && (
        <textarea
          className="motion"
          aria-label="Chuyển động"
          placeholder="Chuyển động (tùy chọn): xoay vai, bước tới, máy quay cố định…"
          rows={2}
          maxLength={1500}
          value={out.motion}
          onChange={(e) => setOut({ motion: e.target.value })}
        />
      )}
      {wan && shown.length > 3 && (
        <small>
          Qwen cho kết quả tốt nhất với 1–3 ảnh. Nhiều ảnh hơn dễ lẫn khuôn mặt
          hoặc trang phục.
        </small>
      )}
      {more && (
        <div className="more">
          {numeric("seed", "seed", 0, 2147483647)}
          {!wan && numeric("steps", "steps", 4, 50)}
          {!wan && !still && numeric("start (s)", "start", 0, 600)}
          <small>
            {wan
              ? "Wan tạo 16 fps, mức cao hơn là nội suy"
              : "cfg 5.0 · uni_pc · simple · MP4 16 fps"}
          </small>
        </div>
      )}
      <div className="pills">
        <select
          aria-label="Model"
          value={wan ? "wan" : c.model}
          onChange={(e) => {
            const pick = e.target.value;
            setOut({ pipe: pick === "wan" ? "wan" : "vace" });
            if (pick !== "wan") patch({ model: pick });
          }}
        >
          <option value="wan" disabled={t.engine === "comfy"}>
            Qwen + Wan 2.2
          </option>
          {["1.3B", "14B"].map((m) => (
            <option key={m} value={m} disabled={t.engine === "fashion"}>
              VACE {m}
            </option>
          ))}
        </select>
        {wan ? (
          <>
            <select
              aria-label="Thời lượng"
              value={out.seconds}
              onChange={(e) => setOut({ seconds: +e.target.value })}
            >
              {[1, 2, 3, 4, 5].map((n) => (
                <option key={n} value={n}>
                  {n}s
                </option>
              ))}
            </select>
            <select
              aria-label="FPS"
              value={out.fps}
              onChange={(e) => setOut({ fps: +e.target.value })}
            >
              {[16, 24, 32].map((n) => (
                <option key={n} value={n}>
                  {n} fps
                </option>
              ))}
            </select>
            <select
              aria-label="Chất lượng"
              value={out.profile}
              onChange={(e) => setOut({ profile: e.target.value })}
            >
              {Object.entries(profiles).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </>
        ) : (
          <>
            <select
              aria-label="Số khung hình"
              value={c.frames}
              onChange={(e) => patch({ frames: +e.target.value })}
            >
              {[9, 17, 49].map((f) => (
                <option key={f} value={f}>
                  {(f / 16).toFixed(1)}s · {f} khung
                </option>
              ))}
            </select>
            <select
              aria-label="Khung xử lý"
              value={c.size}
              onChange={(e) => patch({ size: e.target.value })}
            >
              <option value="compact">288 × 512</option>
              <option value="standard">480 × 720</option>
            </select>
          </>
        )}
        <button
          title="Thông số"
          aria-label="Thông số"
          aria-expanded={more}
          onClick={() => setMore(!more)}
        >
          <Settings2 size={16} />
        </button>
        <button
          className="send"
          title={t.runLabel}
          aria-label={t.runLabel}
          disabled={t.locked}
          onClick={t.run}
        >
          <ArrowUp size={18} />
        </button>
      </div>
    </div>
  );
}
function Numeric(p: {
  label: string;
  min: number;
  max: number;
  value: number;
  onChange: (v: number) => void;
}) {
  return (
    <label className="widget">
      {p.label}
      <input
        aria-label={p.label}
        type="number"
        min={p.min}
        max={p.max}
        step={p.label.startsWith("start") ? 0.01 : 1}
        value={p.value}
        onChange={(e) => p.onChange(Number(e.target.value))}
      />
    </label>
  );
}
function Block({ id, data, selected }: NodeProps) {
  const kind = id as Kind,
    t = data.t as Tools,
    I = t.out.pipe === "wan" && photos.includes(id as any) ? ImagePlus : icons[kind],
    { cfg: c, patch, urls, names, result, status } = t,
    asset = kind as Asset,
    url = urls[asset];
  const [playing, play] = useState(false);
  const upload = (assets as string[]).includes(id),
    wan = t.out.pipe === "wan",
    photo = wan && t.version?.look.status === "done" ? t.version.look : null,
    image = wan || id === "product" || id === "background" || isRef(id),
    name = wan && upload ? t.label(kind) : title[kind],
    still = image || (id === "video" && Boolean(data.still)),
    sampled = !!names[asset]?.startsWith("Mẫu · "),
    shows = id === "tryon" || id === "export";
  const ports = Object.keys(sockets[id] || {}).filter(
    (p) => p !== "prompt" && p !== (wan ? "mask" : "refs"),
  );
  return (
    <div
      className={"block n-" + id + (selected ? " chosen" : "")}
      style={{ "--accent": colorOf(kind) } as React.CSSProperties}
    >
      <div className="nodeLabel">
        <I size={15} />
        {id === "tryon" && wan
          ? "Kết quả · Qwen + Wan 2.2"
          : wan && upload
            ? name
            : titles[kind]}
        <button
          className="nodrag"
          title={"Xóa " + name}
          onClick={() => t.drop(kind)}
        >
          <X size={14} />
        </button>
      </div>
      <div className="cardWrap">
        {!shows && (
          <Handle
            type="source"
            position={Position.Right}
            title={"Nối " + name}
            style={{ color: portColor(id) }}
          >
            <I size={14} />
          </Handle>
        )}
        {ports.map((p, i) => {
          const P = wan && id === "tryon" ? ImagePlus : portIcons[p];
          return (
            <Handle
              key={p}
              type="target"
              id={p}
              position={Position.Left}
              title={wan ? "Ảnh" : portNames[p]}
              style={{
                color: colors[p],
                top: id === "tryon" ? 330 + i * 52 : 28,
              }}
            >
              <P size={id === "tryon" ? 19 : 14} />
            </Handle>
          );
        })}
        {upload && (
          <div className="card">
            <input
              id={"file-" + id}
              type="file"
              hidden
              aria-label={name}
              accept={
                image
                  ? "image/jpeg,image/png,image/webp"
                  : id === "video"
                    ? "image/jpeg,image/png,image/webp,video/mp4"
                    : "video/mp4"
              }
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) t.pick(asset, f);
                e.target.value = "";
              }}
            />
            {!url ? (
              <label className="placeholder" htmlFor={"file-" + id}>
                <I size={30} />
                {wan
                  ? "Chọn ảnh bất kỳ"
                  : id === "product"
                    ? "Chọn ảnh trang phục"
                    : id === "background"
                      ? "Chọn ảnh nền"
                      : id === "video"
                        ? "Chọn ảnh hoặc video MP4"
                        : "Chọn video mask MP4"}
                {wan ? (
                  <small>Người, trang phục, nền, đạo cụ…</small>
                ) : (
                  id === "background" && <small>Tùy chọn</small>
                )}
              </label>
            ) : still ? (
              <img
                draggable={false}
                alt={!wan && id === "video" ? "Ảnh người mẫu" : name}
                src={url}
              />
            ) : standalone && sampled && !playing ? (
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
                className="nodrag"
                autoPlay={playing}
                key={url}
                src={url}
                poster={sampled ? demo[asset + "Poster"] : undefined}
                preload="metadata"
                muted
                loop
                playsInline
                controls
              />
            )}
          </div>
        )}
        {id === "zone" && (
          <div className="card fields nodrag nowheel nopan">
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
            <button className="minor" onClick={() => t.swap("matte")}>
              Dùng video mask
            </button>
          </div>
        )}
        {id === "clip" && (
          <div className="card fields nodrag nowheel nopan">
            <Numeric label="start (s)" min={0} max={600} value={c.start}
              onChange={(start) => patch({ start })} />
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
            <small>{(c.frames / 16).toFixed(2)} s · 16 fps</small>
          </div>
        )}
        {shows && (
          <div className="card output">
            {result ? (
              <video className="nodrag" controls playsInline src={result} />
            ) : photo ? (
              <>
                <img
                  draggable={false}
                  alt="Ảnh ghép"
                  src={`/api/jobs/${photo.id}/image`}
                />
                {status && (
                  <div className="over">
                    {status}
                    <Progress job={t.step} />
                  </div>
                )}
              </>
            ) : (
              <div className="placeholder">
                <Clapperboard size={40} />
                {status || "Chưa có kết quả"}
                <Progress job={t.step} />
                <small>
                  {standalone ? "Bản mẫu ngoại tuyến" : "MP4 · Không âm thanh"}
                </small>
              </div>
            )}
          </div>
        )}
      </div>
      {upload && url && (
        <label className="tag nodrag" htmlFor={"file-" + id} title="Đổi tệp">
          <Upload size={12} />
          <span>{names[asset]}</span>
        </label>
      )}
      {id === "matte" && (
        <button onClick={() => t.swap("zone")} className="minor nodrag">
          <Scan size={14} />
          Dùng vùng cố định
        </button>
      )}
      {shows && result && (
        <a className="minor nodrag" href={result} download="fashion.mp4">
          {status} ↓
        </a>
      )}
      {id === "tryon" && wan && <Review key={t.version?.look.id} t={t} />}
      {id === "tryon" && <Composer t={t} still={Boolean(data.still)} />}
    </div>
  );
}
// Below the result: correct the picture with a prompt, then approve it for the video.
function Review({ t }: { t: Tools }) {
  const [text, setText] = useState("");
  const v = t.version;
  if (!v || t.busy) return null;
  const ready = v.look.status === "done";
  const send = () => text.trim() && !t.locked && t.edit(text.trim());
  return (
    <div className="review nodrag nowheel nopan">
      {v.note && <small>Bản sửa: {v.note}</small>}
      {ready && (
        <div className="ask">
          <input
            aria-label="Muốn sửa gì?"
            placeholder="Chưa ưng? Nhập chỗ cần sửa, ví dụ: đổi nền sang buổi tối"
            maxLength={1500}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              // Enter also confirms a Vietnamese input-method composition.
              if (e.key === "Enter" && !e.nativeEvent.isComposing) send();
            }}
          />
          <button disabled={t.locked || !text.trim()} onClick={send}>
            Sửa ảnh
          </button>
        </div>
      )}
      <div className="ask">
        {t.versions > 1 && (
          <button disabled={t.locked} onClick={t.back}>
            Quay lại bản trước
          </button>
        )}
        {ready && v.shot?.status !== "done" && (
          <button className="primary" disabled={t.locked} onClick={t.approve}>
            Duyệt & tạo video
          </button>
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
    [tab, setTab] = useState(standalone ? "video" : "flow"),
    [epoch, reset] = useState(0);
  const [out, setOutState] = useState<Out>(initial.out || outInit);
  const setOut = (o: Partial<Out>) => setOutState((old) => ({ ...old, ...o }));
  const wan = out.pipe === "wan";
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
    if (isRef(k)) {
      setFiles((old) => ({ ...old, [k]: f }));
      message("");
      return;
    }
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
    background = useURL(files.background),
    ref1 = useURL(files.ref1),
    ref2 = useURL(files.ref2),
    ref3 = useURL(files.ref3);
  // VACE has no extra references, and its background card may stay empty.
  const skips = (id: string) =>
    isRef(id) || (id === "background" && !files.background);
  const vaceNodes = nodes.filter((n) => !skips(n.id)),
    vaceEdges = edges.filter((e) => !skips(e.source));
  const graph = {
    version: 1,
    nodes: vaceNodes.map((n) => n.id),
    edges: vaceEdges.map((e) => [e.source, e.target, e.targetHandle]),
    settings: {
      ...cfg,
      prompt:
        cfg.prompt.trim() ||
        "The person wears the exact reference garment. Preserve face, hair, hands, pose, framing and background.",
    },
  };
  const doc = {
    version: 1,
    nodes: ids,
    edges: edges.map((e) => [e.source, e.target, e.targetHandle]),
    settings: cfg,
    out,
    // "layout" held positions for the old, smaller nodes.
    cards: Object.fromEntries(nodes.map((n) => [n.id, n.position])),
  };
  const patch = (s: Partial<Conf>) => setCfg((c) => ({ ...c, ...s }));
  useEffect(() => {
    message("");
  }, [edges, cfg, out, files]);
  useEffect(() => {
    storage.set("fashion.v1", JSON.stringify(doc));
  }, [nodes, edges, cfg, out]);
  useEffect(() => {
    if (standalone) return;
    fetch("/api/info")
      .then((r) => r.json())
      .then((i) => {
        setInfo(i);
        if (i.engine === "fashion") setOut({ pipe: "wan" });
        if (i.engine === "comfy") setOut({ pipe: "vace" });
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
    // The engine on this machine decides the flow, whatever a file says.
    if (p.out)
      setOut(
        info?.engine === "comfy"
          ? { ...p.out, pipe: "vace" }
          : info?.engine === "fashion"
            ? { ...p.out, pipe: "wan" }
            : p.out,
      );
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
      if (has(id) && !skips(id) && !files[id]) {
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
    for (const [k, v] of Object.entries(files)) if (has(k) && !skips(k) && v) body.set(k, v);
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
    const gone = id === "tryon" ? [id, ...inCard] : [id];
    setNodes((ns) => ns.filter((n) => !gone.includes(n.id)));
    setEdges((es) =>
      es.filter((e) => !gone.includes(e.target) && !gone.includes(e.source)),
    );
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
        // A new input goes straight to its free port on the result card.
        const port = outputs[id] || (id === "video" ? "video" : "");
        const wire =
          has("tryon") &&
          port &&
          (port === "refs" ||
            !edges.some((e) => e.target === "tryon" && e.targetHandle === port))
            ? [edge(id, "tryon", port)]
            : [];
        const next = absorb([...nodes, node(id)], [...edges, ...wire]);
        setNodes(next.nodes);
        setEdges(next.edges);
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
        const links = vaceEdges.filter(
          (e) => e.target === id && e.targetHandle === port,
        );
        // Prompt and background are optional ports.
        if (["prompt", "background", "refs"].includes(port) && !links.length)
          continue;
        if (links.length !== 1)
          return titles[has("tryon") && id === "clip" ? "tryon" : (id as Kind)] + " cần một dây ở cổng " + port + ".";
        const err = visit(links[0].source);
        if (err) return err;
      }
      return "";
    }
    const err = visit("export");
    if (err) return err;
    if (seen.size !== vaceNodes.length)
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
      if (has(k) && !skips(k) && !urls[k]) {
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
  const [runs, setRuns] = useState(savedRuns);
  const version = runs.at(-1),
    look = version?.look || null,
    shot = version?.shot || null;
  useEffect(() => {
    if (!standalone) storage.set("fashion.runs", JSON.stringify(runs));
  }, [runs]);
  const setLast = (v: Partial<Version>) =>
    setRuns((r) => [...r.slice(0, -1), { ...r.at(-1)!, ...v }]);
  usePoll(look, (look) => setLast({ look }), message);
  usePoll(shot, (shot) => setLast({ shot }), message);
  const wanBusy = !ended(look) || !ended(shot);
  // Tabs with work in the background: "run" while it runs, "done" until the tab is opened.
  const [marks, setMarks] = useState<Record<string, "run" | "done" | "">>({});
  const tabNow = useRef(tab);
  tabNow.current = tab;
  const mark = (id: string, live: boolean) =>
    setMarks((m) =>
      live
        ? { ...m, [id]: "run" }
        : m[id] === "run"
          ? { ...m, [id]: tabNow.current === id ? "" : "done" }
          : m,
    );
  useEffect(() => mark("flow", wanBusy), [wanBusy]);
  const linked = (id: string) =>
    edges.some(
      (e) =>
        e.source === id &&
        (e.target === "tryon" || (id === "video" && e.target === "clip")),
    );
  // Images count in the order they were picked, so adding one never renumbers the others.
  const sent = (Object.keys(files) as Asset[]).filter(
    (k) => k !== "matte" && has(k) && linked(k) && files[k],
  );
  const label = (k: Kind) => {
    if (!wan || !(photos as readonly string[]).includes(k)) return title[k];
    const empty = photos.filter((p) => has(p) && !sent.includes(p));
    const at = [...sent, ...empty].indexOf(k as Asset);
    return at < 0 ? "Thêm ảnh" : "Ảnh " + (at + 1);
  };
  const picked = JSON.stringify(
    sent.map((k) => [files[k]!.name, files[k]!.size, files[k]!.lastModified]),
  );
  // After a reload the files are gone, which does not make the result stale.
  const fresh =
    !!version &&
    version.prompt === cfg.prompt.trim() &&
    version.seed === cfg.seed &&
    (!sent.length || version.files === picked);
  // Without its own motion text, Wan reads the prompt and every correction so far.
  const clipOf = (seed: number, text: string) => {
    const { pipe, motion, ...rest } = out;
    return JSON.stringify({ ...rest, seed, motion: (motion.trim() || text).slice(0, 1500) });
  };
  const want = version ? clipOf(version.seed, version.text) : "";
  const posting = useRef("");
  // Runs the wanted clip once its look is done, also after a reload.
  useEffect(() => {
    if (!version?.want || look?.status !== "done" || shot?.id || (shot && ended(shot)))
      return;
    if (posting.current === version.req) return;
    posting.current = version.req;
    const body = new FormData();
    body.set("settings", version.want);
    setLast({ shot: { id: "", status: "sending" } });
    post(`/api/looks/${look.id}/clips`, body, version.req)
      .then(
        (id): Job => ({ id, status: "queued" }),
        (e): Job => ({ id: "", status: "failed", error: e.message }),
      )
      .then((shot) => {
        posting.current = "";
        setLast({ shot });
      });
  }, [look?.id, look?.status, shot?.status, version?.req]);
  const makeShot = () => {
    // No job id came back: the API may still have the clip, so ask with the same request id.
    const unsure = shot?.id === "" && version!.want === want;
    setLast({
      want,
      req: unsure ? version!.req : crypto.randomUUID(),
      shot: { id: "", status: "sending" },
    });
  };
  async function makeLook(
    url: string,
    body: FormData,
    v: Pick<Version, "prompt" | "seed" | "files" | "text" | "note" | "want">,
  ) {
    const before = runs;
    const look = { id: "", status: "sending" };
    setRuns([...runs, { ...v, look, shot: null, req: crypto.randomUUID() }].slice(-20));
    try {
      setLast({ look: { id: await post(url, body), status: "queued" } });
    } catch (e) {
      setRuns(before);
      message((e as Error).message);
    }
  }
  // Puts the current version at the far end, so going back never loses a paid video.
  function back() {
    const rest = runs.slice(0, -1),
      prev = rest.at(-1)!;
    if (cfg.prompt.trim() === version!.prompt)
      patch({ prompt: prev.prompt, seed: prev.seed });
    setRuns(look!.status === "failed" ? rest : [version!, ...rest]);
  }
  function editLook(note: string) {
    message("");
    const body = new FormData();
    body.set("settings", JSON.stringify({ prompt: note, seed: cfg.seed }));
    makeLook(`/api/looks/${look!.id}/edits`, body, {
      ...version!,
      text: version!.text + ". " + note,
      note,
      want: "",
    });
  }
  function runWan() {
    message("");
    if (standalone)
      return message("Bản HTML chỉ thử giao diện. Mở Studio để tạo video.");
    if (!has("tryon")) return message("Thêm node Try-On để nhận kết quả.");
    if (!Number.isInteger(cfg.seed) || cfg.seed < 0 || cfg.seed > 2147483647)
      return message("Kiểm tra lại seed.");
    if (fresh && look?.status === "done" && !(shot?.status === "done" && version!.want === want))
      return makeShot();
    const prompt = cfg.prompt.trim();
    if (!sent.length) return message("Chọn và nối ít nhất 1 ảnh.");
    if (sent.some((k) => !files[k]!.type.startsWith("image/")))
      return message("Luồng này chỉ nhận ảnh, không nhận video.");
    if (!prompt) return message("Nhập prompt mô tả video bạn muốn.");
    // "ảnh 2 người" is a picture of two people, not image 2.
    for (const [, n] of prompt.matchAll(/(?:ảnh|hình|image|picture)\s*(\d)(?!\w|\s*người)/giu))
      if (+n < 1 || +n > sent.length)
        return message(`Prompt nhắc ảnh ${n} nhưng mới có ${sent.length} ảnh.`);
    // Nothing changed since the finished video: the same seed would only repeat it.
    const seed =
      fresh && look?.status === "done" ? (cfg.seed + 1) % 2147483648 : cfg.seed;
    patch({ seed });
    const body = new FormData();
    body.set("settings", JSON.stringify({ prompt, seed }));
    for (const k of sent) body.append("images", files[k]!);
    makeLook("/api/looks", body, {
      prompt,
      seed,
      files: picked,
      text: prompt,
      note: "",
      want: clipOf(seed, prompt),
    });
  }
  const go = () => (wan ? runWan() : submitFlow());
  const urls = {
    video,
    matte,
    product,
    background,
    ref1,
    ref2,
    ref3,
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
            }[k as string]
          : ""),
    ]),
  );
  const tools = {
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
  } as Tools;
  const step = !ended(shot) ? shot : !ended(look) ? look : null,
    failed = [shot, look].find((j) => j?.status === "failed");
  const stage = step === look && !version?.want ? "Sửa ảnh" : step === look ? "1/2 Ghép ảnh" : "2/2 Tạo video";
  const runLabel = wan
    ? step
      ? stage
      : fresh && shot?.status === "done" && version!.want === want
        ? "Tạo bản khác"
        : "Tạo video"
    : busy
      ? states[job!.status]
      : isAI
        ? "Chạy GPU"
        : "Kiểm tra";
  const locked =
    (wan ? wanBusy || info?.engine === "comfy" : busy) ||
    (!standalone && !info?.ffmpeg);
  if (wan)
    Object.assign(tools, {
      result: shot?.status === "done" ? `/api/jobs/${shot.id}/video` : "",
      status: step
        ? `${stage} · ${words[step.status]}${step.log ? " · " + step.log : ""}`
        : failed
          ? "Lỗi · " + failed.error
          : shot?.status === "done"
            ? (shot.ai
                ? "Tải MP4 AI"
                : "Tải clip mô phỏng · chưa ghép ảnh, chưa có chuyển động") +
              (fresh && version!.want === want ? "" : " · của cấu hình trước")
            : look?.status === "done"
              ? look.ai
                ? "Kiểm tra mặt, tay, trang phục rồi duyệt."
                : "Mô phỏng CPU · chưa ghép ảnh"
              : "",
    });
  const nextRef = photos.find((r) => !has(r));
  Object.assign(tools, {
    has,
    focus: insert,
    addRef: nextRef && has("tryon") ? () => insert(nextRef) : undefined,
    sent,
    label,
    out,
    setOut,
    engine: info?.engine,
    version,
    versions: runs.length,
    busy: wanBusy,
    edit: editLook,
    back,
    approve: makeShot,
    run: go,
    runLabel,
    locked,
    step: wan ? step : null,
  });
  const hides = (id: string) =>
    (has("tryon") && inCard.includes(id)) ||
    (wan ? id === "zone" || id === "matte" : isRef(id));
  const links = edges.map((e) =>
    // The clip step lives in the Try-On card, so its input wire ends there.
    hides("clip") && e.target === "clip"
      ? { ...e, target: "tryon" }
      : { ...e, hidden: hides(e.source) || hides(e.target) },
  );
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
          if (!locked) go();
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
              ["swap", "Thay đồ", Shirt],
              ["look", "Ảnh → Video", Clapperboard],
              ["video", "VACE", Scan],
              ["plan", "Kế hoạch", BookOpen],
            ] as const
          ).map(([id, label, I]) => (
            <button
              key={id}
              className={tab === id ? "active" : ""}
              onClick={() => {
                setTab(id);
                setMarks((m) => (m[id] === "done" ? { ...m, [id]: "" } : m));
                setPanel("");
                message("");
              }}
            >
              <I size={16} />
              {label}
              {marks[id] && (
                <i
                  role="img"
                  className={"mark-" + marks[id]}
                  aria-label={marks[id] === "run" ? "Đang chạy" : "Có kết quả mới"}
                />
              )}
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
              disabled={locked}
              onClick={go}
              title="Ctrl / Cmd + Enter"
            >
              <Play fill="currentColor" size={15} />
              {runLabel}
            </button>
          )}
        </div>
      </header>
      {/* Hidden, not removed: uploads, picked files and progress go on in the background. */}
      <div hidden={tab !== "swap"}>
        <SwapVideo engine={info?.engine} onBusy={(live) => mark("swap", live)} />
      </div>
      <div hidden={tab !== "look"}>
        <LookVideo engine={info?.engine} onBusy={(live) => mark("look", live)} />
      </div>
      {tab === "plan" ? (
        <iframe title="Kế hoạch dự án" className="planFrame" src="/plan.html" />
      ) : tab === "swap" || tab === "look" ? null : tab === "flow" ? (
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
                {wan ? "Ảnh → Video" : has("tryon") ? "Video Try-On" : "Video Clip"}{" "}
                <small>
                  {" "}
                  / {wan ? "Qwen + Wan 2.2" : has("tryon") ? "VACE " + cfg.model : "FFmpeg"}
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
                key={epoch + out.pipe}
                nodes={nodes.map((n) => ({
                  ...n,
                  hidden: hides(n.id),
                  data: {
                    t: tools,
                    still: files.video?.type.startsWith("image/"),
                  },
                }))}
                edges={links}
                nodeTypes={nodeTypes}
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
                onBeforeDelete={async (gone) => {
                  // drop() also removes the steps held inside the Try-On card.
                  if (gone.nodes.some((n) => n.id === "tryon")) drop("tryon");
                  else remember();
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
                  ...(window.innerWidth < 700 && wan && has("tryon")
                    ? { nodes: [{ id: "tryon" }] }
                    : window.innerWidth < 700 && has("video")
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
                onConnect={(link) => {
                  const c =
                    hides("clip") && link.source === "video"
                      ? { ...link, target: "clip" }
                      : link;
                  remember();
                  setEdges((es) =>
                    addEdge(
                      edge(c.source, c.target, c.targetHandle!),
                      es.filter(
                        (e) =>
                          e.target !== c.target ||
                          e.targetHandle !== c.targetHandle ||
                          (c.targetHandle === "refs" && e.source !== c.source),
                      ),
                    ),
                  );
                  message("");
                }}
              >
                <Background
                  variant={BackgroundVariant.Dots}
                  gap={24}
                  size={1.2}
                  color="#24262b"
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
                        .filter((k) => k !== "text" && !hides(k))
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
                              {wan && (assets as string[]).includes(k) ? label(k) : titles[k]}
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

                      <button
                        onClick={() =>
                          change({
                            ...preset("zone"),
                            settings: { ...init, prompt: "" },
                            out: { ...outInit },
                          })
                        }
                      >
                        Nhiều ảnh → Video
                      </button>
                      <button
                        onClick={() =>
                          change({
                            ...preset("matte"),
                            out: { ...outInit, pipe: "vace" },
                          })
                        }
                      >
                        T4 · Video mask
                      </button>
                      <button
                        onClick={() =>
                          change({
                            ...preset("zone"),
                            out: { ...outInit, pipe: "vace" },
                          })
                        }
                      >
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
                            out: { ...outInit, pipe: "vace" },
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
                        Kéo thẻ để di chuyển. Kéo biểu tượng bên phải thẻ tới
                        cổng cùng màu bên trái thẻ kết quả. Chọn dây hoặc node, nhấn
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
                {nodes.filter((n) => !hides(n.id)).length} nodes　
                {links.filter((e) => !e.hidden).length} links
              </span>
              <span>
                {standalone
                  ? "Mô phỏng UI · Chưa kết nối GPU"
                  : wan
                    ? step
                      ? tools.status
                      : "Sẵn sàng"
                    : job
                      ? states[job.status]
                      : "Sẵn sàng"}
              </span>
              <span>
                {wan
                  ? `${out.fps} fps　${out.seconds} s`
                  : `16 fps　${cfg.frames} frames`}
              </span>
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
          result={result ? "/api/jobs/" + result + "/video" : ""}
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
