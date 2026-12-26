export const inr = (n) => `₹${Math.round(n).toLocaleString("en-IN")}`;

/** A product tile. `why` is the AI explanation: undefined = not requested, null = loading. */
export default function ShopCard({ product: p, why, onOpen, saving }) {
  return (
    <button
      onClick={() => onOpen(p)}
      className="card group flex flex-col overflow-hidden text-left transition hover:-translate-y-0.5 hover:shadow-lg focus:outline-none focus-visible:ring-2 focus-visible:ring-accent"
    >
      <div className="aspect-[3/4] w-full bg-zinc-100">
        <img src={p.image_url} alt={p.name} loading="lazy" className="h-full w-full object-contain p-3 mix-blend-multiply transition group-hover:scale-[1.03]" />
      </div>
      <div className="flex w-full flex-1 flex-col gap-1 p-3 sm:p-3.5">
        <p className="text-[11px] font-semibold uppercase tracking-wide text-muted">{p.brand}</p>
        <h3 className="line-clamp-2 text-sm font-medium leading-snug text-ink">{p.name}</h3>
        <div className="mt-auto flex flex-wrap items-baseline gap-x-2 pt-1">
          <span className="font-display text-base font-bold">{inr(p.price)}</span>
          {p.mrp > p.price && <span className="text-xs text-subtle line-through">{inr(p.mrp)}</span>}
          {p.mrp > p.price && <span className="text-xs font-semibold text-emerald-400">{Math.round((100 * (p.mrp - p.price)) / p.mrp)}% off</span>}
          {saving > 0 && <span className="text-xs font-semibold text-emerald-400">{inr(saving)} less</span>}
        </div>
        {why === null && <span className="mt-1 h-3 w-4/5 animate-pulse rounded bg-surface2" />}
        {why && <p className="mt-1 line-clamp-3 text-xs leading-relaxed text-muted">{why}</p>}
      </div>
    </button>
  );
}
