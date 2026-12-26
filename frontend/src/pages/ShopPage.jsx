import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../services/api";
import FilterPanel, { EMPTY_FILTERS } from "../components/FilterPanel";
import SearchBar from "../components/shop/SearchBar";
import ShopCard, { inr } from "../components/shop/ShopCard";
import ProductModal from "../components/shop/ProductModal";

const PAGE = 24;
const SEARCH_STEP = 20;
const EXPLAIN_TOP = 12;
const CATEGORY_LABELS = {
  Tshirts: "T-shirts", Sweatshirts: "Sweatshirts & hoodies", "Casual Shoes": "Sneakers & casual shoes",
};
// Internal messages that are useful to developers but not to shoppers.
const HIDDEN_NOTES = /^(Gemini|Query understanding|Explanations)/;

function useDebounced(value, ms) {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

export function describeFilters(f) {
  const parts = [f.gender, f.colour, f.brand, f.category && (CATEGORY_LABELS[f.category] || f.category), f.size && `size ${f.size}`, f.material];
  if (f.min_price && f.max_price) parts.push(`${inr(f.min_price)}–${inr(f.max_price)}`);
  else if (f.max_price) parts.push(`under ${inr(f.max_price)}`);
  else if (f.min_price) parts.push(`over ${inr(f.min_price)}`);
  return parts.filter(Boolean).join(" · ");
}

function Skeleton() {
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 sm:gap-4 xl:grid-cols-4">
      {Array.from({ length: 8 }).map((_, i) => (
        <div key={i} className="card overflow-hidden">
          <div className="aspect-[3/4] animate-pulse bg-surface2" />
          <div className="space-y-2 p-3.5"><div className="h-3 w-1/3 animate-pulse rounded bg-surface2" /><div className="h-3 w-4/5 animate-pulse rounded bg-surface2" /></div>
        </div>
      ))}
    </div>
  );
}

