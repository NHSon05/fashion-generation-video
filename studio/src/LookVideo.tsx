"use client";

import { useEffect, useState } from "react";
import { Check, Download, ImagePlus, Play, Shirt, User } from "lucide-react";
import {
  Numeric, Photo, Pick, PromptBox, SEED_MAX, Status,
  ended, jobFile, nextSeed, post, restored, running, storage, usePoll, type Job,
} from "./shared";

// Model photo + garment → Qwen look (approve) → Wan clip. Mirrors notebooks/Fashion-TryOn-Colab-A100.ipynb.
const profiles = {
  test: "test · 320 × 480 · 17 khung",
  "3s": "3s · 320 × 480 · 49 khung",
  "3s_HQ": "3s_HQ · 480 × 720 · 49 khung",
};
const KEY = "fashion.look";
function savedLook(): { look?: string; clip?: string; approved?: boolean } {
  try {
    return JSON.parse(storage.get(KEY) || "{}");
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
    storage.set(KEY, JSON.stringify({ look: look?.id, clip: clip?.id, approved }));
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
    const next = look && look.status !== "failed" ? nextSeed(seed) : seed;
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
          <PromptBox
            label="Prompt thay đồ"
            rows={5}
            placeholder="Để trống: dùng prompt mặc định của notebook (giữ mặt, tay, tư thế, nền; thay đúng trang phục ở ảnh 2)."
            value={edit}
            onChange={(v) => (setEdit(v), stale())}
          />
        </label>
        <div className="lv-row">
          <Numeric className="" label="Seed" name="Seed ảnh" min={0} max={SEED_MAX} value={seed}
            onChange={(v) => (setSeed(v), stale())} />
          <Pick className="" label="Bước Qwen" value={steps} options={[20, 30, 40].map((n) => [n, `${n}`])}
            onChange={(v) => (setSteps(+v), stale())} />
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
              src={jobFile(look!.id, "image")}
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
          <PromptBox
            label="Prompt chuyển động"
            rows={4}
            placeholder="Để trống: chuyển động nhẹ, máy quay cố định như notebook."
            value={motion}
            onChange={setMotion}
          />
        </label>
        <Pick className="" label="Profile" value={profile} options={Object.entries(profiles)}
          onChange={(v) => setProfile(v as keyof typeof profiles)} />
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
              src={jobFile(clip.id, "video")}
              controls
              loop
              playsInline
            />
            <p className="lv-note">
              {clip.ai
                ? "Wan2.2 I2V A14B"
                : "Mô phỏng CPU · ảnh lặp lại, chưa có chuyển động"}
            </p>
            <a className="lv-go" href={jobFile(clip.id, "video")} download>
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
