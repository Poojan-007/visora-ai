import { useState } from "react";
import { api } from "../../services/api";
import ImageDropzone from "../../components/ImageDropzone";
import FilterPanel, { EMPTY_FILTERS } from "../../components/FilterPanel";
import ApproachToggle from "../../components/ApproachToggle";
import ProductCard from "../../components/ProductCard";
import SearchMeta from "../../components/SearchMeta";
import Spinner, { ErrorBox } from "../../components/Spinner";

const EXAMPLES = [
  "Black oversized cotton t-shirt under ₹1,000",
  "White sneakers with minimal design",
  "Men's slim-fit blue jeans",
  "Brown jacket for women under ₹3,000",
];

export default function LabSearchPage({ options }) {
  const [image, setImage] = useState(null);
  const [text, setText] = useState("");
  const [approach, setApproach] = useState("direct");
  const [imageWeight, setImageWeight] = useState(0.6);
  const [explain, setExplain] = useState(false);
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [response, setResponse] = useState(null);
  const [reference, setReference] = useState(null); // product used for "similar, cheaper"

  async function run(fn) {
    setLoading(true);
    setError("");
    try {
      setResponse(await fn());
    } catch (e) {
      setError(e.message);
      setResponse(null);
    } finally {
      setLoading(false);
    }
  }

  function search(queryText = text) {
    if (!image && !queryText.trim()) return setError("Upload an image, type a description, or both.");
    setReference(null);
    run(() => api.search({ image, text: queryText.trim(), approach, filters, explain, imageWeight }));
  }

  function similarCheaper(product) {
    setReference(product);
    window.scrollTo({ top: 0, behavior: "smooth" });
    run(() => api.similar({ productId: product.id, approach, explain }));
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[260px_1fr]">
      <div className="order-2 lg:order-1">
        <FilterPanel options={options} filters={filters} onChange={setFilters} />
      </div>

      <div className="order-1 space-y-6 lg:order-2">
        <section className="card p-5">
          <div className="grid gap-5 md:grid-cols-[220px_1fr]">
            <ImageDropzone file={image} onFile={setImage} />
            <div className="flex flex-col gap-3">
              <div>
                <label className="label" htmlFor="q">Describe what you want</label>
                <textarea
                  id="q"
                  rows={2}
                  className="input resize-none"
                  placeholder={image ? "Optional: e.g. “similar but cheaper than ₹1,000”" : "e.g. black oversized cotton t-shirt under ₹1,000"}
                  value={text}
                  onChange={(e) => setText(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && !e.shiftKey && (e.preventDefault(), search())}
                />
              </div>
              <ApproachToggle value={approach} onChange={setApproach} />
              <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
                {image && text.trim() && approach === "direct" && (
                  <label className="flex items-center gap-2 text-xs font-medium text-slate-600">
                    Image {Math.round(imageWeight * 100)}% / Text {Math.round((1 - imageWeight) * 100)}%
                    <input type="range" min="0" max="1" step="0.1" value={imageWeight}
                      onChange={(e) => setImageWeight(Number(e.target.value))} className="accent-brand-600" />
                  </label>
                )}
                <label className="flex items-center gap-2 text-xs font-medium text-slate-600">
                  <input type="checkbox" checked={explain} onChange={(e) => setExplain(e.target.checked)}
                    className="h-4 w-4 rounded accent-brand-600" />
                  Explain results with AI
                </label>
                <button className="btn-primary ml-auto" onClick={() => search()} disabled={loading}>
                  {loading ? "Searching…" : "Search"}
                </button>
              </div>
            </div>
          </div>
          {!response && !loading && (
            <div className="mt-4 flex flex-wrap gap-2 border-t border-slate-100 pt-4">
              <span className="text-xs font-semibold text-slate-400">Try:</span>
              {EXAMPLES.map((ex) => (
                <button key={ex} className="rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-600 hover:bg-brand-50 hover:text-brand-700"
                  onClick={() => { setText(ex); search(ex); }}>
                  {ex}
                </button>
              ))}
            </div>
          )}
        </section>

        <ErrorBox message={error} />

        {reference && (
          <div className="card flex items-center gap-4 p-4">
            <img src={reference.image_url} alt="" className="h-20 w-16 rounded-lg bg-slate-50 object-contain" />
            <div className="text-sm">
              <p className="font-semibold">Similar to “{reference.name}” — but cheaper than ₹{Math.round(reference.price).toLocaleString("en-IN")}</p>
              <p className="text-slate-500">Ranked by visual/semantic similarity first, then filtered by price.</p>
            </div>
          </div>
        )}

        {loading ? (
          <Spinner label={approach === "caption" && image ? "Gemini is describing your image…" : "Searching the catalogue…"} />
        ) : response ? (
          <>
            <SearchMeta response={response} />
            {response.results.length > 0 ? (
              <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 xl:grid-cols-5">
                {response.results.map((r) => (
                  <ProductCard key={r.product.id} result={r} onSimilar={similarCheaper} referencePrice={reference?.price} />
                ))}
              </div>
            ) : (
              <p className="py-10 text-center text-sm text-slate-500">No matching products.</p>
            )}
          </>
        ) : null}
      </div>
    </div>
  );
}
