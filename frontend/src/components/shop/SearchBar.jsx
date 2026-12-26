import { useEffect, useRef, useState } from "react";
import useMedia from "../../services/useMedia";
import CameraScanner from "./CameraScanner";

const ACCEPTED = ["image/jpeg", "image/png"];

/** One bar for everything: type, scan with the camera, upload a photo (or drag & drop), or combine. */
export default function SearchBar({ initialText = "", initialImage = null, onSearch, busy }) {
  const [text, setText] = useState(initialText);
  const [image, setImage] = useState(initialImage);
  const [preview, setPreview] = useState(null);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState("");
  const fileRef = useRef(null);
  const [scanning, setScanning] = useState(false);
  const phone = useMedia("(max-width: 639px)");
  const tiny = useMedia("(max-width: 359px)");

  useEffect(() => setText(initialText), [initialText]);
  useEffect(() => setImage(initialImage), [initialImage]);
  useEffect(() => {
    if (!image) return setPreview(null);
    const url = URL.createObjectURL(image);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [image]);

  function attach(file) {
    if (!file) return;
    if (!ACCEPTED.includes(file.type)) return setError("Please choose a JPG or PNG photo.");
    if (file.size > 8 * 1024 * 1024) return setError("That photo is over 8 MB.");
    setError("");
    setImage(file);
    if (!text.trim()) onSearch({ text: "", image: file }); // photo alone is a complete search
  }

  function submit(e) {
    e?.preventDefault();
    if (!text.trim() && !image) return setError("Type what you're looking for or add a photo.");
    setError("");
    onSearch({ text: text.trim(), image });
  }

  return (
    <form onSubmit={submit} className="w-full">
      <div
        onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => { e.preventDefault(); setDragging(false); attach(e.dataTransfer.files?.[0]); }}
        className={`flex items-center gap-2 rounded-2xl bg-surface p-1.5 pl-2 shadow-card ring-1 transition
          ${dragging ? "ring-2 ring-accent" : "ring-line/15 focus-within:ring-2 focus-within:ring-accent"}`}
      >
        {preview ? (
          <div className="relative shrink-0">
            <img src={preview} alt="Your photo" className="h-11 w-11 rounded-xl bg-zinc-100 object-cover ring-1 ring-line/15" />
            <button
              type="button"
              onClick={() => setImage(null)}
              className="absolute -right-1.5 -top-1.5 flex h-5 w-5 items-center justify-center rounded-full bg-ink text-[10px] text-canvas"
              aria-label="Remove photo"
            >
              ✕
            </button>
          </div>
        ) : (
          <svg viewBox="0 0 24 24" className="ml-2 hidden h-5 w-5 shrink-0 text-subtle sm:block" fill="none" stroke="currentColor" strokeWidth="2">
            <circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" strokeLinecap="round" />
          </svg>
        )}
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder={
            image
              ? phone ? "Add details (optional)" : "Add details, e.g. “in black” or “under ₹1,500”"
              : tiny ? "Search…" : phone ? "Search or scan" : "Search for “white sneakers under ₹2,000”, or scan a product"
          }
          enterKeyHint="search"
          className="min-w-0 flex-1 bg-transparent px-1.5 py-2.5 text-base placeholder:text-subtle focus:outline-none sm:px-2 sm:text-[15px]"
          aria-label="Search products"
        />
        <button
          type="button"
          onClick={() => setScanning(true)}
          className="flex h-11 shrink-0 items-center gap-1.5 rounded-xl px-2 text-sm font-semibold text-muted hover:bg-surface2 hover:text-ink sm:px-3"
          title="Scan with your camera"
          aria-label="Scan with your camera"
        >
          {/* Lens-style scan icon: camera inside corner brackets */}
          <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
            <path d="M4 8V6a2 2 0 012-2h2M16 4h2a2 2 0 012 2v2M20 16v2a2 2 0 01-2 2h-2M8 20H6a2 2 0 01-2-2v-2" />
            <circle cx="12" cy="12" r="3.2" />
          </svg>
          <span className="hidden md:inline">Scan</span>
        </button>
        <button
          type="button"
          onClick={() => fileRef.current?.click()}
          className="flex h-11 shrink-0 items-center gap-1.5 rounded-xl px-2 text-sm font-semibold text-muted hover:bg-surface2 hover:text-ink sm:px-3"
          title="Upload a photo"
          aria-label="Upload a photo"
        >
          <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round">
            <rect x="3" y="4" width="18" height="16" rx="2" /><circle cx="9" cy="10" r="1.8" /><path d="M21 16l-5-5-9 9" />
          </svg>
          <span className="hidden md:inline">Upload</span>
        </button>
        <button type="submit" className="btn-primary h-11 shrink-0 rounded-xl px-4 sm:px-5" disabled={busy} aria-label="Search">
          <svg viewBox="0 0 24 24" className="h-5 w-5 sm:hidden" fill="none" stroke="currentColor" strokeWidth="2.2">
            <circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" strokeLinecap="round" />
          </svg>
          <span className="hidden sm:inline">{busy ? "…" : "Search"}</span>
        </button>
        <input
          ref={fileRef}
          type="file"
          accept="image/jpeg,image/png"
          className="hidden"
          onChange={(e) => { attach(e.target.files?.[0]); e.target.value = ""; }}
        />
      </div>
      {error && <p className="mt-2 px-2 text-xs font-medium text-rose-400">{error}</p>}
      {scanning && (
        <CameraScanner
          onClose={() => setScanning(false)}
          onCapture={(file) => {
            // Like Lens: a scan searches straight away (combined with any text already typed).
            setScanning(false);
            setError("");
            setImage(file);
            onSearch({ text: text.trim(), image: file });
          }}
        />
      )}
    </form>
  );
}
