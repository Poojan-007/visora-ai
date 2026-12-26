import { useCallback, useEffect, useRef, useState } from "react";

const MAX_SIDE = 1280;

/** Viewfinder box in on-screen pixels: portrait-shaped (clothes are taller than wide),
 *  as large as fits: at most 80% of the width and 72% of the height. */
export function boxFor(cw, ch) {
  const h = ch * 0.72;
  const w = Math.min(cw * 0.8, h * 0.8);
  return { w, h: Math.min(h, w * 1.35) };
}

/**
 * Google-Lens-style live camera: point at a product, tap the shutter, search.
 * Needs a secure context (HTTPS or localhost). Where live camera isn't
 * available, it offers the phone's native camera via <input capture>.
 */
export default function CameraScanner({ onCapture, onClose }) {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const fallbackRef = useRef(null);
  const [facing, setFacing] = useState("environment");
  const [canFlip, setCanFlip] = useState(false);
  const [status, setStatus] = useState("starting"); // starting | live | unsupported | denied | error
  const [flash, setFlash] = useState(false);
  const [box, setBox] = useState({ w: 0, h: 0 });
  const stageRef = useRef(null);

  // keep the guide box sized to the visible camera area
  useEffect(() => {
    const el = stageRef.current;
    if (!el) return;
    const update = () => setBox(boxFor(el.clientWidth, el.clientHeight));
    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const stop = () => {
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
  };

  const start = useCallback(async (mode) => {
    stop();
    if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
      setStatus("unsupported");
      return;
    }
    setStatus("starting");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: mode }, width: { ideal: 1920 }, height: { ideal: 1080 } },
        audio: false,
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play().catch(() => {});
      }
      const cams = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === "videoinput");
      setCanFlip(cams.length > 1);
      setStatus("live");
    } catch (e) {
      setStatus(e?.name === "NotAllowedError" || e?.name === "SecurityError" ? "denied" : "error");
    }
  }, []);

  useEffect(() => {
    start(facing);
    return stop;
  }, [facing, start]);

  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => { document.removeEventListener("keydown", onKey); document.body.style.overflow = ""; };
  }, [onClose]);

  function capture() {
    const video = videoRef.current;
    if (!video || !video.videoWidth) return;
    // The video is shown with object-cover, so map the on-screen guide box back to video pixels.
    const vw = video.videoWidth, vh = video.videoHeight;
    const cw = video.clientWidth, ch = video.clientHeight;
    const scale = Math.max(cw / vw, ch / vh);
    const shownW = cw / scale, shownH = ch / scale; // visible region in video pixels
    const offX = (vw - shownW) / 2, offY = (vh - shownH) / 2;
    const b = boxFor(cw, ch); // guide box in screen px -> video px
    const sw = b.w / scale, sh = b.h / scale;
    const sx = offX + (shownW - sw) / 2, sy = offY + (shownH - sh) / 2;

    const k = Math.min(1, MAX_SIDE / Math.max(sw, sh));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(sw * k);
    canvas.height = Math.round(sh * k);
    const ctx = canvas.getContext("2d");
    if (facing === "user") { ctx.translate(canvas.width, 0); ctx.scale(-1, 1); } // un-mirror selfie view
    ctx.drawImage(video, sx, sy, sw, sh, 0, 0, canvas.width, canvas.height);

    setFlash(true);
    setTimeout(() => setFlash(false), 180);
    canvas.toBlob((blob) => {
      if (!blob) return;
      stop();
      onCapture(new File([blob], `scan-${Date.now()}.jpg`, { type: "image/jpeg" }));
    }, "image/jpeg", 0.9);
  }

  const message = {
    unsupported: window.isSecureContext
      ? "Live camera isn't supported in this browser."
      : "Live camera needs a secure (https) connection.",
    denied: "Camera permission was blocked. Allow camera access in your browser settings, or use your camera app instead.",
    error: "We couldn't start the camera.",
  }[status];

  return (
    <div className="fixed inset-0 z-[60] flex flex-col bg-black text-white" role="dialog" aria-modal="true" aria-label="Scan with camera">
      {/* top bar */}
      <div className="relative z-10 flex items-center justify-between p-4 pt-[max(1rem,env(safe-area-inset-top))]">
        <button onClick={onClose} className="flex h-11 w-11 items-center justify-center rounded-full bg-white/10 backdrop-blur hover:bg-white/20" aria-label="Close camera">
          <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2"><path d="M6 6l12 12M18 6L6 18" strokeLinecap="round" /></svg>
        </button>
        <p className="text-sm font-medium text-white/80">Point at a product</p>
        <span className="h-11 w-11" />
      </div>

      {/* viewfinder */}
      <div ref={stageRef} className="relative flex-1 overflow-hidden">
        <video
          ref={videoRef}
          playsInline
          muted
          className={`absolute inset-0 h-full w-full object-cover ${facing === "user" ? "-scale-x-100" : ""}`}
        />
        {status === "live" && (
          <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
            <div className="relative" style={{ width: box.w, height: box.h }}>
              {/* dim outside the box */}
              <div className="absolute inset-0 rounded-3xl shadow-[0_0_0_200vmax_rgba(0,0,0,0.45)]" />
              {/* corner guides */}
              {["left-0 top-0 border-l-4 border-t-4 rounded-tl-3xl", "right-0 top-0 border-r-4 border-t-4 rounded-tr-3xl",
                "left-0 bottom-0 border-l-4 border-b-4 rounded-bl-3xl", "right-0 bottom-0 border-r-4 border-b-4 rounded-br-3xl"].map((c) => (
                <span key={c} className={`absolute h-10 w-10 border-white ${c}`} />
              ))}
              {/* scanning line in the logo's violet */}
              <span className="absolute inset-x-6 top-1/2 h-0.5 animate-pulse rounded-full bg-accent/80 shadow-[0_0_12px_rgba(139,92,246,0.9)]" />
            </div>
          </div>
        )}
        {status === "starting" && (
          <div className="absolute inset-0 flex items-center justify-center">
            <span className="h-8 w-8 animate-spin rounded-full border-2 border-white/30 border-t-white" />
          </div>
        )}
        {message && (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-4 p-8 text-center">
            <p className="max-w-xs text-sm text-white/80">{message}</p>
            <button className="rounded-xl bg-white px-5 py-3 text-sm font-semibold text-black" onClick={() => fallbackRef.current?.click()}>
              Open camera app
            </button>
          </div>
        )}
        {flash && <div className="absolute inset-0 bg-white/70" />}
      </div>

      {/* controls */}
      <div className="relative z-10 flex items-center justify-around px-8 pb-[max(1.5rem,env(safe-area-inset-bottom))] pt-5">
        <span className="h-12 w-12" />
        <button
          onClick={capture}
          disabled={status !== "live"}
          className="flex h-[74px] w-[74px] items-center justify-center rounded-full border-4 border-white/90 transition active:scale-95 disabled:opacity-40"
          aria-label="Take photo and search"
        >
          <span className="h-[58px] w-[58px] rounded-full bg-white" />
        </button>
        {canFlip ? (
          <button
            onClick={() => setFacing((f) => (f === "environment" ? "user" : "environment"))}
            className="flex h-12 w-12 items-center justify-center rounded-full bg-white/10 backdrop-blur hover:bg-white/20"
            aria-label="Switch camera"
          >
            <svg viewBox="0 0 24 24" className="h-6 w-6" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M4 7h3l2-2h6l2 2h3v12H4z" strokeLinejoin="round" /><path d="M9 13a3 3 0 015-2.2M15 13a3 3 0 01-5 2.2" strokeLinecap="round" />
            </svg>
          </button>
        ) : <span className="h-12 w-12" />}
      </div>

      {/* fallback: native camera app */}
      <input
        ref={fallbackRef}
        type="file"
        accept="image/jpeg,image/png"
        capture="environment"
        className="hidden"
        onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) { stop(); onCapture(f); } }}
      />
    </div>
  );
}
