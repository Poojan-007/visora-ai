import { useEffect, useState } from "react";
import { api } from "../../services/api";
import { inr } from "./ShopCard";

function Row({ title, subtitle, items, loading, onOpen, refPrice }) {
  return (
    <section>
      <h3 className="font-display text-sm font-bold">{title}</h3>
      {subtitle && <p className="mb-2 text-xs text-muted">{subtitle}</p>}
      {loading ? (
        <div className="flex gap-3">{[0, 1, 2, 3].map((i) => <div key={i} className="h-40 w-28 shrink-0 animate-pulse rounded-xl bg-surface2" />)}</div>
      ) : items.length ? (
        <div className="-mx-1 flex gap-3 overflow-x-auto px-1 pb-2">
          {items.map((r) => (
            <button key={r.product.id} onClick={() => onOpen(r.product)}
              className="w-28 shrink-0 rounded-xl p-1 text-left ring-1 ring-line/10 transition hover:ring-accent/60">
              <div className="aspect-[3/4] rounded-lg bg-zinc-100">
                <img src={r.product.image_url} alt={r.product.name} className="h-full w-full object-contain p-1.5 mix-blend-multiply" />
              </div>
              <p className="mt-1 line-clamp-2 text-[11px] leading-tight text-ink/90">{r.product.name}</p>
              <p className="text-xs font-bold">
                {inr(r.product.price)}
                {refPrice && r.product.price < refPrice && (
                  <span className="ml-1 font-semibold text-emerald-400">−{inr(refPrice - r.product.price)}</span>
                )}
              </p>
            </button>
          ))}
        </div>
      ) : (
        <p className="text-xs text-subtle">Nothing found right now.</p>
      )}
    </section>
  );
}

export default function ProductModal({ product, onClose, onOpen }) {
  const [similar, setSimilar] = useState([]);
  const [cheaper, setCheaper] = useState([]);
  const [loading, setLoading] = useState(true);
  const [moreText, setMoreText] = useState(false);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setMoreText(false);
    Promise.all([
      api.similar({ productId: product.id, cheaper: false, topK: 8 }).catch(() => ({ results: [] })),
      api.similar({ productId: product.id, cheaper: true, topK: 8 }).catch(() => ({ results: [] })),
    ]).then(([s, c]) => {
      if (!alive) return;
      setSimilar(s.results);
      setCheaper(c.results);
      setLoading(false);
    });
    return () => { alive = false; };
  }, [product.id]);

  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => { document.removeEventListener("keydown", onKey); document.body.style.overflow = ""; };
  }, [onClose]);

  const details = [
    ["Category", product.category], ["Colour", product.colour], ["For", product.gender],
    ["Material", product.material], ["Fit", product.fit], ["Pattern", product.pattern],
    ["Sleeves", product.sleeve], ["Occasion", product.usage], ["Season", product.season],
    ["Sizes", product.sizes?.join(", ")],
  ].filter(([, v]) => v);

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/70 backdrop-blur-sm sm:items-center sm:p-6"
      onClick={onClose} role="dialog" aria-modal="true" aria-label={product.name}>
      <div className="max-h-[92vh] w-full max-w-4xl overflow-y-auto rounded-t-3xl bg-surface sm:rounded-3xl" onClick={(e) => e.stopPropagation()}>
        <div className="sticky top-0 z-10 flex justify-end bg-surface/90 p-3 backdrop-blur">
          <button onClick={onClose} className="rounded-full p-2 text-muted hover:bg-surface2" aria-label="Close">
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2"><path d="M6 6l12 12M18 6L6 18" strokeLinecap="round" /></svg>
          </button>
        </div>
        <div className="grid gap-6 px-5 pb-6 sm:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)] sm:px-8">
          <div className="mx-auto aspect-[3/4] max-h-[42vh] rounded-2xl bg-zinc-100 sm:max-h-none">
            <img src={product.image_url} alt={product.name} className="h-full w-full object-contain p-4 mix-blend-multiply sm:p-6" />
          </div>
          <div className="flex flex-col gap-4">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-accent">{product.brand}</p>
              <h2 className="mt-1 font-display text-xl font-bold leading-tight sm:text-2xl">{product.name}</h2>
              <p className="mt-2 flex items-baseline gap-2">
                <span className="font-display text-2xl font-extrabold">{inr(product.price)}</span>
                {product.mrp > product.price && (
                  <>
                    <span className="text-sm text-subtle line-through">MRP {inr(product.mrp)}</span>
                    <span className="text-sm font-semibold text-emerald-400">{Math.round((100 * (product.mrp - product.price)) / product.mrp)}% off</span>
                  </>
                )}
              </p>
            </div>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-2 rounded-2xl bg-surface2 p-4 text-sm">
              {details.map(([k, v]) => (
                <div key={k}><dt className="text-xs text-muted">{k}</dt><dd className="font-medium">{v}</dd></div>
              ))}
            </dl>
            <div>
              <p className={`text-sm leading-relaxed text-muted ${moreText ? "" : "line-clamp-4"}`}>{product.description}</p>
              {product.description?.length > 260 && (
                <button className="mt-1 text-xs font-semibold text-accent hover:underline" onClick={() => setMoreText((m) => !m)}>
                  {moreText ? "Show less" : "Read more"}
                </button>
              )}
            </div>
          </div>
        </div>
        <div className="space-y-6 border-t border-line/10 px-5 py-6 pb-[max(1.5rem,env(safe-area-inset-bottom))] sm:px-8">
          <Row title="Cheaper alternatives" subtitle={`Looks like this, costs less than ${inr(product.price)}`}
            items={cheaper} loading={loading} onOpen={onOpen} refPrice={product.price} />
          <Row title="Similar styles" items={similar} loading={loading} onOpen={onOpen} />
        </div>
      </div>
    </div>
  );
}
