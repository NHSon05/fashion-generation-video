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
  type Connection,
  type NodeProps,
  useNodesState,
  useEdgesState,
} from "@xyflow/react";
import {
  Workflow,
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
  Check,
  ArrowUp,
  Settings2,
  ChevronDown,
  ImagePlus,
  Cable,
  Trash2,
  Unplug,
} from "lucide-react";
import { Menu, type MenuGroup } from "./Menu";
import { chosen, mentioned } from "./refs";
import { LookVideo, Progress, ended, post, usePoll, words, type Job } from "./LookVideo";

const kinds = [
  "source",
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
type Asset = "source" | "video" | "matte" | "product" | "background" | (typeof refs)[number];
const assets: Asset[] = ["source", "video", "product", "background", ...refs, "matte"];
// Reading order of the cards on the canvas; empty ones are numbered this way.
const photos = ["video", "product", "ref1", "background", "ref2", "ref3"] as const;
const isRef = (id: string) => (refs as readonly string[]).includes(id);
const title: Record<Kind, string> = {
  source: "Video người mẫu",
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
  source: Clapperboard,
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
    source: ["source"],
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
  source: [-330, 0],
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
  source: "#ffd479",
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
  source: "source",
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
type Conf = typeof init;
// Workflow modes. "wan": photos → video (Qwen then Wan 2.2). "swap": new clothes on a video (WearAct).
// "vace": the older try-on graph. The first two share the free, numbered image cards.
type Pipe = "wan" | "swap" | "vace";
const lengths = [3, 5, 10, 15, 20, 30]; // seconds WearAct may take from the video
const outInit = {
  pipe: "wan" as Pipe,
  motion: "",
  profile: "test",
  seconds: 3,
  fps: 16,
  // Outfit mode keeps its own prompt and length: both mean something else there.
  wear: "",
  length: 5,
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
// The engine on this machine decides the flow, whatever a file or an earlier visit says.
const allowed = (pipe: Pipe, engine?: string): Pipe =>
  engine === "comfy" ? "vace" : engine === "fashion" && pipe === "vace" ? "wan" : pipe;
// Files from before this flow have no "out" and stay VACE workflows.
function readOut(o: any): Out {
  if (!o) return { ...outInit, pipe: "vace" };
  return {
    pipe: ["vace", "swap"].includes(o.pipe) ? o.pipe : "wan",
    motion: typeof o.motion === "string" ? o.motion.slice(0, 1500) : "",
    profile: Object.hasOwn(profiles, o.profile) ? o.profile : outInit.profile,
    seconds: [1, 2, 3, 4, 5].includes(o.seconds) ? o.seconds : outInit.seconds,
    fps: [16, 24, 32].includes(o.fps) ? o.fps : outInit.fps,
    wear: typeof o.wear === "string" ? o.wear.slice(0, 1500) : "",
    length: lengths.includes(o.length) ? o.length : outInit.length,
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
// An outfit change has no picture step: look is null and shot is the whole job.
type Version = {
  key: string;
  look: Job | null;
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
    return (JSON.parse(storage.get("fashion.runs") || "[]") as Version[])
      .filter((v) => (v.look ?? v.shot)?.id)
      .map((v) => ({ ...v, key: v.key || v.req }));
  } catch {
    return [];
  }
}
function WorkflowRun({
  version, latest, update, message,
}: {
  version: Version;
  latest: boolean; // the one on screen; an older one speaks up only when its video could not be sent
  update: (v: Partial<Version>) => void;
  message: (text: string) => void;
}) {
  const { look, shot, want, req } = version;
  const tell = latest ? message : () => {};
  usePoll(look, (look) => update({ look }), tell);
  usePoll(shot, (shot) => update({ shot }), tell);
  const posting = useRef("");
  useEffect(() => {
    if (!want || look?.status !== "done" || shot?.id || shot?.status === "failed" || posting.current === req)
      return;
    posting.current = req;
    const body = new FormData();
    body.set("settings", want);
    update({ shot: { id: "", status: "sending" } });
    post(`/api/looks/${look.id}/clips`, body, req)
      .then(
        (id) => ({ id, status: "queued" }),
        (e) => {
          message(`Chưa gửi được bước tạo video của “${version.prompt.slice(0, 40)}”: ${e.message} ${latest ? "Bấm" : "Mở bản đó bằng Quay lại bản trước rồi bấm"} Duyệt & tạo video để gửi lại.`);
          return { id: "", status: "failed", error: e.message };
        },
      )
      .then((shot) => {
        posting.current = "";
        update({ shot });
      });
  }, [look?.id, look?.status, shot?.id, shot?.status, want, req]);
  return null;
}

type QueueJob = Job & { kind: string; created: number };
const queueNames: Record<string, string> = {
  workflow: "Workflow",
  look: "Ảnh thử đồ",
  clip: "Tạo video",
  swap: "Thay đồ",
};

function JobQueue({ review, close }: { review: (job: Job) => void; close: () => void }) {
  const [queue, setQueue] = useState<{ jobs: QueueJob[]; paused: string | null }>();
  const [offline, setOffline] = useState(false);
  const [resuming, setResuming] = useState(false);
  async function resume() {
    if (!window.confirm("Chỉ tiếp tục khi lượt GPU cũ đã dừng: lệnh nvidia-smi không còn tiến trình model nào, hoặc hàng đợi ComfyUI đã trống. Tiếp tục?"))
      return;
    setResuming(true);
    try {
      const r = await fetch("/api/queue/resume", { method: "POST", headers: { "X-Studio": "1" }, body: "{}" });
      if (!r.ok) throw Error();
      setQueue(await r.json());
    } catch {
      setOffline(true);
    } finally {
      setResuming(false);
    }
  }
  useEffect(() => {
    const ctrl = new AbortController();
    let timer = 0;
    async function refresh() {
      try {
        const response = await fetch("/api/jobs", { signal: ctrl.signal });
        if (!response.ok) throw Error();
        const data = await response.json();
        if (!ctrl.signal.aborted) {
          setQueue(data);
          setOffline(false);
        }
      } catch {
        if (!ctrl.signal.aborted) setOffline(true);
      }
      if (!ctrl.signal.aborted) timer = window.setTimeout(refresh, 1500);
    }
    refresh();
    return () => {
      ctrl.abort();
      clearTimeout(timer);
    };
  }, []);
  return (
    <aside className="job-queue" aria-label="Danh sách tác vụ">
      <h2>
        Tác vụ
        <button aria-label="Đóng danh sách tác vụ" onClick={close}>
          <X size={16} />
        </button>
      </h2>
      {offline && <p role="status">Mất kết nối với Studio API.</p>}
      {queue?.paused != null && (
        <div className="paused">
          <p role="status">Hàng đợi tạm dừng. {queue.paused}</p>
          <button disabled={resuming} onClick={resume}>Tiếp tục</button>
        </div>
      )}
      {queue?.jobs.length === 0 && <p>Chưa có tác vụ.</p>}
      <ul>
        {queue?.jobs.map((job) => (
          <li key={job.id}>
            <div>
              <strong>{queueNames[job.kind]}</strong>{" "}
              <time dateTime={new Date(job.created * 1000).toISOString()}>
                {new Date(job.created * 1000).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" })}
              </time>{" "}
              <small>{job.id.slice(0, 8)}</small>
              <div>
                {words[job.status]}
                {job.status === "done" && !job.ai ? " · mô phỏng CPU, không phải AI" : ""}
                {job.progress != null && !ended(job) ? ` · ${Math.round(job.progress)}%` : ""}
                {job.error ? ` · ${job.error}` : ""}
              </div>
            </div>
            {job.status === "done" && (
              job.kind === "look" ? (
                <button onClick={() => review(job)}>Mở ảnh</button>
              ) : (
                <a href={`/api/jobs/${job.id}/video`} download>Tải video</a>
              )
            )}
          </li>
        ))}
      </ul>
    </aside>
  );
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
  setPipe: (p: Pipe) => void;
  engine?: string;
  ask?: () => void; // let Gemini write the prompt from the images
  asking: boolean;
  version?: Version;
  versions: number;
  label: (k: Kind) => string;
  edit: (text: string) => void;
  lift: (px: number) => void; // move the canvas view up
  back: () => void;
  approve: () => void;
  busy: boolean;
  run: () => void;
  runLabel: string;
  locked: boolean;
  step: Job | null; // the running picture or video job
};
const titles: Record<Kind, string> = {
  source: "Load Model Video",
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
  source: "Video người mẫu",
  video: "Người mẫu",
  product: "Trang phục",
  mask: "Vùng thay đồ",
  background: "Ảnh nền (tùy chọn)",
  refs: "Ảnh thêm: giày, túi, đạo cụ… (tùy chọn)",
};
const portIcons: Record<string, typeof Film> = {
  source: Clapperboard,
  video: Film,
  product: Shirt,
  mask: Scan,
  background: Mountain,
  refs: ImagePlus,
};
function Composer({ t, still }: { t: Tools; still: boolean }) {
  const { cfg: c, patch, out, setOut } = t,
    wan = out.pipe === "wan",
    wear = out.pipe === "swap",
    vace = out.pipe === "vace";
  const film: Asset[] = wear && t.has("source") && t.urls.source ? ["source"] : [];
  const shown = vace
    ? assets.filter((k) => k !== "source" && t.has(k) && t.urls[k])
    : [...film, ...t.sent];
  const prompt = wear ? out.wear : c.prompt;
  const used = wear ? t.sent.filter((_, i) => chosen(t.sent.length, prompt).includes(i + 1)) : t.sent;
  const [open, setOpen] = useState<"" | "mode" | "more">("");
  const toggle = (id: "mode" | "more") => setOpen(open === id ? "" : id);
  const Mode = wan ? Clapperboard : Shirt;
  const numeric = (
    label: string,
    key: "start" | "steps" | "seed",
    min: number,
    max: number,
  ) => (
    <Numeric label={label} min={min} max={max} value={c[key]}
      onChange={(v) => patch({ [key]: v })} />
  );
  // A growing prompt must not push the send button below the canvas.
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = box.current!, canvas = el.closest(".canvas");
    if (!canvas || !el.contains(document.activeElement)) return;
    const over = el.getBoundingClientRect().bottom + 12 - canvas.getBoundingClientRect().bottom;
    if (over > 0) t.lift(over);
  }, [prompt, out.motion]);
  return (
    <div className="composer nodrag nowheel nopan" ref={box}>
      <div className="refs">
        {shown.map((k, i) => (
            <button
              key={k}
              className={wear && k !== "source" && !used.includes(k) ? "idle" : undefined}
              title={t.label(k)}
              aria-label={"Tới " + t.label(k)}
              onClick={() => t.focus(k)}
            >
              {k !== "matte" && k !== "source" && (!vace || k !== "video" || still) ? (
                <img src={t.urls[k]} alt="" />
              ) : (
                <video src={t.urls[k]} muted playsInline preload="metadata" />
              )}
              <small>{k === "source" ? "Video" : i + 1 - film.length}</small>
            </button>
          ))}
      </div>
      {wan && <b className="field">Ghép ảnh</b>}
      <textarea
        aria-label="Prompt"
        placeholder={
          wear
            ? "Không bắt buộc. Ví dụ: mặc áo ở ảnh 1 và quần ở ảnh 2, giữ nguyên giày. Tiếng Anh thường cho kết quả tốt hơn."
            : wan
            ? "Ví dụ: người ở ảnh 1 và người ở ảnh 2 mặc váy ảnh 3, đi dạo trên bãi biển ảnh 4"
            : "Mô tả trang phục và những gì cần giữ nguyên…"
        }
        rows={2}
        maxLength={1500}
        value={prompt}
        onChange={(e) =>
          wear ? setOut({ wear: e.target.value }) : patch({ prompt: e.target.value })
        }
        onKeyDown={(e) => {
          if (!t.ask || t.asking || e.key !== "Tab" || e.shiftKey) return;
          e.preventDefault(); // only while the prompt is empty; otherwise Tab moves on as usual
          t.ask();
        }}
      />
      {prompt.length > 1200 && <span className="count">{prompt.length}/1500</span>}
      {t.ask && (
        <div className="ask">
          <button className="offer" disabled={t.asking} onClick={t.ask}>
            {t.asking ? "Gemini đang đọc ảnh…" : <><kbd>Tab</kbd> Gemini viết giúp</>}
          </button>
          <small>Bấm sẽ gửi ảnh tới Google</small>
        </div>
      )}
      {used.length < t.sent.length && (
        <small role="status">
          {used.length
            ? `Theo prompt, chỉ mặc ${used.map(t.label).join(", ")}`
            : "Prompt đang bỏ hết ảnh trang phục"}
        </small>
      )}
      {wan && shown.length > 3 && <small>Trên 3 ảnh dễ lẫn khuôn mặt hoặc trang phục</small>}
      {wan && (
        <>
          <b className="field line">Chuyển động</b>
          <textarea
            aria-label="Chuyển động"
            placeholder="Không bắt buộc. Ví dụ: xoay vai, bước tới, máy quay cố định"
            rows={1}
            maxLength={1500}
            value={out.motion}
            onChange={(e) => setOut({ motion: e.target.value })}
          />
        </>
      )}
      <div
        className="pills"
        tabIndex={-1}
        onBlur={(e) => !e.currentTarget.contains(e.relatedTarget) && setOpen("")}
        onKeyDown={(e) => e.key === "Escape" && setOpen("")}
      >
        {open === "mode" && (
          <div className="more modes" role="group" aria-label="Chế độ">
            {(
              [
                ["wan", "Tạo video", "Từ ảnh và prompt", Clapperboard],
                ["swap", "Thay đồ", "Đổi trang phục trong video có sẵn", Shirt],
              ] as const
            ).map(([pipe, name, hint, I]) => {
              const on = wan === (pipe === "wan");
              return (
                <button
                  key={pipe}
                  aria-pressed={on}
                  disabled={pipe === "wan" && t.engine === "comfy"}
                  onClick={() => {
                    setOpen("");
                    if (!on) t.setPipe(pipe);
                  }}
                >
                  <I size={17} />
                  <span>
                    {name}
                    <small>{hint}</small>
                  </span>
                  {on && <Check size={15} />}
                </button>
              );
            })}
          </div>
        )}
        {open === "more" && (
          <div className="more" role="group" aria-label="Cấu hình">
            <Pick
              label="Model"
              value={vace ? c.model : out.pipe}
              options={
                wan
                  ? [["wan", "Qwen + Wan 2.2"]]
                  : [
                      ["swap", "WearAct", t.engine === "comfy"],
                      ["1.3B", "VACE 1.3B", t.engine === "fashion"],
                      ["14B", "VACE 14B", t.engine === "fashion"],
                    ]
              }
              onChange={(v) => {
                const own = v === "wan" || v === "swap";
                t.setPipe(own ? v : "vace");
                if (!own) patch({ model: v });
              }}
            />
            {vace ? (
              <>
                <Pick
                  label="Số khung hình"
                  value={c.frames}
                  options={[9, 17, 49].map((f) => [f, `${(f / 16).toFixed(1)}s · ${f}`])}
                  onChange={(v) => patch({ frames: +v })}
                />
                <Pick
                  label="Khung xử lý"
                  value={c.size}
                  options={[["compact", "288 × 512"], ["standard", "480 × 720"]]}
                  onChange={(size) => patch({ size })}
                />
                {numeric("steps", "steps", 4, 50)}
                {!still && numeric("start (s)", "start", 0, 600)}
              </>
            ) : wear ? (
              <Pick
                label="Thời lượng"
                value={out.length}
                options={lengths.map((n) => [n, `${n} giây`])}
                onChange={(v) => setOut({ length: +v })}
              />
            ) : (
              <>
                <Pick
                  label="Thời lượng"
                  value={out.seconds}
                  options={[1, 2, 3, 4, 5].map((n) => [n, `${n} giây`])}
                  onChange={(v) => setOut({ seconds: +v })}
                />
                <Pick
                  label="FPS"
                  value={out.fps}
                  options={[16, 24, 32].map((n) => [n, `${n} fps`])}
                  onChange={(v) => setOut({ fps: +v })}
                />
                <Pick
                  label="Chất lượng"
                  value={out.profile}
                  options={Object.entries(profiles)}
                  onChange={(profile) => setOut({ profile })}
                />
              </>
            )}
            {numeric("seed", "seed", 0, 2147483647)}
            <small>
              {wear
                ? "480p · 24 fps · lấy từ đầu video"
                : wan
                  ? "Wan tạo 16 fps, mức cao hơn là nội suy"
                  : "cfg 5.0 · uni_pc · simple · MP4 16 fps"}
            </small>
          </div>
        )}
        <button title="Chế độ" aria-expanded={open === "mode"} onClick={() => toggle("mode")}>
          <Mode size={15} />
          <span>{wan ? "Tạo video" : "Thay đồ"}</span>
          <ChevronDown size={14} />
        </button>
        <button title="Cấu hình" aria-expanded={open === "more"} onClick={() => toggle("more")}>
          <Settings2 size={15} />
          <span>
            {wan
              ? `Qwen + Wan 2.2 · ${out.seconds}s`
              : wear
                ? `WearAct · ${out.length}s`
                : `VACE ${c.model} · ${(c.frames / 16).toFixed(1)}s`}
          </span>
          <ChevronDown size={14} />
        </button>
        <button
          className="send"
          title={t.runLabel}
          aria-label={t.runLabel}
          disabled={t.locked}
          onClick={() => {
            setOpen("");
            t.run();
          }}
        >
          <ArrowUp size={18} />
        </button>
      </div>
    </div>
  );
}
function Pick(p: {
  label: string;
  value: string | number;
  options: [value: string | number, text: string, disabled?: boolean][];
  onChange: (v: string) => void;
}) {
  return (
    <label className="widget">
      {p.label}
      <select aria-label={p.label} value={p.value} onChange={(e) => p.onChange(e.target.value)}>
        {p.options.map(([value, text, disabled]) => (
          <option key={value} value={value} disabled={disabled}>
            {text}
          </option>
        ))}
      </select>
    </label>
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
    I = t.out.pipe !== "vace" && photos.includes(id as any) ? ImagePlus : icons[kind],
    { cfg: c, patch, urls, names, result, status } = t,
    asset = kind as Asset,
    url = urls[asset];
  const [playing, play] = useState(false);
  const upload = (assets as string[]).includes(id),
    wan = t.out.pipe !== "vace", // numbered image cards
    wear = t.out.pipe === "swap",
    film = id === "source",
    photo = wan && t.version?.look?.status === "done" ? t.version.look : null,
    image = (wan && !film) || id === "product" || id === "background" || isRef(id),
    name = wan && upload ? t.label(kind) : title[kind],
    still = image || (id === "video" && Boolean(data.still)),
    sampled = !!names[asset]?.startsWith("Mẫu · "),
    shows = id === "tryon" || id === "export";
  const ports = Object.keys(sockets[id] || {}).filter(
    (p) =>
      p !== "prompt" &&
      p !== (wan ? "mask" : "refs") &&
      (p !== "source" || wear),
  );
  return (
    <div
      className={"block n-" + id + (selected ? " chosen" : "")}
      style={{ "--accent": colorOf(kind) } as React.CSSProperties}
    >
      <div className="nodeLabel">
        <I size={15} />
        {id === "tryon" && wan
          ? "Kết quả · " + (wear ? "WearAct" : "Qwen + Wan 2.2")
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
          const P = wan && id === "tryon" && p !== "source" ? ImagePlus : portIcons[p];
          return (
            <Handle
              key={p}
              type="target"
              id={p}
              position={Position.Left}
              title={wan && p !== "source" ? "Ảnh" : portNames[p]}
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
                  : film
                    ? "video/mp4,video/quicktime"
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
                {film
                  ? "Chọn video người mẫu"
                  : wear
                  ? "Chọn ảnh trang phục"
                  : wan
                  ? "Chọn ảnh bất kỳ"
                  : id === "product"
                    ? "Chọn ảnh trang phục"
                    : id === "background"
                      ? "Chọn ảnh nền"
                      : id === "video"
                        ? "Chọn ảnh hoặc video MP4"
                        : "Chọn video mask MP4"}
                {film ? (
                  <small>MP4 hoặc MOV, tối đa 100 MiB</small>
                ) : wan ? (
                  <small>
                    {wear ? "Áo, quần, váy, giày, mũ, túi…" : "Người, trang phục, nền, đạo cụ…"}
                  </small>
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
                  {standalone
                    ? "Bản mẫu ngoại tuyến"
                    : wear
                      ? "MP4 · Giữ âm thanh gốc"
                      : "MP4 · Không âm thanh"}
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
      {id === "tryon" && wan && <Review key={(t.version?.look ?? t.version?.shot)?.id} t={t} />}
      {id === "tryon" && <Composer t={t} still={Boolean(data.still)} />}
    </div>
  );
}
// Below the result: correct the picture with a prompt, then approve it for the video.
function Review({ t }: { t: Tools }) {
  const [text, setText] = useState("");
  const v = t.version;
  if (!v || t.busy) return null;
  const ready = t.out.pipe === "wan" && v.look?.status === "done";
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
    [tab, setTab] = useState("flow"),
    [review, setReview] = useState<Job>(),
    [queueOpen, setQueueOpen] = useState(!standalone && storage.get("fashion.queue") === "1"),
    [epoch, reset] = useState(0);
  const [out, setOutState] = useState<Out>(initial.out || outInit);
  const setOut = (o: Partial<Out>) => setOutState((old) => ({ ...old, ...o }));
  const wan = out.pipe !== "vace", // free, numbered image cards
    wear = out.pipe === "swap";
  const [info, setInfo] = useState<{ engine: string; ffmpeg: boolean; gemini?: boolean }>(),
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
  const [removed, setRemoved] = useState<Partial<Record<Asset, boolean>>>(() =>
    storage.get("fashion.edited")
      ? { video: true, product: true, matte: true }
      : {},
  );
  function choose(k: Asset, f?: File) {
    if (isRef(k) || k === "source") {
      setFiles((old) => ({ ...old, [k]: f }));
      message("");
      return;
    }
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
  const source = useURL(files.source),
    video =
      useURL(files.video) || (!removed.video ? demo.video : undefined),
    product =
      useURL(files.product) || (!removed.product ? demo.product : undefined),
    matte = useURL(files.matte) || (!removed.matte ? demo.matte : undefined),
    background = useURL(files.background),
    ref1 = useURL(files.ref1),
    ref2 = useURL(files.ref2),
    ref3 = useURL(files.ref3);
  // VACE has no extra references or model video, and its background card may stay empty.
  const skips = (id: string) =>
    isRef(id) || id === "source" || (id === "background" && !files.background);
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
        setOutState((o) => ({ ...o, pipe: allowed(o.pipe, i.engine) }));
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
    if (p.out) setOut({ ...p.out, pipe: allowed(p.out.pipe, info?.engine) });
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
  const setPipe = (pipe: Pipe) => {
    setOut({ pipe });
    // Outfit mode needs the model video card; graphs from before this mode do not have it.
    if (pipe === "swap" && !has("source")) {
      setNodes((ns) => [...ns, node("source")]);
      setEdges((es) => [...es, edge("source", "tryon", "source")]);
    }
  };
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
  // at: where on the canvas the new card goes; the view then stays as it is.
  const insert = (id: Kind, at?: { x: number; y: number }) => {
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
        const next = absorb([...nodes, node(id, at?.x, at?.y)], [...edges, ...wire]);
        setNodes(next.nodes);
        setEdges(next.edges);
      }
      if (!at) reset((x) => x + 1);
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
        // These ports are optional or belong to the other modes.
        if (["prompt", "background", "refs", "source"].includes(port) && !links.length)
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
  const showQueue = (on: boolean) => {
    setQueueOpen(on);
    storage.set("fashion.queue", on ? "1" : "");
    setTimeout(fit, 80); // once the canvas has its new width
  };
  const updateRun = (key: string, update: Partial<Version>) =>
    setRuns((r) => r.map((v) => v.key === key ? { ...v, ...update } : v));
  const setLast = (update: Partial<Version>) => updateRun(version!.key, update);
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
    (k) => k !== "matte" && k !== "source" && has(k) && linked(k) && files[k],
  );
  const film = has("source") && linked("source") ? files.source : undefined;
  const label = (k: Kind) => {
    if (!wan || !(photos as readonly string[]).includes(k)) return title[k];
    const empty = photos.filter((p) => has(p) && !sent.includes(p));
    const at = [...sent, ...empty].indexOf(k as Asset);
    return at < 0 ? "Thêm ảnh" : "Ảnh " + (at + 1);
  };
  const parts = [...(wear && film ? [film] : []), ...sent.map((k) => files[k]!)];
  const picked = JSON.stringify(parts.map((f) => [f.name, f.size, f.lastModified]));
  const prompt = (wear ? out.wear : cfg.prompt).trim();
  // Gemini reads the images only when asked, and only to write the prompt of a new picture.
  const [asking, setAsking] = useState(false);
  const current = useRef("");
  current.current = picked + prompt;
  async function ask() {
    const from = current.current, body = new FormData();
    for (const k of sent) body.append("images", files[k]!);
    message("");
    setAsking(true);
    try {
      const r = await fetch("/api/suggest", { method: "POST", headers: { "X-Studio": "1" }, body });
      const d = await r.json();
      if (!r.ok) throw new Error(String(d.detail));
      // Images or words changed meanwhile: the answer no longer fits.
      if (current.current === from) patch({ prompt: d.prompt });
    } catch (e) {
      message(e instanceof TypeError || e instanceof SyntaxError ? "Chưa gọi được Gemini. Thử lại sau." : (e as Error).message);
    } finally {
      setAsking(false);
    }
  }
  // After a reload the files are gone, which does not make the result stale.
  const fresh =
    !!version &&
    wear === !look &&
    version.prompt === prompt &&
    version.seed === cfg.seed &&
    (!parts.length || version.files === picked);
  // Without its own motion text, Wan reads the prompt and every correction so far.
  const clipOf = (seed: number, text: string) => {
    const { motion, profile, seconds, fps } = out;
    return JSON.stringify({ profile, seconds, fps, seed, motion: (motion.trim() || text).slice(0, 1500) });
  };
  const want = !version
    ? ""
    : look
      ? clipOf(version.seed, version.text)
      : JSON.stringify({ seconds: out.length });
  const makeShot = () => {
    if (!ended(shot)) {
      if (version!.want === want) return message("Video này đã được gửi.");
      setRuns((r) => [...r, { ...version!, key: crypto.randomUUID(),
        want, req: crypto.randomUUID(), shot: null }]);
      return;
    }
    // A lost response may have left a clip on the API, so retry with the same id.
    const unsure = shot?.id === "" && version!.want === want;
    setLast({
      want,
      req: unsure ? version!.req : crypto.randomUUID(),
      shot: { id: "", status: "sending" },
    });
  };
  // Starts a new version. Its first job is the picture, or the whole video in outfit mode.
  async function make(
    url: string,
    body: FormData,
    v: Pick<Version, "prompt" | "seed" | "files" | "text" | "note" | "want">,
  ) {
    const key = crypto.randomUUID();
    const first = (job: Job) =>
      url === "/api/swaps" ? { look: null, shot: job } : { look: job, shot: null };
    setRuns((r) => [
      ...r.filter((v, index) => index >= r.length - 19 || !ended(v.look) || !ended(v.shot)),
      { ...v, key, req: crypto.randomUUID(), ...first({ id: "", status: "sending" }) },
    ]);
    try {
      updateRun(key, first({ id: await post(url, body, key), status: "queued" }));
    } catch (e) {
      setRuns((r) => r.filter((v) => v.key !== key));
      message((e as Error).message);
    }
  }
  // Puts the current version at the far end, so going back never loses a paid video.
  function back() {
    const rest = runs.slice(0, -1),
      prev = rest.at(-1)!;
    // Bring back its prompt too, when both versions and the open mode are of one kind.
    if (wear === !look && wear === !prev.look && prompt === version!.prompt) {
      patch({ seed: prev.seed, ...(wear ? {} : { prompt: prev.prompt }) });
      if (wear) setOut({ wear: prev.prompt });
    }
    setRuns((look ?? shot)!.status === "failed" ? rest : [version!, ...rest]);
  }
  function editLook(note: string) {
    message("");
    const body = new FormData();
    body.set("settings", JSON.stringify({ prompt: note, seed: cfg.seed }));
    make(`/api/looks/${look!.id}/edits`, body, {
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
    if (!wear && fresh && look?.status === "done" && !(shot?.status === "done" && version!.want === want))
      return makeShot();
    if (wear && !film?.type.startsWith("video/"))
      return message("Chọn và nối video người mẫu.");
    if (!sent.length)
      return message("Chọn và nối ít nhất 1 ảnh" + (wear ? " trang phục." : "."));
    if (sent.some((k) => !files[k]!.type.startsWith("image/")))
      return message("Các thẻ Ảnh chỉ nhận ảnh, không nhận video.");
    if (!wear && !prompt) return message("Nhập prompt mô tả video bạn muốn.");
    if (wear && !chosen(sent.length, prompt).length) return message("Prompt đang bỏ hết ảnh trang phục.");
    // "ảnh 2 người" is a picture of two people, not image 2.
    for (const n of mentioned(prompt))
      if (+n < 1 || +n > sent.length)
        return message(`Prompt nhắc ảnh ${n} nhưng mới có ${sent.length} ảnh.`);
    // Nothing changed since the last run, finished or still waiting: the same seed would only repeat it.
    const first = wear ? shot : look;
    const same = !!first && first.status !== "failed" &&
      ((!wear && first.status === "done") || version!.want === want);
    const seed = fresh && same ? (cfg.seed + 1) % 2147483648 : cfg.seed;
    patch({ seed });
    const body = new FormData();
    const seconds = out.length;
    body.set("settings", JSON.stringify({ prompt, seed, ...(wear ? { seconds } : {}) }));
    if (wear) body.set("video", film!);
    for (const k of sent) body.append("images", files[k]!);
    make(wear ? "/api/swaps" : "/api/looks", body, {
      prompt,
      seed,
      files: picked,
      text: prompt,
      note: "",
      want: wear ? JSON.stringify({ seconds }) : clipOf(seed, prompt),
    });
  }
  const go = () => (wan ? runWan() : submitFlow());
  const urls = {
    source,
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
      // Same limits as the API, checked before a long upload.
      const mb = !f.type.startsWith("image/") ? 100 : wan ? 20 : 15;
      if (f.size > mb * 1024 ** 2)
        return message(`${f.name} nặng ${Math.ceil(f.size / 1024 ** 2)} MiB, tối đa ${mb} MiB.`);
      choose(id, f);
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
        ? states[job.status] + (job.error ? " · " + job.error : "")
        : "",
  } as Tools;
  const step = !ended(shot) ? shot : !ended(look) ? look : null,
    failed = [shot, look].find((j) => j?.status === "failed");
  const stage = !look ? "Thay đồ" : step === look && !version?.want ? "Sửa ảnh" : step === look ? "1/2 Ghép ảnh" : "2/2 Tạo video";
  const sending = look?.status === "sending" || shot?.status === "sending";
  const runLabel = wan
    ? sending
      ? stage
      : fresh && shot?.status === "done" && version!.want === want
        ? "Tạo bản khác"
        : wear
          ? "Thay đồ"
          : "Tạo video"
    : job?.status === "sending"
      ? states.sending
      : isAI
        ? "Chạy GPU"
        : "Kiểm tra";
  const locked =
    (wan ? sending || info?.engine === "comfy" : job?.status === "sending") ||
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
                : look
                  ? "Tải clip mô phỏng · chưa ghép ảnh, chưa có chuyển động"
                  : "Tải clip mô phỏng · chưa thay đồ") +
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
    setPipe,
    engine: info?.engine,
    ask: out.pipe === "wan" && info?.gemini && !prompt && sent.length > 0 &&
      sent.every((k) => files[k]!.type.startsWith("image/")) ? ask : undefined,
    asking,
    version,
    versions: runs.length,
    busy: wanBusy,
    edit: editLook,
    lift: (px: number) => {
      const v = flow?.getViewport();
      if (v) flow!.setViewport({ ...v, y: v.y - px });
    },
    back,
    approve: makeShot,
    run: go,
    runLabel,
    locked,
    step: wan ? step : null,
  });
  const hides = (id: string) =>
    (has("tryon") && inCard.includes(id)) ||
    (id === "source" && !wear) ||
    (wan ? id === "zone" || id === "matte" : isRef(id));
  const links = edges.map((e) =>
    // The clip step lives in the Try-On card, so its input wire ends there.
    hides("clip") && e.target === "clip"
      ? { ...e, target: "tryon" }
      : { ...e, hidden: hides(e.source) || hides(e.target) },
  );
  const connect = (link: Connection | Edge) => {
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
  };
  // Right-click menu: what it offers depends on what is under the pointer.
  const [menu, setMenu] = useState<{ x: number; y: number; node?: Kind; edge?: string }>();
  const openMenu = (e: MouseEvent | React.MouseEvent, on: { node?: Kind; edge?: string } = {}) => {
    // Text fields, videos and links keep the browser's own menu: paste, save, copy.
    if ((e.target as HTMLElement).closest("input,textarea,select,video,a")) return;
    e.preventDefault();
    setPanel("");
    // The keyboard's menu key may give no pointer position.
    const box = (e.target as HTMLElement).getBoundingClientRect();
    setMenu({ x: e.clientX || box.left + 24, y: e.clientY || box.top + 24, ...on });
  };
  function menuGroups(m: NonNullable<typeof menu>): MenuGroup[] {
    const cut = (gone: (e: Edge) => boolean) => () => {
      remember();
      setEdges((es) => es.filter((e) => !gone(e)));
    };
    if (m.edge)
      return [{ name: "Dây nối", items: [
        { icon: <Trash2 size={16} />, text: "Xóa dây", run: cut((e) => e.id === m.edge) },
      ] }];
    if (m.node) {
      const id = m.node, port = outputs[id] || "video", items: MenuGroup["items"] = [];
      if (id === "tryon")
        items.push({ icon: <Play size={16} />, text: runLabel, disabled: locked, run: go });
      if ((assets as string[]).includes(id))
        items.push({
          icon: <Upload size={16} />,
          text: urls[id as Asset] ? "Đổi tệp" : "Chọn tệp",
          run: () => document.getElementById("file-" + id)?.click(),
        });
      // Only wires you can see: the result card also has a hidden one to the export step.
      if (links.some((e) => e.source === id && !e.hidden))
        items.push({ icon: <Unplug size={16} />, text: "Ngắt dây", run: cut((e) => e.source === id) });
      else if (has("tryon") && sockets.tryon[port]?.includes(id))
        items.push({
          icon: <Cable size={16} />,
          text: "Nối vào kết quả",
          run: () => connect({ source: id, target: "tryon", sourceHandle: null, targetHandle: port }),
        });
      items.push({ icon: <Trash2 size={16} />, text: "Xóa node", run: () => drop(id) });
      return [{ name: nameOf(id), items }];
    }
    const at = flow?.screenToFlowPosition({ x: m.x, y: m.y });
    const list = kinds.filter((k) => k !== "text" && !hides(k));
    if (wan) list.sort((a, b) => nameOf(a).localeCompare(nameOf(b))); // image 1, 2, 3…
    const item = (k: Kind, run: () => void) => {
      const I = isPhoto(k) ? ImagePlus : icons[k];
      return { icon: <I size={16} color={colorOf(k)} />, text: nameOf(k), run };
    };
    return [
      {
        name: "Thêm node",
        // The image cards are all alike in this mode, so one entry adds the next free one.
        items: list
          .filter((k) => !has(k) && (!isPhoto(k) || k === nextRef))
          .map((k) => item(k, () => insert(k, at))),
      },
      { name: "Đi tới", items: list.filter(has).map((k) => item(k, () => insert(k))) },
    ];
  }
  const isPhoto = (k: Kind) => wan && (photos as readonly string[]).includes(k);
  const nameOf = (k: Kind) => (!wan ? titles[k] : k === "tryon" ? "Kết quả" : label(k));
  // Keep the send button of the result card clear of the zoom bar (phone) and the minimap.
  const room =
    window.innerWidth < 700
      ? ({ x: 0.1, top: 0.1, bottom: "76px" } as const)
      : map
        ? ({ x: 0.1, y: 0.1, right: "176px" } as const)
        : 0.1;
  const fit = () =>
    flow?.fitView({ padding: room, maxZoom: 1.3, duration: 250 });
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
    <div className={"shell " + tab + (queueOpen ? " beside" : "")}>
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
              ["look", "Ảnh → Video", Clapperboard],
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
          {!standalone && (
            <button className="queueToggle" title="Tác vụ" aria-expanded={queueOpen} onClick={() => showQueue(!queueOpen)}>
              <History size={16} />
              <span>Tác vụ</span>
            </button>
          )}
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
      {runs.map((v) => (
        <WorkflowRun key={v.key} version={v} latest={v.key === version?.key}
          update={(update) => updateRun(v.key, update)} message={message} />
      ))}
      {queueOpen && (
        <JobQueue close={() => showQueue(false)} review={(job) => { setReview({ ...job }); setTab("look"); }} />
      )}
      {/* Keep uploads, picked files and progress mounted when switching tabs. */}
      <div hidden={tab !== "look"}>
        <LookVideo engine={info?.engine} review={review} onBusy={(live) => mark("look", live)} />
      </div>
      {tab === "plan" ? (
        <iframe title="Kế hoạch dự án" className="planFrame" src="/plan.html" />
      ) : tab === "look" ? null : (
        <div className="editor">
          <div className="rail">
            {(
              [
                ["nodes", "Node", Boxes],
                ["presets", "Mẫu", LayoutTemplate],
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
                {wear ? "Thay đồ" : wan ? "Ảnh → Video" : has("tryon") ? "Video Try-On" : "Video Clip"}{" "}
                <small>
                  {" "}
                  / {wear ? "WearAct" : wan ? "Qwen + Wan 2.2" : has("tryon") ? "VACE " + cfg.model : "FFmpeg"}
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
                  padding: room,
                  maxZoom: 1.25,
                  ...(window.innerWidth < 700 && has("tryon")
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
                onConnect={connect}
                onPaneContextMenu={(e) => openMenu(e)}
                onNodeContextMenu={(e, n) => openMenu(e, { node: n.id as Kind })}
                onEdgeContextMenu={(e, l) => openMenu(e, { edge: l.id })}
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
              {menu && (
                <Menu
                  key={menu.x + "," + menu.y}
                  x={menu.x}
                  y={menu.y}
                  groups={menuGroups(menu)}
                  close={() => setMenu(undefined)}
                />
              )}
              {panel && (
                <div className="drawer">
                  <h3>
                    {
                      (
                        {
                          nodes: "Thư viện node",
                          presets: "Workflow mẫu",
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
                        onClick={() => {
                          const base = preset("zone");
                          change({
                            nodes: [...base.nodes, node("source")],
                            edges: [...base.edges, edge("source", "tryon", "source")],
                            settings: { ...init, prompt: "" },
                            out: { ...outInit, pipe: "swap" },
                          });
                        }}
                      >
                        Video + trang phục → Thay đồ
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
                  {panel === "help" && (
                    <>
                      <p>
                        Kéo thẻ để di chuyển. Kéo biểu tượng bên phải thẻ tới
                        cổng cùng màu bên trái thẻ kết quả. Chọn dây hoặc node, nhấn
                        Delete để xóa.
                      </p>
                      <p>
                        Nhấp chuột phải vào nền để thêm node, vào node hoặc dây
                        để xem thao tác. Nhấp đúp nền để mở thư viện. Cuộn để zoom, kéo nền để di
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
                {wear
                  ? `24 fps　${out.length} s`
                  : wan
                  ? `${out.fps} fps　${out.seconds} s`
                  : `16 fps　${cfg.frames} frames`}
              </span>
            </div>
          </div>
        </div>
      )}
      {msg && (
        <button role="status" className="toast" onClick={() => message("")}>
          {msg}
          <X size={15} />
        </button>
      )}
    </div>
  );
}
