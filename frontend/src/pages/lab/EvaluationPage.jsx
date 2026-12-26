import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../../services/api";
import Spinner, { ErrorBox } from "../../components/Spinner";

const pct = (v) => (v == null ? "n/a" : `${(v * 100).toFixed(1)}%`);
const COLORS = { direct: "bg-brand-600", caption: "bg-teal-500" };
const NAMES = { direct: "Direct CLIP", caption: "Caption-based" };

function Bars({ summary }) {
  const types = [...new Set(summary.map((s) => s.type))];
  return (
    <div className="card p-5">
      <h3 className="mb-1 font-display text-base font-bold">Mean Recall@10</h3>
      <p className="mb-5 text-xs text-slate-500">Same queries and labels for both approaches. Higher is better.</p>
      <div className="space-y-5">
        {types.map((t) => (
          <div key={t}>
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">{t} queries</p>
            {summary.filter((s) => s.type === t).map((s) => (
              <div key={s.approach} className="mb-2 flex items-center gap-3">
                <span className="w-28 shrink-0 text-sm text-slate-600">{NAMES[s.approach]}</span>
                <div className="h-7 flex-1 overflow-hidden rounded-lg bg-slate-100">
                  <div className={`h-full ${COLORS[s.approach]} transition-all`} style={{ width: `${(s.mean_recall_at_10 || 0) * 100}%` }} />
                </div>
                <span className="w-16 text-right text-sm font-bold tabular-nums">{pct(s.mean_recall_at_10)}</span>
              </div>
            ))}
          </div>
        ))}
      </div>
      <div className="mt-4 flex gap-4 text-xs text-slate-500">
        {Object.entries(NAMES).map(([k, n]) => (
          <span key={k} className="flex items-center gap-1.5"><span className={`h-2.5 w-2.5 rounded-sm ${COLORS[k]}`} />{n}</span>
        ))}
      </div>
    </div>
  );
}

