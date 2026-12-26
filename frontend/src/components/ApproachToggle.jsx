const OPTIONS = [
  { value: "direct", title: "Direct CLIP", desc: "Image & text vectors vs product photos" },
  { value: "caption", title: "Caption-based", desc: "Gemini caption → text vs descriptions" },
];

export default function ApproachToggle({ value, onChange }) {
  return (
    <div className="grid grid-cols-2 gap-2" role="radiogroup" aria-label="Search approach">
      {OPTIONS.map((o) => (
        <button
          key={o.value}
          role="radio"
          aria-checked={value === o.value}
          onClick={() => onChange(o.value)}
          className={`rounded-xl px-3 py-2 text-left ring-1 transition ${
            value === o.value ? "bg-brand-600 text-white ring-brand-600" : "bg-white text-slate-700 ring-slate-200 hover:bg-slate-50"
          }`}
        >
          <span className="block text-sm font-semibold">{o.title}</span>
          <span className={`block text-[11px] ${value === o.value ? "text-brand-100" : "text-slate-500"}`}>{o.desc}</span>
        </button>
      ))}
    </div>
  );
}
