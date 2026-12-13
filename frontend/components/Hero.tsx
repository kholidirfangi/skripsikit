import { Wand2, ShieldCheck, ListChecks } from "lucide-react";

const points = [
  {
    icon: Wand2,
    title: "Deteksi struktur otomatis",
    desc: "SkripsiKit mengenali bagian BAB, Daftar Pustaka, dan Lampiran dari dokumen Word kamu.",
  },
  {
    icon: ListChecks,
    title: "Periksa sebelum diproses",
    desc: "Kamu bisa meninjau dan mengoreksi hasil deteksi agar penomoran dan daftar isi sesuai dengan struktur skripsimu.",
  },
  {
    icon: ShieldCheck,
    title: "Penomoran lebih teratur",
    desc: "Atur angka Romawi untuk halaman awal dan angka Arab mulai BAB I, lengkap dengan posisi nomor halaman otomatis.",
  },
];

export default function Hero() {
  return (
    <section className="max-w-4xl mx-auto px-4 sm:px-6 pt-10 sm:pt-14 pb-8 sm:pb-10 text-center">
      <h2 className="text-3xl sm:text-4xl md:text-5xl font-bold text-slate-900 tracking-tight leading-tight text-balance">
        Fokus Menulis Skripsi,{" "}
        <span className="block pb-1 bg-linear-to-r from-blue-600 to-emerald-500 bg-clip-text text-transparent">
          Bukan Mengurus Format.
        </span>
      </h2>

      <p className="mt-4 text-sm sm:text-base text-slate-500 max-w-xl mx-auto leading-relaxed text-pretty">
        Upload file Word Skripsimu, biarkan SkripsiKit membantu mengatur nomor
        halaman dan daftar isi secara otomatis. Lebih praktis, hemat waktu, dan
        tanpa perlu mengatur semuanya dari awal.
      </p>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-3 sm:gap-4 mt-8 sm:mt-10 text-left">
        {points.map(({ icon: Icon, title, desc }) => (
          <div
            key={title}
            className="flex items-start gap-3 md:block bg-white border border-slate-200 rounded-xl p-4 sm:p-5"
          >
            <Icon
              className="w-6 h-6 md:w-7 md:h-7 shrink-0 text-slate-700 md:mb-2"
              aria-hidden="true"
            />
            <div className="min-w-0">
              <p className="text-base font-medium text-slate-900">{title}</p>
              <p className="text-sm text-slate-500 mt-1 leading-relaxed">{desc}</p>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}
