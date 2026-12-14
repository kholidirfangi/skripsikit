"use client";

import { useState, useMemo } from "react";
import {
  Upload,
  FileText,
  CheckCircle2,
  XCircle,
  Loader2,
  Trash2,
  Download,
  Plus,
  Search,
  BookOpen,
  ChevronDown,
  ChevronUp,
  Info,
  Undo2,
  AlertTriangle,
} from "lucide-react";
import {
  SectionPoint,
  DetectResponse,
  SummaryItem,
  Step,
  TOCHeading,
} from "@/app/lib/types";
import StepIndicator from "./StepIndicator";

const API_URL = process.env.NEXT_PUBLIC_API_URL;

const typeLabel: Record<SectionPoint["type"], string> = {
  BAB: "BAB",
  BACK_MATTER: "Lampiran/Pustaka",
};

/* ------------------------------------------------------------------ */
/* Helper: angka romawi                                                */
/* ------------------------------------------------------------------ */

const ROMAN_VALUES: Record<string, number> = {
  I: 1,
  V: 5,
  X: 10,
  L: 50,
  C: 100,
};

function romanToInt(s: string): number {
  let total = 0;
  for (let i = 0; i < s.length; i++) {
    const cur = ROMAN_VALUES[s[i]] ?? 0;
    const next = ROMAN_VALUES[s[i + 1]] ?? 0;
    total += cur < next ? -cur : cur;
  }
  return total;
}

function intToRoman(n: number): string {
  const map: [number, string][] = [
    [100, "C"],
    [90, "XC"],
    [50, "L"],
    [40, "XL"],
    [10, "X"],
    [9, "IX"],
    [5, "V"],
    [4, "IV"],
    [1, "I"],
  ];
  let out = "";
  for (const [v, s] of map) {
    while (n >= v) {
      out += s;
      n -= v;
    }
  }
  return out;
}

/* ------------------------------------------------------------------ */
/* Helper: cari item yang mencurigakan + BAB yang loncat               */
/* ------------------------------------------------------------------ */

function analyzeSections(points: SectionPoint[]) {
  const reasons = new Map<number, string>(); // index paragraf -> alasan
  const byNumber = new Map<number, SectionPoint[]>();
  const clean = (p: SectionPoint) => p.text.replace(/\n/g, " ").trim();

  for (const p of points) {
    const text = clean(p);
    const isAuto = p.confidence !== "manual"; // pilihan manual user tidak dicurigai

    if (p.type === "BAB") {
      if (isAuto && text.split(/\s+/).length > 8) {
        reasons.set(p.index, "teksnya panjang seperti kalimat, bukan judul");
      }
      const m = text.match(/^BAB\s+([IVXLC]+)\b/i);
      if (m) {
        const n = romanToInt(m[1].toUpperCase());
        byNumber.set(n, [...(byNumber.get(n) ?? []), p]);
      }
    }

    if (
      isAuto &&
      String(p.confidence).toLowerCase() === "rendah" &&
      !reasons.has(p.index)
    ) {
      reasons.set(p.index, "deteksi otomatis kurang yakin");
    }
  }

  // Duplikat nomor BAB: pertahankan kandidat terbaik, tandai sisanya
  const rank = (p: SectionPoint) => {
    const t = clean(p);
    return (
      (reasons.has(p.index) ? 100 : 0) +
      (t === t.toUpperCase() ? 0 : 10) +
      t.length / 1000
    );
  };
  for (const group of byNumber.values()) {
    if (group.length < 2) continue;
    [...group]
      .sort((a, b) => rank(a) - rank(b))
      .slice(1)
      .forEach((p) => {
        if (p.confidence !== "manual" && !reasons.has(p.index)) {
          reasons.set(p.index, "nomor BAB ini muncul lebih dari sekali");
        }
      });
  }

  // Nomor BAB yang loncat (misal ada I, II, IV tanpa III)
  const nums = [...byNumber.keys()];
  const max = nums.length ? Math.max(...nums) : 0;
  const missing: string[] = [];
  for (let n = 1; n <= max; n++) {
    if (!byNumber.has(n)) missing.push(`BAB ${intToRoman(n)}`);
  }

  return { reasons, missing };
}

