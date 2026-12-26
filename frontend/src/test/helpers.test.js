import { describe, expect, it, vi } from "vitest";
import { boxFor } from "../components/shop/CameraScanner";
import { describeFilters } from "../pages/ShopPage";
import { inr } from "../components/shop/ShopCard";
import { api } from "../services/api";

describe("inr", () => {
  it("formats Indian rupees without decimals, with Indian grouping", () => {
    expect(inr(1299)).toBe("₹1,299");
    expect(inr(125000.6)).toBe("₹1,25,001");
  });
});

describe("describeFilters", () => {
  it("builds a readable summary of what the search is showing", () => {
    expect(describeFilters({ gender: "Men", colour: "White", category: "Sports Shoes", max_price: 3000 }))
      .toBe("Men · White · Sports Shoes · under ₹3,000");
  });
  it("uses friendly category names and price ranges", () => {
    expect(describeFilters({ category: "Tshirts", min_price: 500, max_price: 1000 })).toBe("T-shirts · ₹500–₹1,000");
    expect(describeFilters({ min_price: 2000 })).toBe("over ₹2,000");
  });
  it("is empty when nothing is applied", () => {
    expect(describeFilters({})).toBe("");
  });
});

describe("boxFor (scanner viewfinder)", () => {
  it("is portrait-shaped on a wide laptop screen", () => {
    const b = boxFor(1600, 700);
    expect(b.h).toBeGreaterThan(b.w);
    expect(b.h).toBeLessThanOrEqual(700 * 0.72);
  });
  it("fits inside a narrow phone screen", () => {
    const b = boxFor(375, 600);
    expect(b.w).toBeLessThanOrEqual(375 * 0.8);
    expect(b.h).toBeLessThanOrEqual(600 * 0.72);
    expect(b.h / b.w).toBeLessThanOrEqual(1.35 + 1e-9);
  });
});

describe("api client", () => {
  it("sends only non-empty filters when asking for facet options", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ colour: [] }), { status: 200 }));
    await api.filterOptions({ category: "Tshirts", colour: "", size: null, max_price: 900 });
    const url = fetchMock.mock.calls[0][0];
    expect(url).toContain("category=Tshirts");
    expect(url).toContain("max_price=900");
    expect(url).not.toContain("colour=");
    expect(url).not.toContain("size=");
  });

  it("turns server errors into readable messages", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ detail: "You're searching very fast." }), { status: 429 }));
    await expect(api.health()).rejects.toThrow("You're searching very fast.");
  });

  it("sends the admin key when starting an evaluation", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("{}", { status: 202 }));
    await api.startEvaluation("secret-key");
    expect(fetchMock.mock.calls[0][1].headers["X-Admin-Token"]).toBe("secret-key");
  });
});
