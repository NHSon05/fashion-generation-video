import { useEffect, useRef, useState } from "react";

type Props = { source: string; mask: string; start: number; frames: number };

function paint(canvas: HTMLCanvasElement, video: HTMLVideoElement, mask: HTMLVideoElement) {
  if (video.videoWidth !== mask.videoWidth || video.videoHeight !== mask.videoHeight)
    throw Error("Mask và video khác kích thước hiển thị.");
  const scale = Math.min(1, 960 / Math.max(video.videoWidth, video.videoHeight));
  const w = canvas.width = Math.round(video.videoWidth * scale);
  const h = canvas.height = Math.round(video.videoHeight * scale);
  const ctx = canvas.getContext("2d", {willReadFrequently: true})!;
  ctx.drawImage(mask, 0, 0, w, h);
  const pixels = ctx.getImageData(0, 0, w, h);
  const a = pixels.data;
  for (let i=0; i<a.length; i+=4) {
    a[i+3] = Math.round(a[i] * 0.53);
    a[i] = 42;
    a[i+1] = 214;
    a[i+2] = 255;
  }
  ctx.putImageData(pixels, 0, 0);
  ctx.globalCompositeOperation = "destination-over";
  ctx.drawImage(video, 0, 0, w, h);
}

export function MaskReview({source, mask, start, frames}: Props) {
  const a = useRef<HTMLVideoElement>(null), b = useRef<HTMLVideoElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [index, setIndex] = useState(0);
  const [error, setError] = useState("");
  const [ready, setReady] = useState(false);
  const frame = Math.min(index, frames-1);
  useEffect(() => {
    const video = a.current!, matte = b.current!, target = canvas.current!;
    const time = start + (frame + 0.5) / 16;
    let finished = false;
    setReady(false);
    setError("");
    function fail() {
      if (finished) return;
      finished = true;
      setError("Trình duyệt không đọc được clip hoặc mask. Kiểm tra tệp và codec.");
    }
    function update() {
      if (finished) return;
      try {
        for (const media of [video, matte]) {
          if (media.error) return fail();
          if (!media.readyState) return;
          if (time >= media.duration) throw Error("Clip hoặc mask quá ngắn cho khung hình này.");
          if (Math.abs(media.currentTime - time) > 0.005) media.currentTime = time;
        }
        if ([video, matte].some(m => m.seeking || m.readyState < 2)) return;
        paint(target, video, matte);
        target.dataset.frame = String(frame + 1);
        setReady(true);
        finished = true;
      } catch (e) {
        finished = true;
        setError(e instanceof Error ? e.message : "Không đọc được khung hình.");
      }
    }
    const timer = window.setTimeout(fail, 9000);
    const events = ["loadedmetadata", "loadeddata", "seeked", "canplay", "error"];
    for (const media of [video, matte])
      events.forEach(k => media.addEventListener(k, update));
    update();
    return () => {
      clearTimeout(timer);
      for (const media of [video, matte])
        events.forEach(k => media.removeEventListener(k, update));
    };
  }, [source, mask, start, frame]);
  return (
    <section className="review">
      <video hidden muted playsInline preload="auto" ref={a} src={source} />
      <video hidden muted playsInline preload="auto" ref={b} src={mask} />
      <div className="review-image">
        <canvas ref={canvas} aria-label="Vùng thay đồ" hidden={!ready} />
        {!ready && <span role="status">{error || "Đang đọc khung hình…"}</span>}
      </div>
      <div className="review-scroll">
        <span>Khung {frame + 1} / {frames}</span>
        <input type="range" min={0} max={frames-1} value={frame}
          aria-label="Khung hình mask" onChange={e => setIndex(Number(e.target.value))} />
        <span>{(start + frame/16).toFixed(3)} s</span>
      </div>
    </section>
  );
}
