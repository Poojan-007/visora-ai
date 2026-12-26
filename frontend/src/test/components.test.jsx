import { describe, expect, it, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import ShopCard from "../components/shop/ShopCard";
import FilterPanel, { EMPTY_FILTERS } from "../components/FilterPanel";
import SearchBar from "../components/shop/SearchBar";
import CameraScanner from "../components/shop/CameraScanner";

const product = {
  id: 1, name: "Nike Men White Sports Shoes", brand: "Nike", price: 1999, mrp: 2499,
  image_url: "/images/1.jpg", category: "Sports Shoes", colour: "White", gender: "Men", sizes: [],
};

describe("ShopCard", () => {
  it("shows brand, name, price and the MRP discount", () => {
    render(<ShopCard product={product} onOpen={() => {}} />);
    expect(screen.getByText("Nike")).toBeInTheDocument();
    expect(screen.getByText("Nike Men White Sports Shoes")).toBeInTheDocument();
    expect(screen.getByText("₹1,999")).toBeInTheDocument();
    expect(screen.getByText("₹2,499")).toHaveClass("line-through");
    expect(screen.getByText("20% off")).toBeInTheDocument();
  });

  it("shows no discount when price equals MRP", () => {
    render(<ShopCard product={{ ...product, mrp: 1999 }} onOpen={() => {}} />);
    expect(screen.queryByText(/% off/)).not.toBeInTheDocument();
  });

  it("shows the AI explanation when it arrives and opens on click", async () => {
    const onOpen = vi.fn();
    render(<ShopCard product={product} why="White Nike running shoes, like your photo." onOpen={onOpen} />);
    expect(screen.getByText(/like your photo/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button"));
    expect(onOpen).toHaveBeenCalledWith(product);
  });
});

describe("FilterPanel", () => {
  const facets = {
    gender: [{ value: "Men", count: 501 }],
    colour: [{ value: "Black", count: 109 }, { value: "White", count: 80 }],
    brand: [{ value: "Nike", count: 20 }],
    size: [{ value: "M", count: 593 }],
    material: [{ value: "Cotton", count: 514 }],
    price_range: [74, 3295],
  };

  it("lists options with product counts", () => {
    render(<FilterPanel options={facets} filters={EMPTY_FILTERS} onChange={() => {}} showCategory={false} />);
    expect(screen.getByRole("option", { name: "Black (109)" })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "Cotton (514)" })).toBeInTheDocument();
  });

  it("only offers sizes after a category is chosen", () => {
    const { rerender } = render(<FilterPanel options={facets} filters={EMPTY_FILTERS} onChange={() => {}} showCategory={false} />);
    expect(screen.getByText("Pick a category to filter by size.")).toBeInTheDocument();
    rerender(<FilterPanel options={facets} filters={{ ...EMPTY_FILTERS, category: "Tshirts" }} onChange={() => {}} showCategory={false} />);
    expect(screen.getByRole("option", { name: "M (593)" })).toBeInTheDocument();
  });

  it("shows the price range as placeholders and has no spinner-only inputs", () => {
    render(<FilterPanel options={facets} filters={EMPTY_FILTERS} onChange={() => {}} showCategory={false} />);
    expect(screen.getByPlaceholderText("₹74")).toHaveAttribute("inputmode", "numeric");
    expect(screen.getByPlaceholderText("₹3295")).toBeInTheDocument();
  });

  it("reports changes and can clear all filters", async () => {
    const onChange = vi.fn();
    render(<FilterPanel options={facets} filters={{ ...EMPTY_FILTERS, colour: "Black" }} onChange={onChange} showCategory={false} />);
    await userEvent.click(screen.getByRole("button", { name: /Clear \(1\)/ }));
    expect(onChange).toHaveBeenCalledWith(EMPTY_FILTERS);
  });
});

describe("SearchBar", () => {
  it("asks for input when searching with nothing", async () => {
    const onSearch = vi.fn();
    render(<SearchBar onSearch={onSearch} />);
    await userEvent.click(screen.getByRole("button", { name: "Search" }));
    expect(onSearch).not.toHaveBeenCalled();
    expect(screen.getByText(/Type what you're looking for/)).toBeInTheDocument();
  });

  it("submits typed text", async () => {
    const onSearch = vi.fn();
    render(<SearchBar onSearch={onSearch} />);
    await userEvent.type(screen.getByLabelText("Search products"), "black jeans{enter}");
    expect(onSearch).toHaveBeenCalledWith({ text: "black jeans", image: null });
  });

  it("rejects unsupported file types", async () => {
    const onSearch = vi.fn();
    const { container } = render(<SearchBar onSearch={onSearch} />);
    const input = container.querySelector('input[type="file"]');
    await userEvent.upload(input, new File(["gif"], "a.gif", { type: "image/gif" }), { applyAccept: false });
    expect(screen.getByText("Please choose a JPG or PNG photo.")).toBeInTheDocument();
    expect(onSearch).not.toHaveBeenCalled();
  });

  it("searches immediately when a photo is added", async () => {
    const onSearch = vi.fn();
    const { container } = render(<SearchBar onSearch={onSearch} />);
    const file = new File(["jpg"], "tee.jpg", { type: "image/jpeg" });
    await userEvent.upload(container.querySelector('input[type="file"]'), file);
    expect(onSearch).toHaveBeenCalledWith({ text: "", image: file });
  });

  it("opens the camera scanner from the Scan button", async () => {
    render(<SearchBar onSearch={() => {}} />);
    await userEvent.click(screen.getByRole("button", { name: "Scan with your camera" }));
    expect(screen.getByRole("dialog", { name: "Scan with camera" })).toBeInTheDocument();
  });
});

describe("CameraScanner", () => {
  it("explains and offers the camera app when the page isn't secure (plain http)", async () => {
    const secure = Object.getOwnPropertyDescriptor(window, "isSecureContext");
    Object.defineProperty(window, "isSecureContext", { value: false, configurable: true });
    try {
      render(<CameraScanner onCapture={() => {}} onClose={() => {}} />);
      expect(await screen.findByText(/needs a secure \(https\) connection/)).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Open camera app" })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Take photo and search" })).toBeDisabled();
    } finally {
      if (secure) Object.defineProperty(window, "isSecureContext", secure);
      else delete window.isSecureContext;
    }
  });

  it("tells the user when camera permission is blocked", async () => {
    Object.defineProperty(window, "isSecureContext", { value: true, configurable: true });
    Object.defineProperty(navigator, "mediaDevices", {
      configurable: true,
      value: { getUserMedia: () => Promise.reject(Object.assign(new Error("no"), { name: "NotAllowedError" })),
               enumerateDevices: async () => [] },
    });
    render(<CameraScanner onCapture={() => {}} onClose={() => {}} />);
    expect(await screen.findByText(/Camera permission was blocked/)).toBeInTheDocument();
  });

  it("closes with the close button or Escape", async () => {
    const onClose = vi.fn();
    render(<CameraScanner onCapture={() => {}} onClose={onClose} />);
    const dialog = screen.getByRole("dialog");
    await userEvent.click(within(dialog).getByRole("button", { name: "Close camera" }));
    await userEvent.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalledTimes(2);
  });
});
