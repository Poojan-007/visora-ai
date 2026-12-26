import { useEffect, useRef, useState } from "react";

const ACCEPTED = ["image/jpeg", "image/png"];

export default function ImageDropzone({ file, onFile, compact = false }) {
  const inputRef = useRef(null);
  const [dragging, setDragging] = useState(false);
  const [preview, setPreview] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!file) return setPreview(null);
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  function accept(f) {
    if (!f) return;
    if (!ACCEPTED.includes(f.type)) return setError("Please use a JPG or PNG image.");
    if (f.size > 8 * 1024 * 1024) return setError("Image must be under 8 MB.");
    setError("");
    onFile(f);
  }

  return (
    <div>
      <div
        role="button"
        tabIndex={0}
        onClick={() => inputRef.current?.click()}
        onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && inputRef.current?.click()}
        onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => { e.preventDefault(); setDragging(false); accept(e.dataTransfer.files?.[0]); }}
        className={`relative flex cursor-pointer items-center justify-center overflow-hidden rounded-2xl border-2 border-dashed transition
          ${compact ? "h-36" : "h-48"}
          ${dragging ? "border-brand-500 bg-brand-50" : "border-slate-200 bg-slate-50 hover:border-brand-200 hover:bg-brand-50/40"}`}
      >
        {preview ? (
          <>
            <img src={preview} alt="Uploaded query" className="h-full w-full object-contain p-2" />
            <button
              type="button"
              onClick={(e) => { e.stopPropagation(); onFile(null); }}
              className="absolute right-2 top-2 rounded-full bg-white/90 px-2 py-0.5 text-xs font-semibold text-slate-600 shadow hover:bg-white"
              aria-label="Remove image"
            >
              ✕ Remove
            </button>
          </>
        ) : (
          <div className="px-4 text-center">
            <div className="mx-auto mb-2 flex h-10 w-10 items-center justify-center rounded-full bg-white shadow-sm ring-1 ring-slate-200">
              <svg viewBox="0 0 24 24" className="h-5 w-5 text-brand-600" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M4 16l4.6-4.6a2 2 0 012.8 0L16 16m-2-2l1.6-1.6a2 2 0 012.8 0L20 14M14 8h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </div>
            <p className="text-sm font-semibold text-slate-700">Drop a product photo</p>
            <p className="text-xs text-slate-500">or click to browse · JPG / PNG · max 8 MB</p>
          </div>
        )}
        <input
          ref={inputRef}
          type="file"
          accept="image/jpeg,image/png"
          className="hidden"
          onChange={(e) => { accept(e.target.files?.[0]); e.target.value = ""; }}
        />
      </div>
      {error && <p className="mt-1.5 text-xs font-medium text-rose-600">{error}</p>}
    </div>
  );
}
