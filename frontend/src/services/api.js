// Thin wrapper around the FastAPI backend (proxied by Vite in development).

async function request(url, options = {}) {
  const res = await fetch(url, options);
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* non-JSON error */
    }
    throw new Error(detail || `Request failed (${res.status})`);
  }
  return res.status === 204 ? null : res.json();
}

const json = (body) => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

function cleanFilters(filters) {
  return Object.fromEntries(Object.entries(filters).filter(([, v]) => v !== "" && v != null));
}

function formWith(fields, filters) {
  const fd = new FormData();
  Object.entries(fields).forEach(([k, v]) => v !== undefined && v !== null && fd.append(k, v));
  Object.entries(cleanFilters(filters)).forEach(([k, v]) => fd.append(k, v));
  return fd;
}

export const api = {
  health: () => request("/api/health"),
  /** Faceted filter options: values (with counts) that exist given the other active filters. */
  filterOptions: (filters = {}) => request(`/api/filters/options?${new URLSearchParams(cleanFilters(filters))}`),

  /** Picks the right endpoint for image-only, text-only, or image+text queries. */
  search({ image, text, approach = "auto", filters, explain = false, imageWeight = 0.6, useLlm = true, topK = 10 }) {
    if (image && text) {
      return request("/api/search/combined", {
        method: "POST",
        body: formWith(
          { image, query: text, approach, explain, image_weight: imageWeight, use_llm: useLlm, top_k: topK },
          filters
        ),
      });
    }
    if (image) {
      return request("/api/search/image", {
        method: "POST",
        body: formWith({ image, approach, explain, top_k: topK }, filters),
      });
    }
    return request(
      "/api/search/text",
      json({ query: text, approach, filters: cleanFilters(filters), explain, use_llm: useLlm, top_k: topK })
    );
  },

  similar: ({ productId, approach = "direct", cheaper = true, explain = false, topK = 10 }) =>
    request("/api/search/similar", json({ product_id: productId, approach, cheaper, explain, top_k: topK })),

  /** Browse the catalogue (no query) with the same filters as search. */
  browse({ filters = {}, page = 1, pageSize = 24, sort = "featured" }) {
    const params = new URLSearchParams({ page, page_size: pageSize, sort, ...cleanFilters(filters) });
    return request(`/api/products?${params}`);
  },

  product: (id) => request(`/api/products/${id}`),

  /** Grounded "why this matches" text, fetched after results are on screen. */
  explain: ({ query, productIds, referencePrice }) =>
    request("/api/search/explain", json({ query, product_ids: productIds, reference_price: referencePrice })),

  /** Photo searches: the backend describes the photo first, so explanations can refer to it. */
  explainPhoto: ({ image, text, productIds }) =>
    request("/api/search/explain/photo", { method: "POST", body: formWith({ image, query: text || undefined, product_ids: productIds.join(",") }, {}) }),

  compare({ image, text, filters, imageWeight, useLlm = true }) {
    return request("/api/search/compare", {
      method: "POST",
      body: formWith({ image, query: text || undefined, image_weight: imageWeight, use_llm: useLlm }, filters),
    });
  },

  startEvaluation: (adminKey) =>
    request("/api/evaluate", { ...json({}), headers: { "Content-Type": "application/json", "X-Admin-Token": adminKey || "" } }),
  evaluationStatus: () => request("/api/evaluate/status"),
  evaluationResults: () => request("/api/evaluate/results"),
  evaluationQueries: () => request("/api/evaluate/queries"),
};
