"use client";

import React, { useEffect, useState } from "react";
import { Clapperboard, Download, Play, Shirt, X } from "lucide-react";
import {
  Photo,
  Status,
  ended,
  post,
  restored,
  running,
  usePoll,
} from "./LookVideo";

// Model video + garments → the same video in the new clothes (WearAct on the A100 engine).
const parts = {
  top: "Áo",
  bottom: "Quần hoặc chân váy",
  outfit: "Cả bộ hoặc váy liền",
};
type Part = keyof typeof parts;

const KEY = "fashion.swap";
function savedJob() {
  try {
    return restored(localStorage.getItem(KEY));
  } catch {
    return null;
  }
}

export function SwapVideo({
  engine,
  onBusy,
}: {
  engine?: string;
  onBusy: (busy: boolean) => void;
}) {
  const [video, setVideo] = useState<File>(),
    [garments, setGarments] = useState<Partial<Record<Part, File>>>({}),
    [note, setNote] = useState(""),
    [seconds, setSeconds] = useState(5),
    [seed, setSeed] = useState(42);
  // The job id survives a reload, so a paid GPU run is not lost.
  const [job, setJob] = useState(savedJob),
    [msg, message] = useState("");
  usePoll(job, setJob, message);
  const busy = !ended(job);
  const live = running(job);
  useEffect(() => onBusy(live), [live]);

  function pick(part: Part, f?: File) {
    if (!f) return;
    // A full outfit replaces the separate top and bottom, and the other way round.
    setGarments((old) =>
      part === "outfit"
        ? { outfit: f }
        : { ...old, outfit: undefined, [part]: f },
    );
  }

  async function run() {
    const picked = Object.entries(garments).filter(([, f]) => f);
    if (!video || !picked.length)
      return message("Chọn video người mẫu và ít nhất 1 ảnh trang phục.");
    const body = new FormData();
    body.set("settings", JSON.stringify({ note, seconds, seed }));
    body.set("video", video);
    for (const [part, f] of picked) body.set(part, f!);
    message("");
    setJob({ id: "", status: "sending" });
    try {
      const id = await post("/api/swaps", body);
      try {
        localStorage.setItem(KEY, id);
      } catch {}
      setJob({ id, status: "queued" });
    } catch (e) {
      setJob(null);
      message(String(e));
    }
  }

  return (
    <div className="lv">
      <section>
        <h2>1 · Video người mẫu</h2>
        <Photo
          video
          label="Video người mẫu"
          file={video}
          Icon={Clapperboard}
          pick={(f) => f && setVideo(f)}
        />
        <p className="lv-note">
          MP4 hoặc MOV, tối đa 100 MiB. Tốt nhất là 1 người, thấy rõ trang phục.
          Khung hình được cắt nhẹ về cỡ 480p gần nhất.
        </p>
      </section>

      <section>
        <h2>2 · Áo quần mới</h2>
        <div className="lv-pair">
          {(Object.keys(parts) as Part[]).map((part) => (
            <div key={part} className="lv-slot">
              <Photo
                label={parts[part]}
                file={garments[part]}
                Icon={Shirt}
                pick={(f) => pick(part, f)}
              />
              {garments[part] && (
                <button
                  className="lv-go"
                  aria-label={"Bỏ ảnh " + parts[part]}
                  onClick={() =>
                    setGarments({ ...garments, [part]: undefined })
                  }
                >
                  <X size={14} />
                  Bỏ ảnh
                </button>
              )}
            </div>
          ))}
        </div>
        <label>
          Mô tả trang phục (không bắt buộc)
          <textarea
            aria-label="Mô tả trang phục"
            rows={3}
            maxLength={600}
            placeholder="Nên viết tiếng Anh, ví dụ: pink tweed collarless jacket with gold buttons"
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
        </label>
        <div className="lv-row">
          <label>
            Lấy từ đầu video
            <select
              aria-label="Thời lượng"
              value={seconds}
              onChange={(e) => setSeconds(+e.target.value)}
            >
              {[3, 5, 10, 15].map((n) => (
                <option key={n} value={n}>
                  {n} giây
                </option>
              ))}
            </select>
          </label>
          <label>
            Seed
            <input
              aria-label="Seed thay đồ"
              type="number"
              min={0}
              max={2147483647}
              value={seed}
              onChange={(e) => setSeed(Number(e.target.value))}
            />
          </label>
        </div>
      </section>

      <section>
        <h2>3 · Kết quả</h2>
        <button
          className="lv-go primary"
          disabled={busy || engine === "comfy"}
          onClick={run}
        >
          <Play size={16} fill="currentColor" />
          Thay đồ
        </button>
        <Status job={job} />
        {job?.status === "done" && (
          <>
            <video
              src={`/api/jobs/${job.id}/video`}
              controls
              loop
              playsInline
            />
            <p className="lv-note">
              {job.ai
                ? "WearAct-480p"
                : "Mô phỏng CPU · chưa thay đồ, chỉ là video gốc"}
            </p>
            <a className="lv-go" href={`/api/jobs/${job.id}/video`} download>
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
        {engine === "comfy" && (
          <p className="lv-note">
            Máy này chạy VACE. Dùng tab VACE để thay đồ.
          </p>
        )}
        <p className="lv-note">
          Model WearAct có giấy phép CC BY-NC-ND 4.0: không dùng kết quả cho mục
          đích thương mại.
        </p>
      </section>
    </div>
  );
}
