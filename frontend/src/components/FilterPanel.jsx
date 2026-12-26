export const EMPTY_FILTERS = {
  min_price: "", max_price: "", category: "", brand: "", gender: "", colour: "", size: "", material: "",
};

const valueOf = (o) => (typeof o === "string" ? o : o.value);

function Select({ label, value, options = [], onChange }) {
  return (
    <div>
      <label className="label">{label}</label>
      <select className="input" value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">Any</option>
        {options.map((o) => (
          <option key={valueOf(o)} value={valueOf(o)}>
            {valueOf(o)}{typeof o === "object" && o.count != null ? ` (${o.count})` : ""}
          </option>
        ))}
      </select>
    </div>
  );
}

export default function FilterPanel({ options, filters, onChange, showCategory = true }) {
  const set = (key) => (value) => onChange({ ...filters, [key]: value });
  const active = Object.values(filters).filter(Boolean).length;

  return (
    <aside className="card space-y-4 p-5">
      <div className="flex items-center justify-between">
        <h2 className="font-display text-base font-bold">Filters</h2>
        {active > 0 && (
          <button className="text-xs font-semibold text-accent hover:underline" onClick={() => onChange(EMPTY_FILTERS)}>
            Clear ({active})
          </button>
        )}
      </div>

      <div>
        <label className="label">Price (₹)</label>
        <div className="flex items-center gap-2">
          <input className="input" type="number" inputMode="numeric" min="0" placeholder={options?.price_range ? `₹${Math.floor(options.price_range[0])}` : "Min"} value={filters.min_price}
            onChange={(e) => set("min_price")(e.target.value)} />
          <span className="text-subtle">–</span>
          <input className="input" type="number" inputMode="numeric" min="0" placeholder={options?.price_range ? `₹${Math.ceil(options.price_range[1])}` : "Max"} value={filters.max_price}
            onChange={(e) => set("max_price")(e.target.value)} />
        </div>
      </div>

      {showCategory && <Select label="Category" value={filters.category} options={options?.category} onChange={set("category")} />}
      <Select label="Gender" value={filters.gender} options={options?.gender} onChange={set("gender")} />
      <Select label="Colour" value={filters.colour} options={options?.colour} onChange={set("colour")} />
      <Select label="Brand" value={filters.brand} options={options?.brand} onChange={set("brand")} />
      {filters.category ? (
        <Select label="Size" value={filters.size} options={options?.size} onChange={set("size")} />
      ) : (
        <div>
          <label className="label">Size</label>
          <p className="rounded-xl bg-surface2 px-3 py-2.5 text-xs text-muted">Pick a category to filter by size.</p>
        </div>
      )}
      {options?.material?.length > 0 && (
        <Select label="Material" value={filters.material} options={options?.material} onChange={set("material")} />
      )}
    </aside>
  );
}
