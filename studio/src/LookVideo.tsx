"use client";

import { useEffect, useState } from "react";
import { Check, Download, ImagePlus, Play, Shirt, User } from "lucide-react";

// Model photo + garment → Qwen look (approve) → Wan clip. Mirrors notebooks/Fashion-TryOn-Colab-A100.ipynb.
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
const profiles = {
  test: "test · 320 × 480 · 17 khung",
  "3s": "3s · 320 × 480 · 49 khung",
  "3s_HQ": "3s_HQ · 480 × 720 · 49 khung",
};
// A job from before a reload. Its real status comes with the first poll.
export const restored = (id?: string | null): Job | null =>
  id ? { id, status: "restoring" } : null;
export const running = (j: Job | null) =>
  !ended(j) && j!.status !== "restoring";
export const ended = (j: Job | null) =>
  !j || ["done", "failed"].includes(j.status);

export async function post(
  url: string,
  body: FormData,
  id: string = crypto.randomUUID(),
) {
  // One id per click: a resend after a lost response gets the same job back.
  const headers = { "X-Studio": "1", "X-Request-Id": id };
  for (let tries = 3; ; tries--) {
    try {
      const r = await fetch(url, { method: "POST", headers, body });
      const j = await r.json();
      if (!r.ok)
        throw Error(
          typeof j.detail === "string"
            ? j.detail
            : "Kiểm tra lại ảnh và thông số.",
        );
      return j.id as string;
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
          return set({
            ...job,
            status: "failed",
            error: "Máy chủ không còn tác vụ này.",
          });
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

export function Photo({
  label,
  file,
  pick,
  Icon,
}: {
  label: string;
  file?: File;
  pick: (f?: File) => void;
  Icon: typeof User;
}) {
  const [url, setUrl] = useState("");
  useEffect(() => {
    if (!file) return setUrl("");
    const u = URL.createObjectURL(file);
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [file]);
  return (
    <label className="lv-photo">
      {!url ? (
        <Icon size={30} />
      ) : (
        <img src={url} alt={label + " đã chọn"} />
      )}
      <span>{file?.name || label}</span>
      <input
        type="file"
        hidden
        aria-label={label}
        accept="image/jpeg,image/png,image/webp"
        onChange={(e) => {
          pick(e.target.files?.[0]);
          e.target.value = "";
        }}
      />
    </label>
  );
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

const KEY = "fashion.look";
function savedLook(): { look?: string; clip?: string; approved?: boolean } {
  try {
    return JSON.parse(localStorage.getItem(KEY) || "{}");
  } catch {
    return {};
  }
}

export function LookVideo({
  engine,
  review,
  onBusy,
}: {
  engine?: string;
  review?: Job;
  onBusy: (busy: boolean) => void;
}) {
  const [was] = useState(savedLook);
  const [person, setPerson] = useState<File>(),
    [garment, setGarment] = useState<File>();
  const [edit, setEdit] = useState(""),
    [seed, setSeed] = useState(42),
    [steps, setSteps] = useState(30);
  const [motion, setMotion] = useState(""),
    [profile, setProfile] = useState<keyof typeof profiles>("test");
  const [look, setLook] = useState(() => restored(was.look)),
    [approved, approve] = useState(!!was.approved),
    [clip, setClip] = useState(() => restored(was.clip)),
    [msg, message] = useState(""),
    [sendingLook, setSendingLook] = useState(false);
  useEffect(() => {
    if (!review) return;
    setLook(review);
    setClip(null);
    approve(false);
    message("");
  }, [review]);
  usePoll(look, setLook, message);
  usePoll(clip, setClip, message);
  const busy = !ended(look) || !ended(clip);
  const live = running(look) || running(clip);
  useEffect(() => onBusy(live), [live]);
  // The job ids survive a reload, so a paid GPU run is not lost.
  useEffect(() => {
    try {
      localStorage.setItem(
        KEY,
        JSON.stringify({ look: look?.id, clip: clip?.id, approved }),
      );
    } catch {}
  }, [look?.id, clip?.id, approved]);
  // Any change to what the look is made from makes the current look stale.
  const stale = () => {
    setLook(null);
    approve(false);
    setClip(null);
    message("");
  };

  async function makeLook() {
    if (!person || !garment)
      return message("Chọn ảnh người mẫu và ảnh trang phục.");
    // Any changed input clears the look, so one still here had these inputs: the same seed would only repeat it.
    const next = look && look.status !== "failed" ? (seed + 1) % 2147483648 : seed;
    const body = new FormData();
    body.set(
      "settings",
      JSON.stringify({ seed: next, steps, ...(edit.trim() ? { edit } : {}) }),
    );
    body.set("person", person);
    body.set("garment", garment);
    setSendingLook(true);
    message("");
    try {
      setLook({ id: await post("/api/looks", body), status: "queued" });
      setSeed(next);
      setClip(null);
      approve(false);
    } catch (e) {
      message(String(e));
    } finally {
      setSendingLook(false);
    }
  }
  async function makeClip() {
    const body = new FormData();
    body.set(
      "settings",
      JSON.stringify({ seed, profile, ...(motion.trim() ? { motion } : {}) }),
    );
    setClip({ id: "", status: "sending" });
    try {
      setClip({
        id: await post(`/api/looks/${look!.id}/clips`, body),
        status: "queued",
      });
    } catch (e) {
      setClip(null);
      message(String(e));
    }
  }
  const lookDone = look?.status === "done";
  const sim = engine !== "fashion";
  return (
    <div className="lv">
      <section>
        <h2>1 · Ảnh thử đồ</h2>
        <div className="lv-pair">
          <Photo
            label="Ảnh người mẫu"
            file={person}
            Icon={User}
            pick={(f) => (setPerson(f), stale())}
          />
          <Photo
            label="Ảnh trang phục"
            file={garment}
            Icon={Shirt}
            pick={(f) => (setGarment(f), stale())}
          />
        </div>
        <label>
          Prompt thay đồ
          <textarea
            aria-label="Prompt thay đồ"
            rows={5}
            maxLength={1500}
            placeholder="Để trống: dùng prompt mặc định của notebook (giữ mặt, tay, tư thế, nền; thay đúng trang phục ở ảnh 2)."
            value={edit}
            onChange={(e) => (setEdit(e.target.value), stale())}
          />
        </label>
        <div className="lv-row">
          <label>
            Seed
            <input
              aria-label="Seed ảnh"
              type="number"
              min={0}
              max={2147483647}
              value={seed}
              onChange={(e) => (setSeed(Number(e.target.value)), stale())}
            />
          </label>
          <label>
            Bước Qwen
            <select
              value={steps}
              onChange={(e) => (setSteps(+e.target.value), stale())}
            >
              {[20, 30, 40].map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
          </label>
        </div>
        <button className="lv-go" disabled={sendingLook || clip?.status === "sending"} onClick={makeLook}>
          <ImagePlus size={16} />
          Tạo ảnh thử đồ
        </button>
        <Status job={look} />
      </section>

      <section>
        <h2>2 · Duyệt ảnh</h2>
        {lookDone ? (
          <>
            <img
              className="lv-look"
              alt="Ảnh thử đồ"
              src={`/api/jobs/${look!.id}/image`}
            />
            <p className="lv-note">
              {look!.ai
                ? "Qwen-Image-Edit-2511 · BF16"
                : "Mô phỏng CPU · chưa thay đồ, chỉ là ảnh người mẫu"}
              . Kiểm tra mặt, tay, màu, cổ áo, dây vai, đường may và độ dài
              trước khi duyệt.
            </p>
            <button
              className={"lv-go" + (approved ? " on" : "")}
              disabled={busy}
              onClick={() => approve(!approved)}
            >
              <Check size={16} />
              {approved ? "Đã duyệt" : "Duyệt ảnh"}
            </button>
          </>
        ) : (
          <p className="lv-note">Ảnh thử đồ sẽ hiện ở đây.</p>
        )}
      </section>

      <section>
        <h2>3 · Video</h2>
        <label>
          Prompt chuyển động
          <textarea
            aria-label="Prompt chuyển động"
            rows={4}
            maxLength={1500}
            placeholder="Để trống: chuyển động nhẹ, máy quay cố định như notebook."
            value={motion}
            onChange={(e) => setMotion(e.target.value)}
          />
        </label>
        <label>
          Profile
          <select
            value={profile}
            onChange={(e) =>
              setProfile(e.target.value as keyof typeof profiles)
            }
          >
            {Object.entries(profiles).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>
        </label>
        <button
          className="lv-go primary"
          disabled={busy || !lookDone || !approved}
          onClick={makeClip}
        >
          <Play size={16} fill="currentColor" />
          Tạo video
        </button>
        <Status job={clip} />
        {clip?.status === "done" && (
          <>
            <video
              src={`/api/jobs/${clip.id}/video`}
              controls
              loop
              playsInline
            />
            <p className="lv-note">
              {clip.ai
                ? "Wan2.2 I2V A14B"
                : "Mô phỏng CPU · ảnh lặp lại, chưa có chuyển động"}
            </p>
            <a className="lv-go" href={`/api/jobs/${clip.id}/video`} download>
              <Download size={16} />
              Tải MP4
            </a>
          </>
        )}
        {msg && (
          <p className="lv-status bad" role="alert">
            {msg}
          </p>
        )}
        {sim && (
          <p className="lv-note">
            Máy này chạy CPU: kết quả chỉ để kiểm tra luồng. Mở Studio từ
            notebook A100 để chạy model thật.
          </p>
        )}
      </section>
    </div>
  );
}
