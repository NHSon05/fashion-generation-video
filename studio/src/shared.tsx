"use client";

// Everything Studio.tsx and LookVideo.tsx share: jobs and API calls, saved data, form fields, the menu.
import {
  Fragment, useEffect, useLayoutEffect, useRef, useState,
  type ComponentProps, type KeyboardEvent, type ReactNode,
} from "react";
import type { LucideIcon } from "lucide-react";

export const IMAGES = "image/jpeg,image/png,image/webp";
export const PROMPT_MAX = 1500; // same limit as the API
export const SEED_MAX = 2147483647;
export const nextSeed = (seed: number) => (seed + 1) % (SEED_MAX + 1);
export const validSeed = (seed: number) => Number.isInteger(seed) && seed >= 0 && seed <= SEED_MAX;

// ---- Saved data. The offline sample page keeps its own copy.
export const standalone = typeof (window as any).__fashionDemo !== "undefined";
export const storage = {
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

// ---- Jobs
export type Job = {
  id: string;
  status: string;
  ai?: boolean;
  error?: string;
  log?: string;
  seconds?: number;
  progress?: number | null; // percent of the current phase, when the engine knows it
};
export const words: Record<string, string> = {
  restoring: "Đang mở lại",
  sending: "Đang tải lên",
  queued: "Đang đợi",
  preparing: "Kiểm tra ảnh",
  validated: "Đã kiểm tra",
  submitting: "Chuẩn bị",
  rendering: "Đang chạy model",
  done: "Đã xong",
  failed: "Lỗi",
};
// A job from before a reload. Its real status comes with the first poll.
export const restored = (id?: string | null): Job | null =>
  id ? { id, status: "restoring" } : null;
export const running = (j: Job | null) =>
  !ended(j) && j!.status !== "restoring";
export const ended = (j: Job | null) =>
  !j || ["done", "failed"].includes(j.status);

export const jobFile = (id: string, kind: "image" | "video") => `/api/jobs/${id}/${kind}`;

/** Sends a POST and returns its JSON. An API error is thrown with its own message. */
export async function send(url: string, body: BodyInit, headers?: Record<string, string>) {
  const r = await fetch(url, { method: "POST", headers: { "X-Studio": "1", ...headers }, body });
  const j = await r.json();
  if (!r.ok)
    throw Error(typeof j.detail === "string" ? j.detail : "Kiểm tra lại tệp và thông số.");
  return j;
}

/** Starts a job and returns its id. */
export async function post(url: string, body: FormData, id: string = crypto.randomUUID()) {
  // One id per click: a resend after a lost response gets the same job back.
  for (let tries = 3; ; tries--) {
    try {
      return (await send(url, body, { "X-Request-Id": id })).id as string;
    } catch (e) {
      if (!(e instanceof TypeError) || tries <= 1) throw e;
      await new Promise((ok) => setTimeout(ok, 1500));
    }
  }
}

const lost = "Mất kết nối. Đang thử lại, không gửi lại tác vụ.";
export function usePoll(
  job: Job | null,
  set: (j: Job) => void,
  message: (m: string) => void,
  gone?: () => void, // the server no longer has this job; without it the job shows as failed
) {
  useEffect(() => {
    if (!job?.id || ended(job)) return;
    let stop = false,
      down = false,
      t = 0;
    const tick = async () => {
      try {
        const r = await fetch("/api/jobs/" + job.id);
        if (stop) return;
        if (r.status === 404)
          return gone
            ? gone()
            : set({ ...job, status: "failed", error: "Máy chủ không còn tác vụ này." });
        if (!r.ok) throw Error();
        const j = await r.json();
        if (stop) return;
        if (down) message("");
        down = false;
        set(j);
      } catch {
        if (stop) return;
        down = true;
        message(lost);
      }
      if (!stop) t = window.setTimeout(tick, 1500);
    };
    tick();
    return () => {
      stop = true;
      clearTimeout(t);
    };
  }, [job?.id, job?.status]);
}

export function Progress({ job }: { job: Job | null }) {
  if (!job || ended(job)) return null;
  // Without a value the native bar shows "working, length unknown".
  const p = job.progress ?? undefined;
  return (
    <div className="progress">
      <progress aria-label="Tiến trình" max={100} value={p} />
      <span>{p === undefined ? "…" : p + "%"}</span>
    </div>
  );
}

export function Status({ job }: { job: Job | null }) {
  if (!job) return null;
  return (
    <>
      <Progress job={job} />
      <p
        className={"lv-status" + (job.status === "failed" ? " bad" : "")}
        role="status"
      >
        {words[job.status] || job.status}
        {job.seconds ? ` · ${Math.round(job.seconds)} s` : ""}
        {job.status === "failed"
          ? " · " + job.error
          : job.log && !ended(job)
            ? " · " + job.log
            : ""}
      </p>
    </>
  );
}

// ---- Files
/** A preview address for a picked file, released when the file changes. */
export function useURL(f?: File) {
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
/** Saves an object as a JSON file. */
export function download(obj: unknown, name: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([JSON.stringify(obj, null, 2)], { type: "application/json" }),
  );
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

/** A hidden file picker. Picking the same file twice works too. */
export function FileInput({ pick, ...rest }: { pick: (f: File) => void } & ComponentProps<"input">) {
  return (
    <input
      {...rest}
      type="file"
      hidden
      onChange={(e) => {
        const f = e.target.files?.[0];
        e.target.value = "";
        if (f) pick(f);
      }}
    />
  );
}

export function Photo({
  label,
  file,
  pick,
  Icon,
}: {
  label: string;
  file?: File;
  pick: (f: File) => void;
  Icon: LucideIcon;
}) {
  const url = useURL(file);
  return (
    <label className="lv-photo">
      {!url ? (
        <Icon size={30} />
      ) : (
        <img src={url} alt={label + " đã chọn"} />
      )}
      <span>{file?.name || label}</span>
      <FileInput aria-label={label} accept={IMAGES} pick={pick} />
    </label>
  );
}

// ---- Fields
/** A labelled choice. */
export function Pick(p: {
  label: string;
  className?: string;
  value: string | number;
  options: [value: string | number, text: string, disabled?: boolean][];
  onChange: (v: string) => void;
}) {
  return (
    <label className={p.className ?? "widget"}>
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
/** A labelled number. */
export function Numeric(p: {
  label: string;
  name?: string; // for screen readers, when the label alone is not unique
  className?: string;
  min: number;
  max: number;
  value: number;
  onChange: (v: number) => void;
}) {
  return (
    <label className={p.className ?? "widget"}>
      {p.label}
      <input
        aria-label={p.name ?? p.label}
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
/** A prompt box with the length limit of the API. */
export function PromptBox({ label, onChange, ...rest }: {
  label: string;
  onChange: (text: string) => void;
} & Omit<ComponentProps<"textarea">, "onChange">) {
  return (
    <textarea
      {...rest}
      aria-label={label}
      maxLength={PROMPT_MAX}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}

// ---- Menu
export type MenuItem = { icon: ReactNode; text: string; disabled?: boolean; run: () => void };
export type MenuGroup = { name: string; items: MenuItem[] };

/** Right-click menu at a screen point. Arrow keys move, Enter picks, Esc or a press outside closes. */
export function Menu({ x, y, groups, close }: { x: number; y: number; groups: MenuGroup[]; close: () => void }) {
  const box = useRef<HTMLDivElement>(null);
  const buttons = () => [...box.current!.querySelectorAll<HTMLButtonElement>("button:not(:disabled)")];
  useLayoutEffect(() => {
    const el = box.current!, before = document.activeElement as HTMLElement | null;
    // Near an edge the menu moves back inside the window.
    el.style.left = Math.max(8, Math.min(x, window.innerWidth - el.offsetWidth - 8)) + "px";
    el.style.top = Math.max(8, Math.min(y, window.innerHeight - el.offsetHeight - 8)) + "px";
    buttons()[0]?.focus({ preventScroll: true });
    return () => {
      if (!document.activeElement || document.activeElement === document.body) before?.focus({ preventScroll: true });
    };
  }, []);
  useEffect(() => {
    // Capture: the canvas stops these events before they bubble up.
    const outside = (e: Event) => !box.current?.contains(e.target as Node) && close();
    const kinds = ["pointerdown", "wheel", "focusin"];
    kinds.forEach((k) => document.addEventListener(k, outside, true));
    window.addEventListener("resize", close);
    return () => {
      kinds.forEach((k) => document.removeEventListener(k, outside, true));
      window.removeEventListener("resize", close);
    };
  });
  const onKeyDown = (e: KeyboardEvent) => {
    // The canvas has its own shortcuts, such as Delete for the selected card.
    e.stopPropagation();
    if (e.key === "Escape" || e.key === "Tab") {
      e.preventDefault();
      return close();
    }
    const all = buttons(), at = all.indexOf(document.activeElement as HTMLButtonElement);
    const to = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: -1 }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    all.at(to % all.length)?.focus();
  };
  return (
    <div ref={box} className="menu modes" role="menu" onKeyDown={onKeyDown} onContextMenu={(e) => e.preventDefault()}>
      {groups.filter((g) => g.items.length).map((g) => (
        <Fragment key={g.name}>
          <b role="presentation">{g.name}</b>
          {g.items.map((i) => (
            <button
              key={i.text}
              role="menuitem"
              disabled={i.disabled}
              onClick={() => {
                close();
                i.run();
              }}
            >
              {i.icon}
              <span>{i.text}</span>
            </button>
          ))}
        </Fragment>
      ))}
    </div>
  );
}
