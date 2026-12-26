// Visora AI mark: a silver "V" whose right arm leads into a magnifier
// (white ring, violet handle) — recreated as SVG from the brand logo.
export function LogoMark({ className = "h-9 w-9" }) {
  return (
    <svg viewBox="0 0 120 100" className={className} aria-hidden="true">
      <defs>
        <linearGradient id="vx-left" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#ffffff" />
          <stop offset="0.55" stopColor="#e4e4e7" />
          <stop offset="1" stopColor="#8f8f9b" />
        </linearGradient>
        <linearGradient id="vx-right" x1="0" y1="1" x2="1" y2="0">
          <stop offset="0" stopColor="#5f5f6b" />
          <stop offset="1" stopColor="#c9c9d1" />
        </linearGradient>
      </defs>
      {/* left ribbon of the V */}
      <path d="M6 12 L30 12 L55 74 L46 94 Z" fill="url(#vx-left)" />
      {/* right arm of the V, rising toward the lens */}
      <path d="M46 94 L55 74 L67 44 L75 49 L56 94 Z" fill="url(#vx-right)" />
      {/* magnifier */}
      <circle cx="87" cy="33" r="17" fill="none" stroke="#ffffff" strokeWidth="7" />
      <path d="M99.5 45.5 L113 59" stroke="#8b5cf6" strokeWidth="8.5" strokeLinecap="round" />
    </svg>
  );
}

export default function Logo({ compact = false }) {
  return (
    <span className="flex items-center gap-2.5">
      <LogoMark className="h-10 w-12" />
      {!compact && (
        <span className="leading-none">
          <span className="block font-display text-lg font-bold tracking-tight text-ink">Visora AI</span>
          <span className="mt-0.5 block text-[11px] text-muted">See it. Search it. Find it.</span>
        </span>
      )}
    </span>
  );
}