export default function SkripsiKitTool() {
  const [step, setStep] = useState<Step>("upload");
  const [file, setFile] = useState<File | null>(null);
  const [detecting, setDetecting] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [detectResult, setDetectResult] = useState<DetectResponse | null>(null);
  const [sectionPoints, setSectionPoints] = useState<SectionPoint[]>([]);
  const [removedPoints, setRemovedPoints] = useState<SectionPoint[]>([]);
  const [showRemoved, setShowRemoved] = useState(false);
  const [summary, setSummary] = useState<SummaryItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [showAddModal, setShowAddModal] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedParaIndex, setSelectedParaIndex] = useState<number | null>(null);
  const [selectedType, setSelectedType] = useState<"BAB" | "BACK_MATTER">("BAB");
  const [generateToc, setGenerateToc] = useState(true);
  const [tocHeadings, setTocHeadings] = useState<TOCHeading[]>([]);
  const [showTocPreview, setShowTocPreview] = useState(false);
  const [showAddTocModal, setShowAddTocModal] = useState(false);
  const [tocSearchQuery, setTocSearchQuery] = useState("");
  const [selectedTocParaIndex, setSelectedTocParaIndex] = useState<number | null>(null);
  const [selectedTocLevel, setSelectedTocLevel] = useState<1 | 2 | 3>(2);
  const [customTocText, setCustomTocText] = useState("");

  const { reasons, missing } = useMemo(
    () => analyzeSections(sectionPoints),
    [sectionPoints],
  );

  function resetAll() {
    setStep("upload");
    setFile(null);
    setDetectResult(null);
    setSectionPoints([]);
    setRemovedPoints([]);
    setShowRemoved(false);
    setSummary([]);
    setError(null);
    setShowAddModal(false);
    setSearchQuery("");
    setSelectedParaIndex(null);
    setSelectedType("BAB");
    setGenerateToc(true);
    setTocHeadings([]);
    setShowTocPreview(false);
    setShowAddTocModal(false);
    setTocSearchQuery("");
    setSelectedTocParaIndex(null);
    setSelectedTocLevel(2);
    setCustomTocText("");
  }

  function handleAddTocHeading() {
    const trimmedText = customTocText.trim();
    if (!trimmedText) return;

    const newType =
      selectedTocLevel === 1
        ? "BAB"
        : selectedTocLevel === 2
          ? "SUBSECTION"
          : "SUBSUBSECTION";

    const newHeading: TOCHeading = {
      index: selectedTocParaIndex,
      text: trimmedText,
      level: selectedTocLevel,
      type: newType,
      manual: true,
    };

    setTocHeadings((prev) => {
      const updated = [...prev, newHeading];
      updated.sort(
        (a, b) =>
          (a.index ?? Number.MAX_SAFE_INTEGER) -
          (b.index ?? Number.MAX_SAFE_INTEGER),
      );
      return updated;
    });

    setShowAddTocModal(false);
    setSelectedTocParaIndex(null);
    setTocSearchQuery("");
    setCustomTocText("");
    setShowTocPreview(true);
  }

  function handleRemoveTocHeading(itemIdx: number) {
    setTocHeadings((prev) => prev.filter((_, idx) => idx !== itemIdx));
  }

  function handleAddPoint() {
    if (selectedParaIndex === null || !detectResult?.available_paragraphs) return;
    const targetPara = detectResult.available_paragraphs.find(
      (p) => p.index === selectedParaIndex,
    );
    if (!targetPara) return;

    const newPoint: SectionPoint = {
      index: targetPara.index,
      text: targetPara.text,
      type: selectedType,
      confidence: "manual",
    };

    setSectionPoints((prev) => {
      const updated = [...prev, newPoint];
      updated.sort((a, b) => a.index - b.index);
      return updated;
    });
    // Kalau paragraf ini sebelumnya dikecualikan, hapus dari daftar "dikecualikan"
    setRemovedPoints((prev) => prev.filter((p) => p.index !== newPoint.index));

    setShowAddModal(false);
    setSelectedParaIndex(null);
    setSearchQuery("");
  }

  async function handleDetect() {
    if (!file) return;
    setDetecting(true);
    setError(null);

    try {
      const formData = new FormData();
      formData.append("file", file);

      const res = await fetch(`${API_URL}/api/detect`, {
        method: "POST",
        body: formData,
      });

      if (!res.ok)
        throw new Error(
          "Gagal membaca struktur dokumen. Pastikan file .docx valid.",
        );

      const data: DetectResponse = await res.json();

      if (!data.section_points || data.section_points.length === 0) {
        setError(
          "Tidak ada BAB/Daftar Pustaka terdeteksi otomatis. Coba periksa format heading di dokumen kamu.",
        );
      }

      setDetectResult(data);
      setSectionPoints(data.section_points ?? []);
      setRemovedPoints([]);
      setShowRemoved(false);
      setTocHeadings(data.toc_headings ?? []);
      setStep("review");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Terjadi kesalahan tak terduga.",
      );
    } finally {
      setDetecting(false);
    }
  }

  // Mengeluarkan item dari penomoran. Teks di dokumen tidak berubah.
  function handleRemove(index: number) {
    const target = sectionPoints.find((p) => p.index === index);
    if (!target) return;
    setSectionPoints((prev) => prev.filter((p) => p.index !== index));
    setRemovedPoints((prev) =>
      [...prev, target].sort((a, b) => a.index - b.index),
    );
  }

  function handleRestore(index: number) {
    const target = removedPoints.find((p) => p.index === index);
    if (!target) return;
    setRemovedPoints((prev) => prev.filter((p) => p.index !== index));
    setSectionPoints((prev) => {
      if (prev.some((p) => p.index === index)) return prev;
      return [...prev, target].sort((a, b) => a.index - b.index);
    });
  }

  async function handleProcess() {
    if (!detectResult) return;
    setProcessing(true);
    setError(null);

    try {
      const formData = new FormData();
      formData.append("file_id", detectResult.file_id);
      formData.append("section_points", JSON.stringify(sectionPoints));
      formData.append("generate_toc", generateToc ? "true" : "false");
      if (generateToc) {
        formData.append("toc_headings", JSON.stringify(tocHeadings));
      }

      const res = await fetch(`${API_URL}/api/process`, {
        method: "POST",
        body: formData,
      });

      if (!res.ok) throw new Error("Gagal memproses dokumen.");

      const data = await res.json();
      setSummary(data.summary ?? []);
      setStep("done");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Terjadi kesalahan tak terduga.",
      );
    } finally {
      setProcessing(false);
    }
  }

  function handleDownloadAndFinish() {
    if (!detectResult) return;
    const downloadUrl = `${API_URL}/api/download/${detectResult.file_id}`;

    const a = document.createElement("a");
    a.href = downloadUrl;
    a.download = "skripsi_formatted.docx";
    document.body.appendChild(a);
    a.click();
    a.remove();

    resetAll();
  }

  return (
    <section id="tool" className="max-w-4xl mx-auto px-6 pb-10">
      <StepIndicator step={step} />

      {error && (
        <div className="mb-6 flex items-start gap-3 bg-red-50 border border-red-200 text-red-700 rounded-lg px-4 py-3 text-sm">
          <XCircle className="w-5 h-5 shrink-0 mt-0.5" />
          <p>{error}</p>
        </div>
      )}

      {step === "upload" && (
        <div className="bg-white border border-slate-200 rounded-2xl p-10 text-center">
          <h1 className="text-2xl font-bold text-center">
            Periksa Struktur Skripsimu
          </h1>
          <p className="text-center text-sm text-gray-500 mb-5">
            Periksa semua bagian sebelum di unduh.
          </p>
          <label
            htmlFor="file-upload"
            className="cursor-pointer flex flex-col items-center gap-4 py-10 border-2 border-dashed border-slate-200 rounded-xl hover:border-slate-300 hover:bg-slate-50 transition-colors"
          >
            <div className="w-14 h-14 rounded-full bg-slate-100 flex items-center justify-center">
              <Upload className="w-6 h-6 text-slate-500" />
            </div>
            <div>
              <p className="font-medium text-slate-900">
                {file ? file.name : "Klik untuk pilih file skripsi"}
              </p>
              <p className="text-sm text-slate-500 mt-1">
                Format .docx, maksimal 25MB
              </p>
            </div>
            <input
              id="file-upload"
              type="file"
              accept=".docx"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="hidden"
            />
          </label>

          <button
            onClick={handleDetect}
            disabled={!file || detecting}
            className="mt-6 inline-flex items-center gap-2 bg-slate-900 text-white px-6 py-2.5 rounded-lg font-medium text-sm hover:bg-slate-800 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
          >
            {detecting ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                Menganalisis struktur dokumen...
              </>
            ) : (
              <>
                <FileText className="w-4 h-4" />
                Deteksi Struktur BAB
              </>
            )}
          </button>
        </div>
      )}

      {step === "review" && detectResult && (
        <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden">
          <div className="px-6 py-5 border-b border-slate-100 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
            <div>
              <h2 className="font-semibold text-slate-900">
                {sectionPoints.length} bagian terdeteksi
                {reasons.size > 0 ? (
                  <span className="ml-2 text-amber-600">
                    · {reasons.size} perlu dicek
                  </span>
                ) : (
                  sectionPoints.length > 0 && (
                    <span className="ml-2 text-emerald-600 inline-flex items-center gap-1">
                      · <CheckCircle2 className="w-4 h-4" /> semua tampak sesuai
                    </span>
                  )
                )}
              </h2>
              <p className="text-sm text-slate-500 mt-1">
                Isi dokumenmu tidak diubah. Tombol &ldquo;Bukan judul&rdquo; hanya
                mengeluarkan item dari penomoran. Tambahkan BAB manual jika ada
                yang terlewat.
              </p>
            </div>
            <button
              type="button"
              onClick={() => {
                setShowAddModal(true);
                setSelectedParaIndex(null);
                setSearchQuery("");
              }}
              className="inline-flex items-center gap-1.5 self-start sm:self-auto px-3.5 py-2 text-xs font-semibold text-slate-700 bg-slate-100 hover:bg-slate-200 border border-slate-200 rounded-lg transition-colors"
            >
              <Plus className="w-4 h-4 text-slate-600" />
              Tambah BAB
            </button>
          </div>

          {missing.length > 0 && (
            <div className="px-6 py-3 bg-amber-50 border-b border-amber-100 flex items-start gap-2 text-xs text-amber-800">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
              <p>
                {missing.join(", ")} tidak ditemukan. Gunakan &ldquo;Tambah
                BAB&rdquo; jika bagian ini memang ada di dokumen.
              </p>
            </div>
          )}

          <ul className="divide-y divide-slate-100">
            {sectionPoints.map((point) => {
              const reason = reasons.get(point.index);
              return (
                <li
                  key={point.index}
                  className={`flex items-start justify-between gap-4 px-6 py-3.5 transition-colors ${reason ? "bg-amber-50/60" : "hover:bg-slate-50"
                    }`}
                >
                  <div className="min-w-0">
                    <p
                      className="text-sm font-medium text-slate-900 truncate"
                      title={point.text}
                    >
                      {point.text.replace(/\n/g, " ")}
                    </p>
                    <p className="text-xs text-slate-500 mt-0.5">
                      Dikenali sebagai {typeLabel[point.type]}
                      {point.confidence === "manual" && " · ditambahkan manual"}
                    </p>
                    {reason && (
                      <p className="text-xs text-amber-700 mt-1 flex items-center gap-1">
                        <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                        Kemungkinan bukan judul: {reason}
                      </p>
                    )}
                  </div>
                  <button
                    onClick={() => handleRemove(point.index)}
                    className={`shrink-0 px-2.5 py-1.5 text-xs font-medium rounded-md border transition-colors ${reason
                      ? "bg-red-500 border-amber-300 text-white hover:bg-red-700"
                      : "border-slate-200 bg-red-500 text-white hover:bg-red-700"
                      }`}
                  >
                    Hapus
                  </button>
                </li>
              );
            })}
            {sectionPoints.length === 0 && (
              <li className="px-6 py-8 text-center text-sm text-slate-400">
                Semua bagian dikecualikan. Gunakan &ldquo;Tambah BAB&rdquo; atau
                kembalikan item dari daftar di bawah.
              </li>
            )}
          </ul>

          {removedPoints.length > 0 && (
            <div className="border-t border-slate-100 px-6 py-3 text-xs">
              <button
                type="button"
                onClick={() => setShowRemoved((v) => !v)}
                className="text-slate-500 hover:text-slate-700 font-medium"
              >
                {showRemoved ? "Sembunyikan" : "Lihat"} yang dikecualikan (
                {removedPoints.length})
              </button>
              {showRemoved && (
                <ul className="mt-2 space-y-1.5">
                  {removedPoints.map((p) => (
                    <li
                      key={p.index}
                      className="flex items-center justify-between gap-3"
                    >
                      <span className="truncate text-slate-500 line-through">
                        {p.text.replace(/\n/g, " ")}
                      </span>
                      <button
                        type="button"
                        onClick={() => handleRestore(p.index)}
                        className="shrink-0 inline-flex items-center gap-1 text-blue-700 hover:underline"
                      >
                        <Undo2 className="w-3.5 h-3.5" /> Kembalikan
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          {/* Pengaturan Daftar Isi Otomatis */}
          <div className="border-t border-slate-100 p-6 bg-slate-50/50 space-y-4">
            <div className="flex items-start justify-between gap-4">
              <div className="flex items-start gap-3">
                <div className="w-8 h-8 rounded-lg bg-blue-100 text-blue-700 flex items-center justify-center shrink-0 mt-0.5">
                  <BookOpen className="w-4 h-4" />
                </div>
                <div>
                  <div className="flex items-center gap-2 flex-wrap">
                    <label
                      htmlFor="toggle-toc"
                      className="font-semibold text-sm text-slate-900 cursor-pointer"
                    >
                      Generate Daftar Isi Otomatis
                    </label>
                    <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 border border-blue-200">
                      {tocHeadings.length} heading dipilih
                    </span>
                  </div>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Otomatis membuat atau memperbarui halaman Daftar Isi dengan
                    hierarki BAB dan subbab berformat standar skripsi, tanpa
                    mengubah isi dokumen asli.
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-2.5 shrink-0 mt-0.5">
                {generateToc && (
                  <button
                    type="button"
                    onClick={() => {
                      setShowAddTocModal(true);
                      setSelectedTocParaIndex(null);
                      setTocSearchQuery("");
                      setCustomTocText("");
                      setSelectedTocLevel(2);
                    }}
                    className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-semibold text-blue-700 bg-blue-50 hover:bg-blue-100 border border-blue-200 rounded-lg transition-colors"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    Tambah Sub Bab
                  </button>
                )}
                <label className="relative inline-flex items-center cursor-pointer shrink-0">
                  <input
                    id="toggle-toc"
                    type="checkbox"
                    checked={generateToc}
                    onChange={(e) => setGenerateToc(e.target.checked)}
                    className="sr-only peer"
                  />
                  <div className="w-11 h-6 bg-slate-200 peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-0.5 after:left-0.5 after:bg-white after:border-slate-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-blue-600"></div>
                </label>
              </div>
            </div>

            {generateToc && (
              <div className="space-y-3 pt-1">
                {/* Catatan sinkronisasi Word */}
                <div className="flex items-start gap-2.5 p-3 text-xs rounded-xl bg-blue-50/70 border border-blue-100 text-blue-800">
                  <Info className="w-4 h-4 shrink-0 text-blue-600 mt-0.5" />
                  <p>
                    Daftar Isi disematkan menggunakan Microsoft Word native TOC
                    field dan mempertahankan format isi asli skripsi. Jika ada
                    subbab yang terlewat, klik <strong>Tambah Sub Bab</strong> di
                    atas.
                  </p>
                </div>

                {/* Accordion Preview & Edit Heading Daftar Isi */}
                {tocHeadings.length > 0 && (
                  <div className="border border-slate-200 rounded-xl bg-white overflow-hidden text-xs">
                    <button
                      type="button"
                      onClick={() => setShowTocPreview(!showTocPreview)}
                      className="w-full flex items-center justify-between px-4 py-2.5 bg-slate-50 hover:bg-slate-100 text-slate-700 font-medium transition-colors"
                    >
                      <span>
                        Preview &amp; Edit Struktur Daftar Isi ({tocHeadings.length})
                      </span>
                      {showTocPreview ? (
                        <ChevronUp className="w-4 h-4 text-slate-500" />
                      ) : (
                        <ChevronDown className="w-4 h-4 text-slate-500" />
                      )}
                    </button>
                    {showTocPreview && (
                      <ul className="max-h-60 overflow-y-auto divide-y divide-slate-100 p-2">
                        {tocHeadings.map((h, i) => (
                          <li
                            key={`${h.index ?? "manual"}-${i}`}
                            className="py-1.5 px-2 flex items-center justify-between gap-2 hover:bg-slate-50 rounded"
                            style={{ paddingLeft: `${(h.level - 1) * 16 + 8}px` }}
                          >
                            <div className="flex items-center gap-2 min-w-0">
                              <span
                                className={`text-[10px] font-mono px-1.5 py-0.2 rounded border shrink-0 ${h.level === 1
                                  ? "bg-purple-50 text-purple-700 border-purple-200 font-semibold"
                                  : h.level === 2
                                    ? "bg-slate-100 text-slate-700 border-slate-200"
                                    : "bg-gray-50 text-gray-500 border-gray-200"
                                  }`}
                              >
                                L{h.level}
                              </span>
                              {h.manual && (
                                <span className="text-[10px] font-medium px-1.5 py-0.2 rounded bg-blue-50 text-blue-700 border border-blue-200 shrink-0">
                                  Manual
                                </span>
                              )}
                              <span className="truncate text-slate-800">
                                {h.text}
                              </span>
                            </div>
                            <button
                              type="button"
                              onClick={() => handleRemoveTocHeading(i)}
                              className="shrink-0 p-1 text-slate-400 hover:text-red-600 hover:bg-red-50 rounded transition-colors"
                              aria-label="Hapus dari Daftar Isi"
                              title="Hapus dari Daftar Isi"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>

          <div className="px-6 py-4 bg-slate-50 border-t border-slate-100 flex items-center justify-between">
            <button
              onClick={resetAll}
              className="text-sm text-slate-500 hover:text-slate-700"
            >
              Batal, mulai ulang
            </button>
            <button
              onClick={handleProcess}
              disabled={processing || sectionPoints.length === 0}
              className="inline-flex items-center gap-2 bg-slate-900 text-white px-5 py-2.5 rounded-lg font-medium text-sm hover:bg-slate-800 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
            >
              {processing ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Memproses dokumen...
                </>
              ) : (
                <>
                  <CheckCircle2 className="w-4 h-4" />
                  Proses Sekarang
                </>
              )}
            </button>
          </div>
        </div>
      )}

      {/* Modal Tambah Titik BAB Manual */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-sm animate-fade-in">
          <div className="bg-white rounded-2xl shadow-xl border border-slate-200 max-w-lg w-full p-6 space-y-4">
            <div className="flex items-start justify-between">
              <div>
                <h3 className="text-lg font-semibold text-slate-900">
                  Tambah Titik BAB Manual
                </h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  Pilih judul BAB atau paragraf pemisah dari dokumen yang
                  terlewat oleh deteksi.
                </p>
              </div>
              <button
                onClick={() => setShowAddModal(false)}
                className="text-slate-400 hover:text-slate-600 p-1 rounded-lg"
                aria-label="Tutup"
              >
                <XCircle className="w-5 h-5" />
              </button>
            </div>

            {/* Tipe Section */}
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1.5">
                Tipe Bagian
              </label>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setSelectedType("BAB")}
                  className={`px-3 py-2 text-xs font-medium rounded-lg border text-left transition-colors ${selectedType === "BAB"
                    ? "border-blue-500 bg-blue-50 text-blue-700"
                    : "border-slate-200 text-slate-600 hover:bg-slate-50"
                    }`}
                >
                  <span className="font-semibold block">BAB</span>
                  <span className="text-[11px] opacity-75">
                    Halaman 1 bawah, lanjut kanan atas
                  </span>
                </button>
                <button
                  type="button"
                  onClick={() => setSelectedType("BACK_MATTER")}
                  className={`px-3 py-2 text-xs font-medium rounded-lg border text-left transition-colors ${selectedType === "BACK_MATTER"
                    ? "border-blue-500 bg-blue-50 text-blue-700"
                    : "border-slate-200 text-slate-600 hover:bg-slate-50"
                    }`}
                >
                  <span className="font-semibold block">Lampiran / Pustaka</span>
                  <span className="text-[11px] opacity-75">
                    Format bagian akhir skripsi
                  </span>
                </button>
              </div>
            </div>

            {/* Pencarian Paragraf */}
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1.5">
                Cari & Pilih Judul / Paragraf Dokumen
              </label>
              <div className="relative mb-2">
                <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="text"
                  placeholder="Ketik kata kunci, misal: 'BAB II' atau 'TINJAUAN'..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="w-full pl-9 pr-3 py-2 text-xs border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                />
              </div>

              {/* Daftar kandidat paragraf */}
              <div className="max-h-60 overflow-y-auto border border-slate-200 rounded-lg divide-y divide-slate-100">
                {(() => {
                  const existingIndices = new Set(
                    sectionPoints.map((p) => p.index),
                  );
                  const candidates = (detectResult?.available_paragraphs ?? []).filter(
                    (p) =>
                      !existingIndices.has(p.index) &&
                      (!searchQuery.trim() ||
                        p.text.toLowerCase().includes(searchQuery.toLowerCase()) ||
                        p.style.toLowerCase().includes(searchQuery.toLowerCase())),
                  );

                  if (candidates.length === 0) {
                    return (
                      <div className="p-4 text-center text-xs text-slate-400">
                        {searchQuery
                          ? "Tidak ada paragraf yang cocok."
                          : "Semua paragraf sudah ada di daftar."}
                      </div>
                    );
                  }

                  return candidates.map((p) => {
                    const isSelected = selectedParaIndex === p.index;
                    return (
                      <div
                        key={p.index}
                        onClick={() => setSelectedParaIndex(p.index)}
                        className={`p-2.5 text-xs cursor-pointer transition-colors ${isSelected
                          ? "bg-blue-50 text-blue-900 border-l-4 border-blue-600"
                          : "hover:bg-slate-50 text-slate-700"
                          }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-medium truncate">{p.text}</span>
                          <span className="text-[10px] text-slate-400 bg-slate-100 px-1.5 py-0.5 rounded shrink-0">
                            {p.style}
                          </span>
                        </div>
                      </div>
                    );
                  });
                })()}
              </div>
            </div>

            {/* Aksi Modal */}
            <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100">
              <button
                type="button"
                onClick={() => setShowAddModal(false)}
                className="px-4 py-2 text-xs font-medium text-slate-600 hover:text-slate-800"
              >
                Batal
              </button>
              <button
                type="button"
                disabled={selectedParaIndex === null}
                onClick={handleAddPoint}
                className="px-4 py-2 text-xs font-medium bg-blue-600 hover:bg-blue-700 text-white rounded-lg disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
              >
                Tambahkan ke Daftar
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Modal Tambah Sub Bab / Entri Daftar Isi Manual */}
      {showAddTocModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-sm animate-fade-in">
          <div className="bg-white rounded-2xl shadow-xl border border-slate-200 max-w-lg w-full p-6 space-y-4">
            <div className="flex items-start justify-between">
              <div>
                <h3 className="text-lg font-semibold text-slate-900">
                  Tambah Sub Bab Manual ke Daftar Isi
                </h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  Pilih judul atau subbab dari dokumen yang terlewat oleh
                  deteksi otomatis.
                </p>
              </div>
              <button
                onClick={() => setShowAddTocModal(false)}
                className="text-slate-400 hover:text-slate-600 p-1 rounded-lg"
                aria-label="Tutup"
              >
                <XCircle className="w-5 h-5" />
              </button>
            </div>

            {/* Level Hierarki */}
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1.5">
                Level Hierarki di Daftar Isi
              </label>
              <div className="grid grid-cols-3 gap-2">
                <button
                  type="button"
                  onClick={() => setSelectedTocLevel(1)}
                  className={`px-3 py-2 text-xs font-medium rounded-lg border text-left transition-colors ${selectedTocLevel === 1
                    ? "border-blue-500 bg-blue-50 text-blue-700"
                    : "border-slate-200 text-slate-600 hover:bg-slate-50"
                    }`}
                >
                  <span className="font-semibold block">Level 1</span>
                  <span className="text-[11px] opacity-75">BAB / Halaman</span>
                </button>
                <button
                  type="button"
                  onClick={() => setSelectedTocLevel(2)}
                  className={`px-3 py-2 text-xs font-medium rounded-lg border text-left transition-colors ${selectedTocLevel === 2
                    ? "border-blue-500 bg-blue-50 text-blue-700"
                    : "border-slate-200 text-slate-600 hover:bg-slate-50"
                    }`}
                >
                  <span className="font-semibold block">Level 2</span>
                  <span className="text-[11px] opacity-75">Sub Bab (A., 1.1)</span>
                </button>
                <button
                  type="button"
                  onClick={() => setSelectedTocLevel(3)}
                  className={`px-3 py-2 text-xs font-medium rounded-lg border text-left transition-colors ${selectedTocLevel === 3
                    ? "border-blue-500 bg-blue-50 text-blue-700"
                    : "border-slate-200 text-slate-600 hover:bg-slate-50"
                    }`}
                >
                  <span className="font-semibold block">Level 3</span>
                  <span className="text-[11px] opacity-75">Sub-Sub (1., 1.1.1)</span>
                </button>
              </div>
            </div>

            {/* Pencarian Paragraf */}
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1.5">
                Cari &amp; Pilih Judul Sub Bab dari Dokumen
              </label>
              <div className="relative mb-2">
                <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                <input
                  type="text"
                  placeholder="Ketik judul subbab yang terlewat, misal: 'Latar Belakang'..."
                  value={tocSearchQuery}
                  onChange={(e) => setTocSearchQuery(e.target.value)}
                  className="w-full pl-9 pr-3 py-2 text-xs border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                />
              </div>

              <div className="max-h-52 overflow-y-auto border border-slate-200 rounded-lg divide-y divide-slate-100">
                {(() => {
                  const existingTocIndices = new Set(
                    tocHeadings
                      .map((h) => h.index)
                      .filter((idx): idx is number => typeof idx === "number"),
                  );
                  const candidates = (detectResult?.available_paragraphs ?? []).filter(
                    (p) => {
                      const targetIdx = p.toc_index ?? p.index;
                      const labelText = p.display_text ?? p.text;
                      return (
                        !existingTocIndices.has(targetIdx) &&
                        (!tocSearchQuery.trim() ||
                          labelText
                            .toLowerCase()
                            .includes(tocSearchQuery.toLowerCase()) ||
                          p.text
                            .toLowerCase()
                            .includes(tocSearchQuery.toLowerCase()) ||
                          p.style
                            .toLowerCase()
                            .includes(tocSearchQuery.toLowerCase()))
                      );
                    },
                  );

                  if (candidates.length === 0) {
                    return (
                      <div className="p-4 text-center text-xs text-slate-400">
                        {tocSearchQuery
                          ? "Tidak ada paragraf yang cocok."
                          : "Semua paragraf sudah ada di Daftar Isi."}
                      </div>
                    );
                  }

                  return candidates.map((p) => {
                    const targetIdx = p.toc_index ?? p.index;
                    const labelText = p.display_text ?? p.text;
                    const isSelected = selectedTocParaIndex === targetIdx;
                    return (
                      <div
                        key={`toc-cand-${p.index}-${targetIdx}`}
                        onClick={() => {
                          setSelectedTocParaIndex(targetIdx);
                          setCustomTocText(labelText);
                        }}
                        className={`p-2.5 text-xs cursor-pointer transition-colors ${isSelected
                          ? "bg-blue-50 text-blue-900 border-l-4 border-blue-600"
                          : "hover:bg-slate-50 text-slate-700"
                          }`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-medium truncate">{labelText}</span>
                          <span className="text-[10px] text-slate-400 bg-slate-100 px-1.5 py-0.5 rounded shrink-0">
                            {p.style}
                          </span>
                        </div>
                      </div>
                    );
                  });
                })()}
              </div>
            </div>

            {/* Edit Teks Tampilan */}
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">
                Teks yang Ditampilkan di Daftar Isi (otomatis terisi saat memilih
                paragraf, atau ketik manual)
              </label>
              <input
                type="text"
                value={customTocText}
                onChange={(e) => setCustomTocText(e.target.value)}
                placeholder="Misal: C. Rumusan Masalah"
                className="w-full px-3 py-2 text-xs border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent"
              />
            </div>

            {/* Aksi Modal */}
            <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-100">
              <button
                type="button"
                onClick={() => setShowAddTocModal(false)}
                className="px-4 py-2 text-xs font-medium text-slate-600 hover:text-slate-800"
              >
                Batal
              </button>
              <button
                type="button"
                disabled={!customTocText.trim()}
                onClick={handleAddTocHeading}
                className="px-4 py-2 text-xs font-medium bg-blue-600 hover:bg-blue-700 text-white rounded-lg disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
              >
                Tambahkan ke Daftar Isi
              </button>
            </div>
          </div>
        </div>
      )}

      {step === "done" && (
        <div className="space-y-4">
          <div className="bg-emerald-50 border border-emerald-200 rounded-xl px-5 py-4 flex items-center gap-3">
            <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0" />
            <p className="text-sm text-emerald-800">
              Dokumen berhasil diformat. Berikut ringkasan penomoran yang
              diterapkan.
            </p>
          </div>

          <div className="bg-white border border-slate-200 rounded-2xl overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-100">
              <span className="text-sm font-medium text-slate-700">
                Ringkasan Format
              </span>
            </div>
            <ul className="divide-y divide-slate-100">
              {summary.map((item, i) => (
                <li key={i} className="px-6 py-4">
                  <p className="text-sm font-medium text-slate-900">
                    {item.label}
                  </p>
                  <p className="text-sm text-slate-500 mt-0.5">{item.format}</p>
                </li>
              ))}
            </ul>
          </div>

          <div className="flex items-center justify-between">
            <button
              onClick={resetAll}
              className="text-sm text-slate-500 hover:text-slate-700"
            >
              Proses file lain
            </button>
            <button
              onClick={handleDownloadAndFinish}
              className="inline-flex items-center gap-2 bg-emerald-600 text-white px-6 py-2.5 rounded-lg font-medium text-sm hover:bg-emerald-700 transition-colors"
            >
              <Download className="w-4 h-4" />
              Download Hasil (.docx)
            </button>
          </div>
        </div>
      )}
    </section>
  );
}