export default function ShopPage({ options }) {
  const [query, setQuery] = useState(null); // {text, image} or null when browsing
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [sort, setSort] = useState("featured");
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [topK, setTopK] = useState(SEARCH_STEP);
  const [response, setResponse] = useState(null);
  const [why, setWhy] = useState({});
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState("");
  const [open, setOpen] = useState(null);
  const [showFilters, setShowFilters] = useState(false);
  const requestId = useRef(0);
  const debouncedFilters = useDebounced(filters, 350);
  const [facets, setFacets] = useState(null);

  // Faceted filters: options depend on what's already selected (T-shirts -> no shoe sizes).
  useEffect(() => {
    let alive = true;
    api.filterOptions(debouncedFilters).then((f) => {
      if (!alive) return;
      setFacets(f);
      // Drop selections that no longer exist in this context (e.g. size EURO42 after switching to T-shirts).
      const stale = ["gender", "colour", "brand", "size", "material"].filter(
        (k) => debouncedFilters[k] && !f[k].some((o) => o.value === debouncedFilters[k])
      );
      if (stale.length) setFilters((cur) => ({ ...cur, ...Object.fromEntries(stale.map((k) => [k, ""])) }));
    }).catch(() => {});
    return () => { alive = false; };
  }, [debouncedFilters]);

  // ---------- browse ----------
  const browse = useCallback(async (pageNum, append) => {
    const id = ++requestId.current;
    append ? setLoadingMore(true) : setLoading(true);
    setError("");
    try {
      const data = await api.browse({ filters: debouncedFilters, page: pageNum, pageSize: PAGE, sort });
      if (id !== requestId.current) return;
      setItems((prev) => (append ? [...prev, ...data.items] : data.items));
      setTotal(data.total);
      setPage(pageNum);
    } catch (e) {
      if (id === requestId.current) setError("We couldn't load products. Please try again.");
    } finally {
      if (id === requestId.current) { setLoading(false); setLoadingMore(false); }
    }
  }, [debouncedFilters, sort]);

  // ---------- search ----------
  const explain = useCallback(async (resp, q, ids) => {
    if (!ids.length) return;
    setWhy((w) => ({ ...w, ...Object.fromEntries(ids.map((i) => [i, null])) }));
    const desc = [q.image && (resp.caption ? `a photo of: ${resp.caption}` : "a photo"), q.text && `“${q.text}”`].filter(Boolean).join(" plus ");
    try {
      const { explanations } = q.image && !resp.caption
        ? await api.explainPhoto({ image: q.image, text: q.text, productIds: ids })
        : await api.explain({ query: desc, productIds: ids });
      setWhy((w) => ({ ...w, ...Object.fromEntries(ids.map((i) => [i, explanations[i] || undefined])) }));
    } catch {
      setWhy((w) => ({ ...w, ...Object.fromEntries(ids.map((i) => [i, undefined])) }));
    }
  }, []);

  const search = useCallback(async (q, k, append) => {
    const id = ++requestId.current;
    append ? setLoadingMore(true) : setLoading(true);
    setError("");
    try {
      const resp = await api.search({ image: q.image, text: q.text, filters: debouncedFilters, topK: k });
      if (id !== requestId.current) return;
      setResponse(resp);
      setItems(resp.results.map((r) => r.product));
      setTopK(k);
      if (!append) setWhy({});
      const known = append ? why : {};
      explain(resp, q, resp.results.slice(0, EXPLAIN_TOP).map((r) => r.product.id).filter((pid) => !(pid in known)));
    } catch (e) {
      if (id === requestId.current) setError(e.message || "Search failed. Please try again.");
    } finally {
      if (id === requestId.current) { setLoading(false); setLoadingMore(false); }
    }
  }, [debouncedFilters, explain, why]);

  // re-run whenever filters / sort / query change
  useEffect(() => {
    if (query) search(query, SEARCH_STEP, false);
    else browse(1, false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query, debouncedFilters, sort]);

  function onSearch(q) {
    setQuery({ ...q });
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function clearSearch() {
    setQuery(null);
    setResponse(null);
    setWhy({});
  }

  useEffect(() => {
    document.body.style.overflow = showFilters && window.innerWidth < 1024 ? "hidden" : "";
    return () => { document.body.style.overflow = ""; };
  }, [showFilters]);

  const setCategory = (c) => setFilters((f) => ({ ...f, category: c }));
  const notes = (response?.notes || []).filter((n) => !HIDDEN_NOTES.test(n));
  const detectedText = response?.detected
    ? `${response.detected.colour} ${(CATEGORY_LABELS[response.detected.category] || response.detected.category).toLowerCase()} and similar`
    : "";
  const understood = query && response ? describeFilters(response.applied_filters) || detectedText : "";
  const canLoadMore = query ? items.length >= topK && topK < 50 : items.length < total;
  const activeFilters = Object.values(filters).filter(Boolean).length;

  return (
    <>
      <section className="relative overflow-hidden border-b border-line/10 bg-canvas">
        {/* soft glow echoing the violet magnifier handle */}
        <div aria-hidden="true" className="pointer-events-none absolute -top-40 right-[-10%] h-80 w-[36rem] rounded-full bg-accent/15 blur-3xl" />
        <div className="relative mx-auto max-w-7xl px-4 pb-5 pt-5 sm:px-6 sm:pb-8 sm:pt-8">
          {!query && (
            <div className="mb-4 sm:mb-6">
              <h1 className="font-display text-2xl font-extrabold tracking-tight text-ink sm:text-4xl">Seen something you like?</h1>
              <p className="mt-1 text-sm text-muted sm:mt-1.5 sm:text-base">Snap it, upload it, or describe it — we'll find it and things like it.</p>
            </div>
          )}
          <SearchBar initialText={query?.text || ""} initialImage={query?.image || null} onSearch={onSearch} busy={loading && !!query} />
        </div>
      </section>

      <div className="mx-auto max-w-7xl px-4 py-4 sm:px-6 sm:py-6">
        <div className="-mx-4 mb-4 flex gap-2 overflow-x-auto px-4 pb-1 [scrollbar-width:none] sm:mx-0 sm:mb-5 sm:px-0 [&::-webkit-scrollbar]:hidden">
          {["", ...(options?.category || []).map((o) => (typeof o === "string" ? o : o.value))].map((c) => (
            <button key={c || "all"} onClick={() => setCategory(c)}
              className={`shrink-0 rounded-full px-3.5 py-2 text-sm font-medium ring-1 transition sm:py-1.5 ${
                filters.category === c ? "bg-ink text-canvas ring-ink" : "bg-surface text-muted ring-line/15 hover:ring-line/40"}`}>
              {c ? CATEGORY_LABELS[c] || c : "All"}
            </button>
          ))}
        </div>

        <div className="grid gap-6 lg:grid-cols-[250px_1fr]">
          {/* Desktop: sidebar. Phone/tablet: slide-up drawer opened by the Filters button. */}
          <div
            className={showFilters
              ? "fixed inset-0 z-40 flex items-end bg-black/60 backdrop-blur-sm lg:static lg:z-auto lg:block lg:bg-transparent lg:backdrop-blur-none"
              : "hidden lg:block"}
            onClick={() => setShowFilters(false)}
          >
            <div
              className="flex max-h-[85vh] w-full flex-col overflow-hidden rounded-t-3xl bg-surface2 lg:max-h-none lg:overflow-visible lg:rounded-none lg:bg-transparent"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="flex items-center justify-between px-5 pb-2 pt-4 lg:hidden">
                <span className="mx-auto h-1 w-10 rounded-full bg-line/25" />
              </div>
              <div className="overflow-y-auto px-4 pb-4 lg:overflow-visible lg:p-0">
                <FilterPanel options={facets || options} filters={filters} onChange={setFilters} showCategory={false} />
              </div>
              <div className="border-t border-line/10 bg-surface p-4 pb-[max(1rem,env(safe-area-inset-bottom))] lg:hidden">
                <button className="btn-primary w-full py-3" onClick={() => setShowFilters(false)}>
                  {query ? "Show results" : `Show ${(facets?.total ?? total).toLocaleString("en-IN")} items`}
                </button>
              </div>
            </div>
          </div>

          <div className="min-w-0 space-y-4">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
              <div className="min-w-0 flex-1">
                {query ? (
                  <div className="flex items-center gap-3">
                    {query.image && <QueryThumb file={query.image} />}
                    <div className="min-w-0">
                      <p className="truncate font-display text-lg font-bold">
                        {query.text ? `Results for “${query.text}”` : "Results for your photo"}
                      </p>
                      {understood && <p className="truncate text-sm text-muted">Showing {understood}</p>}
                    </div>
                  </div>
                ) : (
                  <p className="font-display text-lg font-bold">
                    {filters.category ? CATEGORY_LABELS[filters.category] || filters.category : "Explore"}
                    {!loading && <span className="ml-2 text-sm font-normal text-muted">{total.toLocaleString("en-IN")} items</span>}
                  </p>
                )}
              </div>
              <div className="flex items-center gap-2">
              {query && <button className="btn-ghost py-2" onClick={clearSearch}>Clear search</button>}
              <button className="btn-ghost flex-1 py-2 sm:flex-none lg:hidden" onClick={() => setShowFilters(true)}>
                <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2"><path d="M4 6h16M7 12h10M10 18h4" strokeLinecap="round" /></svg>
                Filters{activeFilters ? ` (${activeFilters})` : ""}
              </button>
              {!query && (
                <select className="input w-auto flex-1 py-2 sm:flex-none" value={sort} onChange={(e) => setSort(e.target.value)} aria-label="Sort">
                  <option value="featured">Featured</option>
                  <option value="price_asc">Price: low to high</option>
                  <option value="price_desc">Price: high to low</option>
                </select>
              )}
              </div>
            </div>

            {notes.map((n) => (
              <p key={n} className="rounded-xl bg-amber-400/10 px-3.5 py-2.5 text-sm text-amber-200 ring-1 ring-amber-400/20">{n}</p>
            ))}
            {error && <p className="rounded-xl bg-rose-500/10 px-3.5 py-2.5 text-sm text-rose-300 ring-1 ring-rose-500/20">{error}</p>}

            {loading ? <Skeleton /> : items.length ? (
              <>
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 sm:gap-4 xl:grid-cols-4">
                  {items.map((p) => <ShopCard key={p.id} product={p} why={why[p.id]} onOpen={setOpen} />)}
                </div>
                {canLoadMore && (
                  <div className="flex justify-center pt-2">
                    <button className="btn-ghost px-6" disabled={loadingMore}
                      onClick={() => (query ? search(query, Math.min(50, topK + SEARCH_STEP), true) : browse(page + 1, true))}>
                      {loadingMore ? "Loading…" : "Show more"}
                    </button>
                  </div>
                )}
              </>
            ) : !error && (
              <div className="card px-6 py-14 text-center">
                <p className="font-display text-lg font-bold">No matches</p>
                <p className="mt-1 text-sm text-muted">Try removing a filter or describing it differently.</p>
                {activeFilters > 0 && <button className="btn-primary mt-4" onClick={() => setFilters(EMPTY_FILTERS)}>Clear filters</button>}
              </div>
            )}
          </div>
        </div>
      </div>

      {open && <ProductModal product={open} onClose={() => setOpen(null)} onOpen={setOpen} />}
    </>
  );
}

function QueryThumb({ file }) {
  const [url, setUrl] = useState(null);
  useEffect(() => {
    const u = URL.createObjectURL(file);
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [file]);
  return url ? <img src={url} alt="Your photo" className="h-12 w-12 shrink-0 rounded-xl bg-zinc-100 object-cover ring-1 ring-line/15" /> : null;
}
