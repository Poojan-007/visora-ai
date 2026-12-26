import { useState } from "react";
import { api } from "../../services/api";
import ImageDropzone from "../../components/ImageDropzone";
import { EMPTY_FILTERS } from "../../components/FilterPanel";
import Spinner, { ErrorBox } from "../../components/Spinner";

const TITLES = {
  direct: ["Approach 1 · Direct image-text retrieval", "CLIP vectors compared with product image vectors"],
  caption: ["Approach 2 · Generated-caption retrieval", "Gemini caption → BGE text vector vs product descriptions"],
};

function Column({ approach, data, overlap }) {
  const [title, sub] = TITLES[approach];
  return (
    <section className="card p-4">
      <h3 className="font-display text-base font-bold">{title}</h3>
      <p className="mb-3 text-xs text-slate-500">{sub}</p>
      <div className="mb-3 flex flex-wrap gap-2 text-xs">
        <span className="chip">{(data.latency_ms.total_ms / 1000).toFixed(2)}s total</span>
        {data.latency_ms.caption_ms && <span className="chip">caption {(data.latency_ms.caption_ms / 1000).toFixed(1)}s</span>}
        <span className="chip">{data.results.length} results</span>
      </div>
      {data.caption && <p className="mb-3 rounded-lg bg-slate-50 p-2 text-xs text-slate-600">“{data.caption}”</p>}
      <ol className="space-y-2">
        {data.results.map((r) => (
          <li key={r.product.id} className={`flex items-center gap-3 rounded-xl p-2 ring-1 ${overlap.has(r.product.id) ? "bg-teal-50/60 ring-teal-100" : "ring-slate-100"}`}>
            <span className="w-5 text-center text-xs font-bold text-slate-400">{r.rank}</span>
            <img src={r.product.image_url} alt="" className="h-14 w-11 rounded-md bg-slate-50 object-contain" />
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium">{r.product.name}</p>
              <p className="text-xs text-slate-500">{r.product.colour} · {r.product.category} · ₹{Math.round(r.product.price).toLocaleString("en-IN")}</p>
            </div>
            <span className="text-xs font-semibold tabular-nums text-slate-600">{r.similarity.toFixed(3)}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}

export default function ComparePage() {
  const [image, setImage] = useState(null);
  const [text, setText] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [data, setData] = useState(null);

  async function compare() {
    if (!image && !text.trim()) return setError("Upload an image and/or type a description.");
    setLoading(true);
    setError("");
    try {
      setData(await api.compare({ image, text: text.trim(), filters: EMPTY_FILTERS, imageWeight: 0.6 }));
    } catch (e) {
      setError(e.message);
      setData(null);
    } finally {
      setLoading(false);
    }
  }

  const overlap = data
    ? new Set(data.direct.results.map((r) => r.product.id).filter((id) => data.caption.results.some((r) => r.product.id === id)))
    : new Set();

  return (
    <div className="space-y-6">
      <section className="card grid gap-5 p-5 md:grid-cols-[220px_1fr]">
        <ImageDropzone file={image} onFile={setImage} compact />
        <div className="flex flex-col gap-3">
          <div>
            <h2 className="font-display text-lg font-bold">Compare both search approaches</h2>
            <p className="text-sm text-slate-500">
              The same query runs through both pipelines. Products found by both are highlighted in teal.
            </p>
          </div>
          <input className="input" placeholder="Optional text, e.g. “navy blue casual shirt”" value={text}
            onChange={(e) => setText(e.target.value)} onKeyDown={(e) => e.key === "Enter" && compare()} />
          <button className="btn-primary self-start" onClick={compare} disabled={loading}>
            {loading ? "Running both…" : "Run comparison"}
          </button>
        </div>
      </section>
      <ErrorBox message={error} />
      {loading && <Spinner label="Running both approaches…" />}
      {data && !loading && (
        <>
          <p className="text-sm text-slate-600">
            <span className="font-semibold">{overlap.size}</span> of the top {data.direct.results.length} products are shared by both approaches.
          </p>
          <div className="grid gap-6 lg:grid-cols-2">
            <Column approach="direct" data={data.direct} overlap={overlap} />
            <Column approach="caption" data={data.caption} overlap={overlap} />
          </div>
        </>
      )}
    </div>
  );
}
