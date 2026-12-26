import { useEffect, useState } from "react";
import { api } from "./services/api";
import ShopPage from "./pages/ShopPage";
import LabPage from "./pages/lab/LabPage";
import Logo from "./components/Logo";

const useHash = () => {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    const on = () => setHash(window.location.hash);
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return hash;
};

export default function App() {
  const hash = useHash();
  const isLab = hash === "#lab";
  const [options, setOptions] = useState(null);
  const [offline, setOffline] = useState(false);

  useEffect(() => {
    // Retry until the backend answers, so a brief restart doesn't leave the banner stuck.
    let timer;
    const load = () =>
      api.filterOptions()
        .then((o) => { setOptions(o); setOffline(false); })
        .catch(() => { setOffline(true); timer = setTimeout(load, 3000); });
    load();
    return () => clearTimeout(timer);
  }, []);

  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-30 border-b border-line/10 bg-canvas/80 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center gap-3 px-4 py-3 sm:px-6">
          <a href="#" aria-label="Visora AI home"><Logo /></a>
          {isLab && <a href="#" className="ml-auto text-sm font-semibold text-accent hover:underline">← Back to shop</a>}
        </div>
      </header>

      {offline && (
        <p className="bg-rose-500/10 px-4 py-2 text-center text-sm text-rose-300">
          We're having trouble connecting. Please refresh in a moment.
        </p>
      )}

      <main className="flex-1">
        {isLab ? (
          <div className="theme-light min-h-full bg-canvas text-ink">
            <LabPage options={options} />
          </div>
        ) : (
          <ShopPage options={options} />
        )}
      </main>

      <footer className="border-t border-line/10 bg-canvas">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2 px-4 py-5 text-xs text-subtle sm:px-6">
          <span>Visora AI · AI visual search for fashion</span>
        </div>
      </footer>
    </div>
  );
}
