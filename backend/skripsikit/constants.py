import re

KNOWN_CHAPTER_KEYWORDS = [
    'PENDAHULUAN',
    'KERANGKA TEORITIS', 'KAJIAN TEORI', 'KAJIAN TEORETIS', 'LANDASAN TEORI', 'TINJAUAN PUSTAKA',
    'METODE PENELITIAN', 'METODOLOGI PENELITIAN',
    'HASIL PENELITIAN DAN PEMBAHASAN', 'HASIL DAN PEMBAHASAN', 'PEMBAHASAN',
    'PENUTUP', 'KESIMPULAN DAN SARAN', 'KESIMPULAN',
]

ALLOWED_PRELIMINARY_TOC_KEYWORDS = [
    'HALAMAN SAMPUL', 'HALAMAN JUDUL', 'SKRIPSI',
    'NOTA DINAS PEMBIMBING', 'NOTA DINAS',
    'PERSETUJUAN PEMBIMBING', 'LEMBAR PERSETUJUAN',
    'HALAMAN PENGESAHAN', 'LEMBAR PENGESAHAN', 'PENGESAHAN SKRIPSI', 'PENGESAHAN',
    'HALAMAN PERNYATAAN', 'SURAT PERNYATAAN KEASLIAN', 'SURAT PERNYATAAN', 'PERNYATAAN KEASLIAN', 'PERNYATAAN',
    'HALAMAN MOTTO', 'MOTTO',
    'HALAMAN PERSEMBAHAN', 'LEMBAR PERSEMBAHAN', 'PERSEMBAHAN',
    'ABSTRAK', 'ABSTRACT', 'ABSTACT', 'RINGKASAN',
    'KATA PENGANTAR', 'PRAKATA',
    'DAFTAR ISI', 'TABLE OF CONTENTS',
    'DAFTAR TABEL', 'DAFTAR GAMBAR', 'DAFTAR LAMPIRAN',
    'DAFTAR SINGKATAN', 'DAFTAR ISTILAH', 'DAFTAR SIMBOL', 'DAFTAR NOTASI',
]

EXCLUDED_FRONT_MATTER_KEYWORDS = [
    'JUDUL SKRIPSI', 'JUDUL',
    'OLEH', 'DISUSUN OLEH', 'DIAJUKAN OLEH',
]

# Alias untuk backwards compatibility
KNOWN_PRELIMINARY_KEYWORDS = ALLOWED_PRELIMINARY_TOC_KEYWORDS

KNOWN_BACK_MATTER_KEYWORDS = [
    'DAFTAR PUSTAKA', 'DAFTAR REFERENSI', 'BIBLIOGRAPHY',
    'LAMPIRAN', 'LAMPIRAN-LAMPIRAN', 'APPENDIX', 'ATTACHMENT',
]

BAB_PATTERN = re.compile(
    r'^BAB\s+([IVXLCDM]+|\d{1,2}|SATU|DUA|TIGA|EMPAT|LIMA|ENAM|TUJUH|DELAPAN|SEMBILAN|SEPULUH)\b[\.:\-\s]*',
    re.IGNORECASE
)

NUMBERED_SUBSECTION_PATTERN = re.compile(
    r'^(\d{1,2}\.\d{1,2})(?:[\.:\-\s]+|\s+)([A-Za-z].+)$'
)
NUMBERED_SUBSUBSECTION_PATTERN = re.compile(
    r'^(\d{1,2}\.\d{1,2}\.\d{1,2})(?:[\.:\-\s]+|\s+)([A-Za-z].+)$'
)
LETTERED_SUBSECTION_PATTERN = re.compile(
    r'^([A-Z])[\.\)]\s+([A-Za-z].+)$'
)
NUMBERED_ITEM_HEADING_PATTERN = re.compile(
    r'^(\d{1,2})[\.\)]\s+([A-Za-z].+)$'
)

CAPTION_PATTERN = re.compile(
    r'^(?:Tabel|Table|Gambar|Figure|Bagan|Grafik|Foto|Diagram|Peta|Lampiran)\s+\d+',
    re.IGNORECASE
)

TOC_LINE_PATTERN = re.compile(
    r'(\t|\.{3,})\s*([0-9]+|[ivxlcdm]+)\s*$',
    re.IGNORECASE
)

# Style yang TIDAK boleh ikut fallback deteksi BAB manual (Pass 2),
# karena isinya daftar isi/sub-konten, bukan heading section asli.
EXCLUDED_STYLES_FOR_FALLBACK = {
    'toc 1', 'toc 2', 'toc 3', 'toc 4', 'toc 5', 'toc 6',
    'table of figures', 'Caption',
}

# Urutan elemen sectPr sesuai spesifikasi OOXML (WAJIB, tidak boleh diacak)
SECTPR_CHILD_ORDER_TAGS = [
    'headerReference', 'footerReference', 'footnotePr', 'endnotePr',
    'type', 'pgSz', 'pgMar', 'paperSrc', 'pgBorders',
    'lnNumType', 'pgNumType', 'cols', 'formProt', 'vAlign',
    'noEndnote', 'titlePg', 'textDirection', 'bidi',
    'rtlGutter', 'docGrid', 'printerSettings', 'sectPrChange',
]
