// Shows what the AI understood: parsed query (Module 1), caption, filters, latency.

const LABELS = { min_price: "Min ₹", max_price: "Max ₹" };

export default function SearchMeta({ response }) {
  if (!response) return null;
  const { parsed_query: pq, caption, applied_filters: f, latency_ms: lat, notes, approach } = response;
  const filters = Object.entries(f || {}).filter(([, v]) => v !== null && v !== "");
  const understood = pq
    ? Object.entries(pq).filter(([k, v]) => v && !["search_text", "wants_cheaper"].includes(k))
    : [];

  return (
    <div className="card space-y-3 p-4 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <span className="rounded-md bg-slate-900 px-2 py-0.5 text-xs font-semibold text-white">
          {approach === "direct" ? "Approach 1 · Direct CLIP" : "Approach 2 · Caption-based"}
        </span>
        {lat?.total_ms != null && (
          <span className="text-xs text-slate-500" title={JSON.stringify(lat)}>
            {(lat.total_ms / 1000).toFixed(2)}s total
            {lat.parse_ms ? ` · LLM parse ${(lat.parse_ms / 1000).toFixed(1)}s` : ""}
            {lat.caption_ms ? ` · caption ${(lat.caption_ms / 1000).toFixed(1)}s` : ""}
            {lat.search_ms != null ? ` · vector search ${lat.search_ms.toFixed(0)}ms` : ""}
          </span>
        )}
      </div>

      {caption && (
        <p className="text-slate-700">
          <span className="font-semibold text-slate-900">Gemini sees: </span>“{caption}”
        </p>
      )}

      {pq && (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-xs font-semibold text-slate-500">LLM understood:</span>
          {pq.search_text && <span className="chip">“{pq.search_text}”</span>}
          {understood.map(([k, v]) => (
            <span key={k} className="chip">{k}: {String(v)}</span>
          ))}
          {pq.wants_cheaper && <span className="chip">wants cheaper</span>}
        </div>
      )}

      {filters.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-xs font-semibold text-slate-500">Filters applied:</span>
          {filters.map(([k, v]) => (
            <span key={k} className="inline-flex rounded-full bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-700">
              {LABELS[k] || k}{LABELS[k] ? "" : ":"} {String(v)}
            </span>
          ))}
        </div>
      )}

      {notes?.map((n) => (
        <p key={n} className="rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800 ring-1 ring-amber-100">{n}</p>
      ))}
    </div>
  );
}
