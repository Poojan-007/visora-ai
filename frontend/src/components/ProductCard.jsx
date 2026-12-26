const inr = (n) => `₹${Math.round(n).toLocaleString("en-IN")}`;

export default function ProductCard({ result, onSimilar, referencePrice }) {
  const { product: p, similarity, rank, explanation } = result;
  const saving = referencePrice ? referencePrice - p.price : 0;

  return (
    <article className="card group flex flex-col overflow-hidden transition hover:-translate-y-0.5 hover:shadow-lg">
      <div className="relative aspect-[3/4] bg-gradient-to-b from-slate-50 to-slate-100">
        <img src={p.image_url} alt={p.name} loading="lazy" className="h-full w-full object-contain p-3 mix-blend-multiply" />
        <span className="absolute left-2 top-2 rounded-full bg-white/90 px-2 py-0.5 text-[11px] font-bold text-slate-600 shadow-sm">
          #{rank}
        </span>
        <span
          className="absolute right-2 top-2 rounded-full bg-slate-900/80 px-2 py-0.5 text-[11px] font-semibold text-white"
          title="Cosine similarity between the query and this product (higher = closer)"
        >
          {(similarity * 100).toFixed(1)}% match
        </span>
      </div>
      <div className="flex flex-1 flex-col gap-1.5 p-3.5">
        <p className="text-[11px] font-semibold uppercase tracking-wide text-brand-600">{p.brand}</p>
        <h3 className="line-clamp-2 text-sm font-medium leading-snug text-slate-800" title={p.name}>{p.name}</h3>
        <p className="text-xs text-slate-500">
          {[p.category, p.colour, p.gender].filter(Boolean).join(" · ")}
        </p>
        <div className="mt-auto flex items-end justify-between pt-1">
          <div>
            <span className="font-display text-lg font-bold">{inr(p.price)}</span>
            {saving > 0 && <span className="ml-1.5 text-xs font-semibold text-teal-600">save {inr(saving)}</span>}
          </div>
          {onSimilar && (
            <button
              onClick={() => onSimilar(p)}
              className="rounded-lg px-2 py-1 text-[11px] font-semibold text-brand-700 ring-1 ring-brand-100 hover:bg-brand-50"
              title="Find visually similar products that cost less"
            >
              Similar, cheaper
            </button>
          )}
        </div>
        {explanation && (
          <p className="mt-1 rounded-lg bg-brand-50/70 p-2 text-xs leading-relaxed text-slate-700">
            <span className="font-semibold text-brand-700">Why: </span>{explanation}
          </p>
        )}
      </div>
    </article>
  );
}
