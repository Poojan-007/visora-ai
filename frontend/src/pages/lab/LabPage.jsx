import { useState } from "react";
import LabSearchPage from "./LabSearchPage";
import ComparePage from "./ComparePage";
import EvaluationPage from "./EvaluationPage";

// Developer / course page (open via #lab). Not linked from the shop.
const TABS = [
  { id: "evaluation", label: "Evaluation (Recall@10)" },
  { id: "compare", label: "Compare approaches" },
  { id: "search", label: "Search internals" },
];

export default function LabPage({ options }) {
  const [tab, setTab] = useState("evaluation");
  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl font-extrabold">Lab</h1>
          <p className="text-sm text-slate-500">Retrieval experiments and evaluation. Shoppers never see this page.</p>
        </div>
        <div className="flex gap-1 rounded-xl bg-slate-100 p-1">
          {TABS.map((t) => (
            <button key={t.id} onClick={() => setTab(t.id)}
              className={`rounded-lg px-3 py-1.5 text-sm font-semibold ${tab === t.id ? "bg-white shadow-sm" : "text-slate-500"}`}>
              {t.label}
            </button>
          ))}
        </div>
      </div>
      {tab === "evaluation" && <EvaluationPage />}
      {tab === "compare" && <ComparePage />}
      {tab === "search" && <LabSearchPage options={options} />}
    </div>
  );
}
