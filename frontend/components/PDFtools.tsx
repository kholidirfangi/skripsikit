"use client";

import { useId, useState } from "react";
import PDFsplit from "./PDFsplit";
import PDFMerge from "./PDFmerge";

export default function PDFTools() {
  const [open, setOpen] = useState(false);
  const [tab, setTab] = useState<"split" | "merge">("split");
  const panelId = useId();

  const tabClass = (active: boolean) =>
    `flex-1 px-3 py-1 text-xs font-medium rounded-md transition-colors ${
      active
        ? "bg-white text-gray-900 shadow-sm"
        : "text-gray-500 hover:text-gray-700"
    }`;

  return (
    <section className="mx-auto my-8 w-full max-w-3xl rounded-xl border border-gray-200 bg-gray-50/60 backdrop-blur-sm">
      {/* Header (toggle) */}
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-controls={panelId}
        className="flex w-full items-center gap-3 px-4 py-3 text-left rounded-xl hover:bg-gray-100/70 transition-colors"
      >
        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-white border border-gray-200 text-gray-500">
          <svg
            xmlns="http://www.w3.org/2000/svg"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth={1.8}
            strokeLinecap="round"
            strokeLinejoin="round"
            className="h-4 w-4"
            aria-hidden="true"
          >
            <path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z" />
            <path d="M14 3v5h5" />
          </svg>
        </span>

        <span className="flex-1 min-w-0">
          <span className="block text-sm font-medium text-gray-800">
            Alat PDF
          </span>
          <span className="block text-xs text-gray-500 truncate">
            Pisah atau gabungkan file PDF
          </span>
        </span>

        <svg
          xmlns="http://www.w3.org/2000/svg"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth={2}
          strokeLinecap="round"
          strokeLinejoin="round"
          className={`h-4 w-4 shrink-0 text-gray-400 transition-transform ${
            open ? "rotate-180" : ""
          }`}
          aria-hidden="true"
        >
          <path d="m6 9 6 6 6-6" />
        </svg>
      </button>

      {/* Panel — tetap ter-mount agar state tidak hilang saat ditutup */}
      <div
        id={panelId}
        className={open ? "border-t border-gray-200 px-4 py-4" : "hidden"}
      >
        {/* Segmented control */}
        <div
          role="tablist"
          aria-label="Pilih alat PDF"
          className="mx-auto mb-4 flex w-full max-w-55 gap-1 rounded-lg bg-gray-200/70 p-1"
        >
          <button
            role="tab"
            aria-selected={tab === "split"}
            className={tabClass(tab === "split")}
            onClick={() => setTab("split")}
          >
            Split
          </button>
          <button
            role="tab"
            aria-selected={tab === "merge"}
            className={tabClass(tab === "merge")}
            onClick={() => setTab("merge")}
          >
            Merge
          </button>
        </div>

        <div className={tab === "split" ? "" : "hidden"}>
          <PDFsplit />
        </div>
        <div className={tab === "merge" ? "" : "hidden"}>
          <PDFMerge />
        </div>
      </div>
    </section>
  );
}