function SummaryTable({ summary }) {
  return (
    <div className="card overflow-x-auto p-5">
      <h3 className="mb-3 font-display text-base font-bold">Summary</h3>
      <table className="w-full text-sm">
        <thead className="text-left text-xs uppercase tracking-wide text-slate-500">
          <tr><th className="py-2">Approach</th><th>Queries</th><th>Valid</th><th>Recall@10</th><th>Hit@10</th><th>MRR</th><th>Latency</th></tr>
        </thead>
        <tbody className="divide-y divide-slate-100 tabular-nums">
          {summary.map((s) => (
            <tr key={s.approach + s.type}>
              <td className="py-2 font-medium">{NAMES[s.approach]} · {s.type}</td>
              <td>{s.num_queries}</td><td>{s.num_valid}</td>
              <td className="font-bold">{pct(s.mean_recall_at_10)}</td>
              <td>{pct(s.mean_hit_at_10)}</td><td>{s.mrr?.toFixed(3) ?? "n/a"}</td>
              <td>{s.mean_latency_ms ? `${Math.round(s.mean_latency_ms)} ms` : "n/a"}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {summary.some((s) => s.invalid_query_ids.length) && (
        <p className="mt-3 text-xs text-amber-700">
          Excluded (no valid labels or errors): {summary.flatMap((s) => s.invalid_query_ids).join(", ")}
        </p>
      )}
    </div>
  );
}

function PerQuery({ results, queries }) {
  const [type, setType] = useState("image");
  const byId = useMemo(() => Object.fromEntries(queries.map((q) => [q.id, q])), [queries]);
  const rows = useMemo(() => {
    const m = {};
    results.per_query.filter((r) => r.type === type).forEach((r) => {
      m[r.query_id] = m[r.query_id] || { id: r.query_id, label: r.label, n: r.num_relevant };
      m[r.query_id][r.approach] = r;
    });
    return Object.values(m);
  }, [results, type]);

  return (
    <div className="card overflow-x-auto p-5">
      <div className="mb-3 flex items-center justify-between">
        <h3 className="font-display text-base font-bold">Per-query results</h3>
        <div className="flex gap-1 rounded-lg bg-slate-100 p-1 text-xs font-semibold">
          {["image", "text"].map((t) => (
            <button key={t} onClick={() => setType(t)} className={`rounded-md px-3 py-1 ${type === t ? "bg-white shadow-sm" : "text-slate-500"}`}>{t}</button>
          ))}
        </div>
      </div>
      <table className="w-full text-sm">
        <thead className="text-left text-xs uppercase tracking-wide text-slate-500">
          <tr><th className="py-2">Query</th><th>Ground truth</th><th>Relevant</th><th>Direct R@10</th><th>Caption R@10</th></tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((r) => {
            const q = byId[r.id];
            const d = r.direct?.recall_at_10, c = r.caption?.recall_at_10;
            return (
              <tr key={r.id} className="align-middle">
                <td className="py-2">
                  {q?.type === "image"
                    ? <img src={`/eval-assets/${q.image}`} alt="" className="h-12 w-9 rounded bg-slate-50 object-contain" title={r.caption || q.source_name} />
                    : <span className="font-medium">“{q?.text}”</span>}
                </td>
                <td className="text-slate-600">{r.label}</td>
                <td className="tabular-nums">{r.n}</td>
                <td className={`tabular-nums font-semibold ${d > c ? "text-brand-700" : ""}`}>{pct(d)}</td>
                <td className={`tabular-nums font-semibold ${c > d ? "text-teal-600" : ""}`}>{pct(c)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export default function EvaluationPage() {
  const [results, setResults] = useState(null);
  const [queries, setQueries] = useState([]);
  const [status, setStatus] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [adminKey, setAdminKey] = useState(() => {
    try { return sessionStorage.getItem("visora-admin-key") || ""; } catch { return ""; }
  });
  const timer = useRef(null);

  async function load() {
    try {
      setResults(await api.evaluationResults());
    } catch {
      setResults(null); // no results yet
    }
    try {
      setQueries(await api.evaluationQueries());
    } catch (e) {
      setError(e.message);
    }
    setLoading(false);
  }

  function poll() {
    clearInterval(timer.current);
    timer.current = setInterval(async () => {
      const s = await api.evaluationStatus().catch(() => null);
      setStatus(s);
      if (s && !s.running) {
        clearInterval(timer.current);
        if (s.error) setError(s.error);
        load();
      }
    }, 1500);
  }

  useEffect(() => {
    load();
    api.evaluationStatus().then((s) => { setStatus(s); if (s.running) poll(); }).catch(() => {});
    return () => clearInterval(timer.current);
  }, []);

  async function start() {
    setError("");
    try {
      try { sessionStorage.setItem("visora-admin-key", adminKey); } catch { /* storage unavailable */ }
      setStatus(await api.startEvaluation(adminKey));
      poll();
    } catch (e) {
      setError(e.message);
    }
  }

  const running = status?.running;
  const imageQueries = queries.filter((q) => q.type === "image").length;

  return (
    <div className="space-y-6">
      <section className="card flex flex-wrap items-center justify-between gap-4 p-5">
        <div>
          <h2 className="font-display text-lg font-bold">Search quality evaluation · Recall@10</h2>
          <p className="max-w-2xl text-sm text-slate-500">
            {imageQueries} image queries + {queries.length - imageQueries} text queries. A product counts as relevant when it shares the
            query's category, colour and gender. Recall@10 = relevant products in the top 10 ÷ all relevant products.
            LLM filters are off here, so only the retrieval pipelines are compared.
          </p>
          {results && <p className="mt-1 text-xs text-slate-400">Last run: {new Date(results.generated_at).toLocaleString()}</p>}
        </div>
        <div className="flex flex-wrap items-center gap-2">
        <input className="input w-44" type="password" placeholder="Admin key" value={adminKey}
          onChange={(e) => setAdminKey(e.target.value)} aria-label="Admin key" autoComplete="off" />
        <button className="btn-primary" onClick={start} disabled={running || !adminKey}>
          {running ? `Running… ${status.progress}/${status.total}` : results ? "Re-run evaluation" : "Run evaluation"}
        </button>
        </div>
      </section>
      {running && (
        <div className="h-2 overflow-hidden rounded-full bg-slate-200">
          <div className="h-full bg-brand-600 transition-all" style={{ width: `${(100 * status.progress) / Math.max(1, status.total)}%` }} />
        </div>
      )}
      <ErrorBox message={error} />
      {loading ? <Spinner label="Loading results…" /> : results ? (
        <>
          <div className="grid gap-6 lg:grid-cols-2">
            <Bars summary={results.summary} />
            <SummaryTable summary={results.summary} />
          </div>
          <PerQuery results={results} queries={queries} />
          <div className="card p-5 text-xs text-slate-500">
            Config: CLIP {results.config.clip_model} · text model {results.config.text_model} · captions {results.config.caption_model}
          </div>
        </>
      ) : (
        <p className="py-10 text-center text-sm text-slate-500">No results yet — click “Run evaluation”.</p>
      )}
    </div>
  );
}
