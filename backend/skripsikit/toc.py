import copy
import re
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt
from docx.text.paragraph import Paragraph

from .constants import (
    BAB_PATTERN,
    KNOWN_CHAPTER_KEYWORDS,
    ALLOWED_PRELIMINARY_TOC_KEYWORDS,
    EXCLUDED_FRONT_MATTER_KEYWORDS,
    KNOWN_PRELIMINARY_KEYWORDS,
    KNOWN_BACK_MATTER_KEYWORDS,
    EXCLUDED_STYLES_FOR_FALLBACK,
    CAPTION_PATTERN,
    NUMBERED_SUBSECTION_PATTERN,
    NUMBERED_SUBSUBSECTION_PATTERN,
    LETTERED_SUBSECTION_PATTERN,
    NUMBERED_ITEM_HEADING_PATTERN,
    TOC_LINE_PATTERN,
)

ROMAN_NUMERALS = [
    (1000, "m"), (900, "cm"), (500, "d"), (400, "cd"),
    (100, "c"), (90, "xc"), (50, "l"), (40, "xl"),
    (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")
]

HEADING_STYLE_PATTERN = re.compile(r'^(?:heading|judul)\s*([1-3])\b', re.IGNORECASE)

NON_HEADING_STYLE_PREFIXES = (
    'toc', 'table of figures', 'caption', 'footnote', 'endnote', 'header', 'footer',
)

DEGREE_SUFFIXES = {
    'pd', 'pd.i', 'ag', 'sos', 'sos.i', 'si', 'kom', 'hum', 'ak', 'psi',
    'kes', 'kep', 'farm', 'fil', 'th', 'e', 'm', 'h', 't', 'sc', 'eng', 'ed',
}


def int_to_roman(n: int) -> str:
    """Konversi integer ke angka Romawi huruf kecil (i, ii, iii, dst)."""
    if n <= 0:
        return "i"
    result = []
    for val, num in ROMAN_NUMERALS:
        while n >= val:
            result.append(num)
            n -= val
    return "".join(result)


def _format_list_counter(val: int, num_fmt: str) -> str:
    """Format nilai counter numbering OOXML menjadi representasi teks (A, B, 1, a, i, dst)."""
    if num_fmt == 'decimal':
        return str(val)
    if num_fmt == 'upperLetter':
        res = ''
        v = max(val, 1)
        while v > 0:
            v, rem = divmod(v - 1, 26)
            res = chr(65 + rem) + res
        return res
    if num_fmt == 'lowerLetter':
        return _format_list_counter(val, 'upperLetter').lower()
    if num_fmt == 'upperRoman':
        return int_to_roman(val).upper()
    if num_fmt == 'lowerRoman':
        return int_to_roman(val)
    if num_fmt in ('bullet', 'none'):
        return ''
    return str(val)


def _get_effective_num_ref(para):
    """
    Mengembalikan (numId, ilvl, source_numPr_element) untuk paragraf,
    baik dari <w:numPr> langsung di <w:pPr> maupun warisan dari rantai style paragraf.
    """
    pPr = para._element.find(qn('w:pPr'))
    if pPr is not None:
        numPr = pPr.find(qn('w:numPr'))
        if numPr is not None:
            n_el = numPr.find(qn('w:numId'))
            i_el = numPr.find(qn('w:ilvl'))
            num_id = n_el.get(qn('w:val')) if n_el is not None else None
            ilvl = int(i_el.get(qn('w:val'))) if i_el is not None else 0
            if num_id and num_id != '0':
                return num_id, ilvl, numPr
            return None

    st = para.style
    while st is not None:
        st_pPr = st._element.find(qn('w:pPr'))
        if st_pPr is not None:
            numPr = st_pPr.find(qn('w:numPr'))
            if numPr is not None:
                n_el = numPr.find(qn('w:numId'))
                i_el = numPr.find(qn('w:ilvl'))
                num_id = n_el.get(qn('w:val')) if n_el is not None else None
                ilvl = int(i_el.get(qn('w:val'))) if i_el is not None else 0
                if num_id and num_id != '0':
                    return num_id, ilvl, numPr
                return None
        st = st.base_style
    return None


def build_paragraph_list_labels(doc, all_paras=None):
    """
    Menghitung label penomoran otomatis Word (<w:numPr> / numbering.xml)
    untuk setiap paragraf sesuai urutan dokumen, sehingga subbab dengan
    awalan otomatis (misal 'A.', 'B.', '1.') tampil akurat di Daftar Isi.
    """
    if all_paras is None:
        all_paras = iter_all_paragraphs(doc)

    try:
        numbering_part = doc.part.numbering_part
    except Exception:
        numbering_part = None

    if numbering_part is None:
        return {}

    el = numbering_part.element
    abstract_map = {}
    for abs_num in el.findall(qn('w:abstractNum')):
        abs_id = abs_num.get(qn('w:abstractNumId'))
        lvls = {}
        for lvl in abs_num.findall(qn('w:lvl')):
            ilvl = int(lvl.get(qn('w:ilvl')))
            nf = lvl.find(qn('w:numFmt'))
            lt = lvl.find(qn('w:lvlText'))
            st = lvl.find(qn('w:start'))
            lr = lvl.find(qn('w:lvlRestart'))
            lvls[ilvl] = {
                'numFmt': nf.get(qn('w:val')) if nf is not None else 'decimal',
                'lvlText': lt.get(qn('w:val')) if lt is not None else '',
                'start': int(st.get(qn('w:val'))) if st is not None else 1,
                'lvlRestart': int(lr.get(qn('w:val'))) if lr is not None else None,
            }
        abstract_map[abs_id] = lvls

    num_map = {}
    for num in el.findall(qn('w:num')):
        num_id = num.get(qn('w:numId'))
        abs_ref = num.find(qn('w:abstractNumId'))
        abs_id = abs_ref.get(qn('w:val')) if abs_ref is not None else None
        overrides = {}
        for ov in num.findall(qn('w:lvlOverride')):
            ov_ilvl = int(ov.get(qn('w:ilvl')))
            so = ov.find(qn('w:startOverride'))
            lvl_ov = ov.find(qn('w:lvl'))
            entry = {'startOverride': int(so.get(qn('w:val'))) if so is not None else None}
            if lvl_ov is not None:
                nf = lvl_ov.find(qn('w:numFmt'))
                lt = lvl_ov.find(qn('w:lvlText'))
                st = lvl_ov.find(qn('w:start'))
                lr = lvl_ov.find(qn('w:lvlRestart'))
                entry['lvl'] = {
                    'numFmt': nf.get(qn('w:val')) if nf is not None else None,
                    'lvlText': lt.get(qn('w:val')) if lt is not None else None,
                    'start': int(st.get(qn('w:val'))) if st is not None else None,
                    'lvlRestart': int(lr.get(qn('w:val'))) if lr is not None else None,
                }
            overrides[ov_ilvl] = entry
        num_map[num_id] = {'abs_id': abs_id, 'overrides': overrides}

    def get_lvl_def(nm, abs_lvls, lv):
        base = dict(abs_lvls.get(lv, {'numFmt': 'decimal', 'lvlText': '', 'start': 1, 'lvlRestart': None}))
        ov = nm['overrides'].get(lv, {})
        if 'lvl' in ov:
            for k, v in ov['lvl'].items():
                if v is not None:
                    base[k] = v
        if ov.get('startOverride') is not None:
            base['start'] = ov['startOverride']
        return base

    counters = {}
    labels = {}
    for idx, p in enumerate(all_paras):
        ref = _get_effective_num_ref(p)
        if not ref:
            continue
        num_id, ilvl, _ = ref
        nm = num_map.get(num_id)
        if not nm:
            continue
        abs_lvls = abstract_map.get(nm['abs_id'], {})
        if num_id not in counters:
            counters[num_id] = {}

        if ilvl not in counters[num_id]:
            ldef = get_lvl_def(nm, abs_lvls, ilvl)
            counters[num_id][ilvl] = ldef['start']
        else:
            counters[num_id][ilvl] += 1

        for deeper in list(counters[num_id].keys()):
            if deeper > ilvl:
                ddef = get_lvl_def(nm, abs_lvls, deeper)
                restart_lvl = ddef.get('lvlRestart')
                if restart_lvl is None or (restart_lvl != 0 and ilvl < restart_lvl) or ilvl == deeper - 1:
                    del counters[num_id][deeper]

        ldef = get_lvl_def(nm, abs_lvls, ilvl)
        fmt = ldef['numFmt']
        if fmt in ('bullet', 'none'):
            continue

        out = ldef['lvlText'] or f'%{ilvl + 1}.'
        for lv_idx in range(1, 10):
            placeholder = f'%{lv_idx}'
            if placeholder in out:
                lv0 = lv_idx - 1
                lk_def = get_lvl_def(nm, abs_lvls, lv0)
                val_k = counters[num_id].get(lv0, lk_def['start'])
                out = out.replace(placeholder, _format_list_counter(val_k, lk_def['numFmt']))

        out = out.strip()
        if out:
            labels[idx] = {
                'label': out,
                'numFmt': fmt,
                'numId': num_id,
                'ilvl': ilvl,
            }
    return labels


def _lvl_rpr_is_bold(doc, num_id: str, ilvl: int) -> bool:
    """Memeriksa apakah definisi level pada numbering.xml memiliki properti bold (<w:b/>)."""
    try:
        numbering_part = doc.part.numbering_part
        if numbering_part is None:
            return False
        el = numbering_part.element
        abs_id = None
        for num in el.findall(qn('w:num')):
            if num.get(qn('w:numId')) == num_id:
                ref = num.find(qn('w:abstractNumId'))
                if ref is not None:
                    abs_id = ref.get(qn('w:val'))
                break
        if abs_id is None:
            return False
        for abs_num in el.findall(qn('w:abstractNum')):
            if abs_num.get(qn('w:abstractNumId')) == abs_id:
                for lvl in abs_num.findall(qn('w:lvl')):
                    if int(lvl.get(qn('w:ilvl'))) == ilvl:
                        rPr = lvl.find(qn('w:rPr'))
                        if rPr is not None:
                            b = rPr.find(qn('w:b'))
                            if b is not None and b.get(qn('w:val'), '1') not in ('0', 'false'):
                                return True
                break
    except Exception:
        pass
    return False


def _has_bold_formatting(para) -> bool:
    """Memeriksa apakah teks utama paragraf dicetak tebal (pada run >=70% karakter, pPr/rPr, atau style)."""
    runs_with_text = [r for r in para.runs if r.text.strip()]
    if runs_with_text:
        total_chars = sum(len(r.text.strip()) for r in runs_with_text)
        bold_chars = sum(len(r.text.strip()) for r in runs_with_text if r.bold is True)
        explicit_unbold_chars = sum(len(r.text.strip()) for r in runs_with_text if r.bold is False)
        if total_chars > 0 and bold_chars / total_chars >= 0.7:
            return True
        if total_chars > 0 and explicit_unbold_chars / total_chars > 0.5:
            return False

    pPr = para._element.find(qn('w:pPr'))
    if pPr is not None:
        rPr = pPr.find(qn('w:rPr'))
        if rPr is not None:
            b = rPr.find(qn('w:b'))
            if b is not None and b.get(qn('w:val'), '1') not in ('0', 'false'):
                return True

    st = para.style
    while st is not None:
        if st.font and st.font.bold is True:
            return True
        if st.font and st.font.bold is False:
            return False
        st = st.base_style
    return False


def _is_non_heading_style(style_name: str, xml_style: str) -> bool:
    """Memeriksa apakah paragraf memakai style non-heading (footnote, caption, toc, header/footer)."""
    s1 = (style_name or '').lower()
    s2 = (xml_style or '').lower()
    return any(s1.startswith(pfx) or s2.startswith(pfx) for pfx in NON_HEADING_STYLE_PREFIXES)


def enable_word_update_fields(doc):
    """
    Menambahkan <w:updateFields w:val="true"/> ke settings.xml dokumen
    agar Microsoft Word secara otomatis meng-update TOC dan field nomor halaman
    saat dokumen dibuka oleh pengguna.
    """
    try:
        settings_el = doc.settings.element
        update_fields = settings_el.find(qn('w:updateFields'))
        if update_fields is None:
            update_fields = OxmlElement('w:updateFields')
            update_fields.set(qn('w:val'), 'true')
            settings_el.append(update_fields)
        else:
            update_fields.set(qn('w:val'), 'true')
    except Exception:
        pass


def _get_tab_stop_pos(doc) -> int:
    """
    Menghitung posisi tab stop kanan untuk titik-titik (dot leader)
    berdasarkan margin section pertama dokumen (dalam satuan dxa / twips).
    Default fallback: 9350 dxa (~6.5 inch).
    """
    try:
        if doc.sections:
            sec = doc.sections[0]
            width_pt = sec.page_width.pt
            left_pt = sec.left_margin.pt if sec.left_margin else 72.0
            right_pt = sec.right_margin.pt if sec.right_margin else 72.0
            content_width_dxa = int((width_pt - left_pt - right_pt) * 20)
            if 6000 <= content_width_dxa <= 12000:
                return content_width_dxa
    except Exception:
        pass
    return 9350


def iter_all_paragraphs(doc):
    """
    Mengambil semua paragraf dalam dokumen dalam urutan membaca yang benar,
    termasuk:
    - Paragraf langsung di body
    - Paragraf di dalam structured document tags (<w:sdt>)
    - Paragraf di dalam tabel (<w:tbl>)
    """
    paras = []
    for p_elem in doc.element.body.xpath('.//w:p'):
        paras.append(Paragraph(p_elem, doc))
    return paras


def is_inside_table(para):
    """Memeriksa apakah paragraf berada di dalam tabel."""
    parent = para._element.getparent()
    while parent is not None:
        if parent.tag == qn('w:tc'):
            return True
        if parent.tag == qn('w:body'):
            break
        parent = parent.getparent()
    return False


def get_paragraph_style_info(para):
    """
    Mengekstrak informasi style paragraf baik dari wrapper python-docx
    maupun atribut XML langsung (w:pStyle dan w:outlineLvl).
    """
    style_name = para.style.name if para.style and para.style.name else ""
    pPr = para._element.find(qn('w:pPr'))

    pStyle_elem = pPr.find(qn('w:pStyle')) if pPr is not None else None
    xml_style = pStyle_elem.get(qn('w:val')) if pStyle_elem is not None else ""

    outline_lvl_elem = pPr.find(qn('w:outlineLvl')) if pPr is not None else None
    outline_lvl = int(outline_lvl_elem.get(qn('w:val'))) if outline_lvl_elem is not None else None

    heading_level = None
    m_style = HEADING_STYLE_PATTERN.match(style_name) or HEADING_STYLE_PATTERN.match(xml_style)
    if m_style:
        heading_level = int(m_style.group(1))
    elif outline_lvl is not None and 0 <= outline_lvl <= 2:
        heading_level = outline_lvl + 1

    return style_name, xml_style, heading_level, outline_lvl


EXCLUDED_ALWAYS_CONTAIN_KEYWORDS = [
    'NIM', 'NPM', 'NIDN', 'NIS', 'PEMBIMBING', 'PIMPINAN SIDANG',
]

EXCLUDED_COVER_CONTAIN_KEYWORDS = [
    'UNIVERSITAS', 'INSTITUT', 'SEKOLAH TINGGI', 'POLITEKNIK', 'AKADEMI', 'IAIN', 'UIN',
    'FAKULTAS', 'PROGRAM STUDI', 'PRODI', 'JURUSAN',
]


EXACT_ONLY_PRELIMINARY_KEYWORDS = {
    'SKRIPSI', 'PERNYATAAN', 'MOTTO', 'PERSEMBAHAN', 'PENGESAHAN',
}


def is_excluded_heading(text_clean: str, in_bab: bool = False, has_heading_style: bool = False) -> bool:
    """
    Memeriksa apakah sebuah teks merupakan bagian administratif, cover,
    identitas mahasiswa/dosen, atau sitasi yang TIDAK boleh masuk ke Daftar Isi.
    """
    if not text_clean:
        return True

    text_upper = text_clean.upper().strip()

    # 0. Judul halaman awal resmi (misal NOTA DINAS PEMBIMBING) tidak pernah dieksklusi sebagai metadata
    if not in_bab and is_allowed_preliminary_title(text_clean):
        return False

    # 1. Metadata cover atau baris judul skripsi yang bukan judul halaman
    for kw in EXCLUDED_FRONT_MATTER_KEYWORDS:
        if text_upper == kw:
            return True
        if text_upper.startswith(kw + ' :') or text_upper.startswith(kw + ':') or text_upper.startswith(kw + ' -'):
            return True
        if len(kw.split()) > 1 and text_upper.startswith(kw):
            return True

    # 2. Kata-kata kunci identitas / keterangan cover
    if text_upper in ('OLEH', 'DISUSUN OLEH', 'DIAJUKAN OLEH'):
        return True
    if not in_bab and text_upper == 'KATA PENUTUP':
        return True
    if text_upper.startswith('DIAJUKAN UNTUK MEMENUHI'):
        return True

    if any(re.search(rf'\b{re.escape(ckw)}\b', text_upper) for ckw in EXCLUDED_ALWAYS_CONTAIN_KEYWORDS):
        return True

    if not in_bab and any(re.search(rf'\b{re.escape(ckw)}\b', text_upper) for ckw in EXCLUDED_COVER_CONTAIN_KEYWORDS):
        return True

    # 3. Gelar akademik berdiri sendiri (misal "M.Pd", "S.Pd.I")
    if text_clean.replace('.', '').isalpha() and len(text_clean) <= 10 and '.' in text_clean:
        parts = [pt.lower() for pt in text_clean.split('.') if pt]
        if parts and all(pt in DEGREE_SUFFIXES or len(pt) <= 2 for pt in parts):
            return True

    # 4. Sitasi dalam tanda kurung, misal: (Slameto, 2013) atau (Nurlina Arliani, 2022)
    if text_clean.startswith('(') and text_clean.endswith(')'):
        return True

    # 5. Kalimat naratif panjang yang diakhiri tanda titik, titik dua, koma, atau titik koma
    if not has_heading_style and text_clean.endswith(('.', ':', ';', ',')):
        word_limit = 12 if (LETTERED_SUBSECTION_PATTERN.match(text_clean) or NUMBERED_SUBSECTION_PATTERN.match(text_clean) or NUMBERED_SUBSUBSECTION_PATTERN.match(text_clean)) else 7
        if len(text_clean.split()) > word_limit:
            return True

    return False


def is_back_matter_title(text_clean: str) -> bool:
    """Memeriksa apakah teks cocok dengan judul bagian akhir resmi (DAFTAR PUSTAKA, LAMPIRAN, dsb.)."""
    text_upper = text_clean.upper().strip()
    return (
        len(text_clean) < 100
        and any(
            text_upper == kw or (text_upper.startswith(kw + ' ') and len(text_clean.split()) <= 4)
            for kw in KNOWN_BACK_MATTER_KEYWORDS
        )
    )


def is_allowed_preliminary_title(text_clean: str) -> bool:
    """
    Memeriksa apakah teks cocok dengan judul preliminary resmi yang diperbolehkan di TOC
    (termasuk judul halaman awal seperti SKRIPSI, NOTA DINAS PEMBIMBING, LEMBAR PENGESAHAN,
    PERNYATAAN, MOTTO, LEMBAR PERSEMBAHAN, ABSTRAK, ABSTRACT, KATA PENGANTAR, DAFTAR ISI, dsb.).
    Hanya menerima kecocokan judul yang presisi (bukan kalimat seperti 'Pernyataan diatas...').
    """
    text_upper = text_clean.upper().strip()
    if text_upper.endswith(('.', ':', ';', ',')) and len(text_clean.split()) > 3:
        return False
    for kw in ALLOWED_PRELIMINARY_TOC_KEYWORDS:
        if text_upper == kw:
            return True
        if kw not in EXACT_ONLY_PRELIMINARY_KEYWORDS:
            if text_upper.startswith(kw + ' ') and len(text_clean.split()) <= 5:
                return True
    return False


def is_toc_title(text_clean):
    """Memeriksa apakah teks adalah judul Daftar Isi."""
    t = text_clean.upper()
    return t in ("DAFTAR ISI", "TABLE OF CONTENTS") or t.startswith("DAFTAR ISI ") or t.startswith("TABLE OF CONTENTS ")


def is_old_toc_entry(para, text_raw, text_clean):
    """
    Memeriksa apakah paragraf merupakan baris dari Daftar Isi lama.
    Kriteria:
    - Memiliki style yang berawalan 'toc' (misal 'toc 1', 'toc 2')
    - Berada di dalam field code TOC
    - Memiliki baris titik-titik/tab yang diakhiri nomor halaman (misal: 'BAB I .... 1' atau '... \t 5')
    """
    style_name = para.style.name.lower() if para.style and para.style.name else ""
    if style_name.startswith('toc'):
        return True

    # Periksa instruksi field code TOC
    fld_chars = para._element.xpath('.//w:fldChar | .//w:instrText')
    for fc in fld_chars:
        if fc.text and 'TOC' in fc.text.upper():
            return True

    # Periksa apakah teks berakhiran tab/titik diikuti nomor halaman
    if TOC_LINE_PATTERN.search(text_raw):
        return True

    return False


def detect_headings(doc, debug=False):
    """
    Mendeteksi seluruh judul bab dan heading subbab di dokumen skripsi
    menggunakan strategi prioritas:
    1. Actual Word paragraph styles (Heading 1, 2, 3 / Judul 1, 2, 3) & outline levels.
    2. Recognizable Indonesian thesis chapter patterns (BAB I, BAB II, BAB 1, multi-line, dsb.).
    3. Numbered section headings (1.1, 1.2, 1.2.1, 2.1, A., B.) & Word auto-numbering subchapters.
    4. Recognizable preliminary & final sections (KATA PENGANTAR, ABSTRAK, DAFTAR PUSTAKA, dsb.).

    Menghindari:
    - DAFTAR ISI itu sendiri.
    - Entri dari daftar isi lama atau caption tabel/gambar.
    - Paragraf isi biasa, kalimat naratif, dan sitasi dalam tanda kurung.
    - Halaman cover, nama mahasiswa, nama dosen, instansi, dan lembar administratif.
    - Konten di dalam DAFTAR PUSTAKA maupun sub-konten di dalam LAMPIRAN.
    - Duplikasi entri berulang.
    """
    all_paras = iter_all_paragraphs(doc)
    list_labels = build_paragraph_list_labels(doc, all_paras)
    headings = []
    diagnostics = {
        "total_paragraphs": len(all_paras),
        "inspected_sample": [],
    }

    # Pre-scan apakah dokumen memakai style Word Heading 2 / Heading 3 di dalam isi skripsi,
    # apakah memakai pola subbab berhuruf (A., B., C.), serta pasangan (numId, ilvl) upperLetter mana yang bold.
    has_word_subheadings = False
    has_lettered_subbabs = False
    bold_upper_num_keys = set()
    seen_chapter_start = False
    for idx_scan, p_scan in enumerate(all_paras):
        t_scan = re.sub(r'\s+', ' ', p_scan.text.strip())
        if not t_scan:
            continue
        sn_s, xs_s, hl_s, _ = get_paragraph_style_info(p_scan)
        if _is_non_heading_style(sn_s, xs_s) or is_inside_table(p_scan):
            continue
        t_scan_up = t_scan.upper()
        if BAB_PATTERN.match(t_scan_up) or t_scan_up in KNOWN_CHAPTER_KEYWORDS:
            seen_chapter_start = True
        if seen_chapter_start and hl_s in (2, 3):
            has_word_subheadings = True
        linfo_s = list_labels.get(idx_scan)
        if seen_chapter_start:
            if LETTERED_SUBSECTION_PATTERN.match(t_scan) and len(t_scan) < 120:
                has_lettered_subbabs = True
            elif linfo_s and linfo_s['numFmt'] == 'upperLetter' and len(t_scan) < 120:
                has_lettered_subbabs = True
        if linfo_s and linfo_s['numFmt'] == 'upperLetter' and _has_bold_formatting(p_scan):
            bold_upper_num_keys.add((linfo_s['numId'], linfo_s['ilvl']))

    in_bab = False
    in_back_matter = False
    in_lettered_section = False
    inside_old_toc_block = False
    seen_prelim_keys = set()
    has_cover_or_title = False

    i = 0
    total_paras = len(all_paras)

    def _emit_preliminary(idx_p: int, para_p, title_text: str):
        nonlocal has_cover_or_title
        tu = title_text.upper().strip()
        if tu in ('HALAMAN SAMPUL', 'HALAMAN JUDUL'):
            has_cover_or_title = True
        if tu == 'SKRIPSI' and (has_cover_or_title or 'SKRIPSI' in seen_prelim_keys):
            return
        if tu in seen_prelim_keys:
            return
        seen_prelim_keys.add(tu)
        headings.append({
            'index': idx_p,
            'text': title_text,
            'level': 1,
            'type': 'PRELIMINARY',
            'paragraph': para_p,
        })

    def _attach_list_prefix(idx_p: int, title_text: str) -> str:
        linfo_p = list_labels.get(idx_p)
        if not linfo_p or not linfo_p.get('label'):
            return title_text
        lbl = linfo_p['label']
        # Jangan gandakan awalan jika teks paragraf sudah memuat awalan nomor/huruf secara manual
        if (
            title_text.startswith(lbl + ' ')
            or NUMBERED_SUBSUBSECTION_PATTERN.match(title_text)
            or NUMBERED_SUBSECTION_PATTERN.match(title_text)
            or LETTERED_SUBSECTION_PATTERN.match(title_text)
            or NUMBERED_ITEM_HEADING_PATTERN.match(title_text)
            or BAB_PATTERN.match(title_text.upper())
        ):
            return title_text
        return f"{lbl} {title_text}"

    def _try_merge_two_line_bab(idx_p: int, curr_text: str):
        curr_upper = curr_text.upper()
        if (BAB_PATTERN.fullmatch(curr_upper) or len(curr_upper) <= 12) and idx_p + 1 < total_paras:
            next_p = all_paras[idx_p + 1]
            next_text = re.sub(r'\s+', ' ', next_p.text.strip())
            next_upper = next_text.upper()
            if (
                next_text
                and len(next_text) < 120
                and idx_p + 1 not in list_labels
                and not BAB_PATTERN.match(next_upper)
                and not CAPTION_PATTERN.match(next_text)
                and not TOC_LINE_PATTERN.search(next_text)
                and not is_allowed_preliminary_title(next_text)
                and not is_back_matter_title(next_text)
                and not is_excluded_heading(next_text, in_bab=True)
            ):
                return f"{curr_text} {next_text}", next_p, idx_p + 1
        return curr_text, None, idx_p

    while i < total_paras:
        p = all_paras[i]
        text_raw = p.text.strip()
        text_clean = re.sub(r'\s+', ' ', text_raw)

        style_name, xml_style, heading_level, outline_lvl = get_paragraph_style_info(p)
        in_table = is_inside_table(p)

        # 1. Lewati paragraf kosong
        if not text_clean:
            if inside_old_toc_block:
                # Periksa apakah blok TOC lama sudah berakhir dengan mencari paragraf non-kosong berikutnya
                k = i + 1
                while k < total_paras and not all_paras[k].text.strip():
                    k += 1
                if k < total_paras:
                    next_raw = all_paras[k].text.strip()
                    next_t = re.sub(r'\s+', ' ', next_raw).upper()
                    if (
                        BAB_PATTERN.match(next_t)
                        or is_allowed_preliminary_title(next_t)
                        or any(next_t == kw for kw in KNOWN_CHAPTER_KEYWORDS)
                        or is_back_matter_title(next_t)
                        or not is_old_toc_entry(all_paras[k], next_raw, next_t)
                    ):
                        inside_old_toc_block = False
            i += 1
            continue

        text_upper = text_clean.upper()

        # 2. Tangani entri dari Daftar Isi lama di bawah DAFTAR ISI terlebih dulu (agar 'DAFTAR ISI \tx' ikut dibuang)
        if inside_old_toc_block:
            if is_old_toc_entry(p, text_raw, text_clean):
                if len(diagnostics["inspected_sample"]) < 20:
                    diagnostics["inspected_sample"].append({
                        "index": i,
                        "text": text_clean[:50],
                        "style": style_name,
                        "accepted": False,
                        "rejection_reason": "Old TOC entry line",
                    })
                i += 1
                continue
            else:
                inside_old_toc_block = False

        # 3. Tangani Heading DAFTAR ISI itu sendiri (masukkan ke preliminary sebelum BAB I & tandai awal blok TOC lama)
        if is_toc_title(text_clean) and not TOC_LINE_PATTERN.search(text_raw):
            inside_old_toc_block = True
            if not in_bab and not in_back_matter and not _is_non_heading_style(style_name, xml_style):
                _emit_preliminary(i, p, text_clean)
            i += 1
            continue

        # Pastikan BAB heading atau preliminary resmi nyata tidak pernah tertahan blok TOC lama
        if BAB_PATTERN.match(text_upper) or is_allowed_preliminary_title(text_clean):
            inside_old_toc_block = False

        # 4. Abaikan baris daftar tabel/gambar manual yang memuat tab + nomor halaman
        if TOC_LINE_PATTERN.search(text_raw):
            if len(diagnostics["inspected_sample"]) < 20:
                diagnostics["inspected_sample"].append({
                    "index": i,
                    "text": text_clean[:50],
                    "style": style_name,
                    "accepted": False,
                    "rejection_reason": "Manual list entry with trailing page number",
                })
            i += 1
            continue

        # 5. Tangani fase Back Matter (DAFTAR PUSTAKA, LAMPIRAN) terlebih dulu (selama bukan style toc/caption)
        s_low = (style_name or '').lower()
        x_low = (xml_style or '').lower()
        is_toc_or_cap_style = s_low.startswith(('toc', 'caption', 'table of figures')) or x_low.startswith(('toc', 'caption', 'table of figures'))
        if not is_toc_or_cap_style and not in_table and i not in list_labels and is_back_matter_title(text_clean):
            in_back_matter = True
            in_bab = False
            in_lettered_section = False
            headings.append({
                'index': i,
                'text': text_clean,
                'level': 1,
                'type': 'BACK_MATTER',
                'paragraph': p,
            })
            i += 1
            continue

        # 6. Abaikan style non-heading (footnote, caption, header/footer, toc) dan keterangan gambar/tabel
        if _is_non_heading_style(style_name, xml_style) or CAPTION_PATTERN.match(text_clean):
            if len(diagnostics["inspected_sample"]) < 20:
                diagnostics["inspected_sample"].append({
                    "index": i,
                    "text": text_clean[:50],
                    "style": style_name,
                    "accepted": False,
                    "rejection_reason": "Non-heading style or caption pattern",
                })
            i += 1
            continue

        # 7. Tolak dokumen administratif, cover, identitas mahasiswa/dosen, dan sitasi
        if is_excluded_heading(text_clean, in_bab=in_bab, has_heading_style=(heading_level is not None)):
            if len(diagnostics["inspected_sample"]) < 20:
                diagnostics["inspected_sample"].append({
                    "index": i,
                    "text": text_clean[:50],
                    "style": style_name,
                    "accepted": False,
                    "rejection_reason": "Excluded cover/admin/citation",
                })
            i += 1
            continue

        # 8. Filter paragraf dalam tabel: hanya terima jika benar-benar heading
        if in_table and heading_level is None and not BAB_PATTERN.match(text_upper):
            if len(diagnostics["inspected_sample"]) < 20:
                diagnostics["inspected_sample"].append({
                    "index": i,
                    "text": text_clean[:50],
                    "style": style_name,
                    "accepted": False,
                    "rejection_reason": "Inside table cell (non-heading)",
                })
            i += 1
            continue

        if in_back_matter:
            # Jika tiba-tiba ada BAB baru setelah daftar pustaka, keluar dari back-matter
            if not BAB_PATTERN.match(text_upper):
                i += 1
                continue
            in_back_matter = False

        # =============================================================
        # PRIORITAS 1: Word Paragraph Styles & Outline Levels
        # =============================================================
        if heading_level is not None and len(text_clean) < 220:
            if not in_bab:
                if is_allowed_preliminary_title(text_clean):
                    _emit_preliminary(i, p, text_clean)
                    i += 1
                    continue

                is_valid_first_chapter = (
                    heading_level == 1
                    and (
                        BAB_PATTERN.match(text_upper)
                        or any(text_upper == kw for kw in KNOWN_CHAPTER_KEYWORDS)
                    )
                )
                if not is_valid_first_chapter:
                    # Tolak Heading 1/2/3 cover/halaman judul/admin sebelum BAB I
                    i += 1
                    continue

                in_bab = True
                in_lettered_section = False

            if heading_level == 1 and BAB_PATTERN.match(text_upper):
                title, next_p, new_i = _try_merge_two_line_bab(i, text_clean)
                headings.append({
                    'index': i,
                    'text': title,
                    'level': 1,
                    'type': 'BAB',
                    'paragraph': p,
                    'next_paragraph': next_p,
                })
                in_bab = True
                in_lettered_section = False
                i = new_i + 1
                continue

            # Pada skripsi berpola A., B., C., jangan ikutsertakan Heading 3 (1., 2., a., b.) ke Daftar Isi
            if heading_level == 3 and has_lettered_subbabs and not NUMBERED_SUBSUBSECTION_PATTERN.match(text_clean):
                i += 1
                continue

            display_text = _attach_list_prefix(i, text_clean) if heading_level >= 2 else text_clean
            headings.append({
                'index': i,
                'text': display_text,
                'level': heading_level,
                'type': 'HEADING',
                'paragraph': p,
            })
            if heading_level == 1:
                in_bab = True
                in_lettered_section = False
            i += 1
            continue

        # =============================================================
        # PRIORITAS 2: Pola Bab Skripsi Indonesia (BAB I, BAB II, BAB 1, dsb.)
        # =============================================================
        if BAB_PATTERN.match(text_upper):
            in_bab = True
            in_lettered_section = False
            title, next_p, new_i = _try_merge_two_line_bab(i, text_clean)
            headings.append({
                'index': i,
                'text': title,
                'level': 1,
                'type': 'BAB',
                'paragraph': p,
                'next_paragraph': next_p,
            })
            i = new_i + 1
            continue

        # Bab tanpa kata "BAB" tapi cocok dengan keyword judul bab skripsi utama (hanya sebelum BAB I atau bukan item list)
        if not in_bab and i not in list_labels and text_upper in KNOWN_CHAPTER_KEYWORDS and len(text_clean) < 100:
            in_bab = True
            in_lettered_section = False
            headings.append({
                'index': i,
                'text': text_clean,
                'level': 1,
                'type': 'BAB',
                'paragraph': p,
            })
            i += 1
            continue

        # =============================================================
        # PRIORITAS 4 (Preliminary sebelum BAB I)
        # =============================================================
        if not in_bab and is_allowed_preliminary_title(text_clean):
            _emit_preliminary(i, p, text_clean)
            i += 1
            continue

        # Jangan deteksi subbab atau item bernomor sebelum BAB I dimulai
        if not in_bab:
            i += 1
            continue

        # =============================================================
        # PRIORITAS 3: Subbab Bernomor (1.1, 1.2, 1.2.1), Berhuruf (A., B.), & Word Auto-Numbering
        # =============================================================
        m_subsub = NUMBERED_SUBSUBSECTION_PATTERN.match(text_clean)
        if m_subsub and len(text_clean) < 150:
            headings.append({
                'index': i,
                'text': text_clean,
                'level': 3,
                'type': 'SUBSUBSECTION',
                'paragraph': p,
            })
            i += 1
            continue

        m_sub = NUMBERED_SUBSECTION_PATTERN.match(text_clean)
        if m_sub and len(text_clean) < 150:
            headings.append({
                'index': i,
                'text': text_clean,
                'level': 2,
                'type': 'SUBSECTION',
                'paragraph': p,
            })
            i += 1
            continue

        m_let = LETTERED_SUBSECTION_PATTERN.match(text_clean)
        if not m_let:
            # Tangani variasi subbab berhuruf tanpa spasi setelah titik (misal "A.Latar Belakang Masalah")
            m_tight = re.match(r'^([A-Z])\.([A-Z][a-zA-Z]{2,}.*)$', text_clean)
            if m_tight and (_has_bold_formatting(p) or len(text_clean.split()) >= 2):
                m_let = m_tight
        if m_let and len(text_clean) < 160:
            second_tok = m_let.group(2).split()[0].rstrip('.,').lower()
            if second_tok not in DEGREE_SUFFIXES:
                in_lettered_section = True
                display_let = f"{m_let.group(1)}. {m_let.group(2)}" if not re.match(r'^[A-Z][\.\)]\s+', text_clean) else text_clean
                headings.append({
                    'index': i,
                    'text': display_let,
                    'level': 2,
                    'type': 'SUBSECTION',
                    'paragraph': p,
                })
                i += 1
                continue

        # Deteksi subbab dengan Word auto-numbering (<w:numPr>)
        linfo = list_labels.get(i)
        if linfo and len(text_clean) < 160:
            num_fmt = linfo['numFmt']
            word_count = len(text_clean.split())

            # Level 2: Penomoran huruf kapital otomatis Word (A., B., C., ...)
            if num_fmt == 'upperLetter' and word_count <= 20:
                is_heading_member = (
                    _has_bold_formatting(p)
                    or _lvl_rpr_is_bold(doc, linfo['numId'], linfo['ilvl'])
                    or (linfo['numId'], linfo['ilvl']) in bold_upper_num_keys
                    or word_count <= 15
                )
                is_sentence_like = text_clean.endswith((',', ';')) or (text_clean.endswith('.') and word_count > 10)
                if is_heading_member and not is_sentence_like:
                    in_lettered_section = True
                    headings.append({
                        'index': i,
                        'text': _attach_list_prefix(i, text_clean),
                        'level': 2,
                        'type': 'SUBSECTION',
                        'paragraph': p,
                    })
                    i += 1
                    continue

            # Level 2/3: Penomoran desimal otomatis Word (1., 2., ...) untuk dokumen non-Heading tanpa subbab huruf A/B
            if (
                not has_word_subheadings
                and not has_lettered_subbabs
                and num_fmt == 'decimal'
                and word_count <= 18
                and _has_bold_formatting(p)
                and not text_clean.endswith(('.', ',', ';', ':'))
            ):
                dec_lvl = 3 if (linfo['ilvl'] > 0 or in_lettered_section) else 2
                headings.append({
                    'index': i,
                    'text': _attach_list_prefix(i, text_clean),
                    'level': dec_lvl,
                    'type': 'SUBSUBSECTION' if dec_lvl == 3 else 'SUBSECTION',
                    'paragraph': p,
                })
                i += 1
                continue

        # Subbab/sub-subbab bernomor manual (1., 2., ...) untuk dokumen non-Heading tanpa subbab huruf A/B
        if not has_word_subheadings and not has_lettered_subbabs:
            m_num_item = NUMBERED_ITEM_HEADING_PATTERN.match(text_clean)
            if (
                m_num_item
                and len(text_clean) < 120
                and len(text_clean.split()) <= 15
                and _has_bold_formatting(p)
                and not text_clean.endswith((',', ';', ':'))
                and not (text_clean.endswith('.') and len(text_clean.split()) > 7)
            ):
                num_lvl = 3 if in_lettered_section else 2
                headings.append({
                    'index': i,
                    'text': text_clean,
                    'level': num_lvl,
                    'type': 'SUBSUBSECTION' if num_lvl == 3 else 'SUBSECTION',
                    'paragraph': p,
                })
                i += 1
                continue

        # Catat alasan penolakan jika paragraf ini tidak masuk heading
        if len(diagnostics["inspected_sample"]) < 20:
            diagnostics["inspected_sample"].append({
                "index": i,
                "text": text_clean[:50] + ("..." if len(text_clean) > 50 else ""),
                "style": style_name,
                "accepted": False,
                "rejection_reason": "Ordinary body text / does not match heading patterns",
            })

        i += 1

    # Deduplikasi entri berurutan yang identik
    unique_headings = []
    for h in headings:
        if not unique_headings:
            unique_headings.append(h)
        else:
            prev = unique_headings[-1]
            if prev['text'].strip().upper() != h['text'].strip().upper() or prev['level'] != h['level']:
                unique_headings.append(h)

    if debug or not unique_headings:
        diagnostics["headings_found"] = len(unique_headings)

    return unique_headings


def find_or_create_toc_location(doc, headings):
    """
    Menemukan lokasi Daftar Isi:
    - Jika sudah ada 'DAFTAR ISI': membersihkan paragraf entri TOC lama dan menggunakan posisi tersebut.
    - Jika belum ada: menemukan titik penyisipan ideal (sebelum DAFTAR TABEL, DAFTAR GAMBAR,
      DAFTAR LAMPIRAN, atau BAB I) dan membuat heading DAFTAR ISI baru.
    """
    all_paras = iter_all_paragraphs(doc)

    toc_title_para = None
    toc_title_idx = None

    for i, p in enumerate(all_paras):
        if is_toc_title(p.text.strip()) and not TOC_LINE_PATTERN.search(p.text.strip()):
            toc_title_para = p
            toc_title_idx = i
            break

    if toc_title_para is not None:
        # Bersihkan hanya paragraf entri TOC lama (beserta baris kosong di antaranya) hingga entri TOC lama terakhir
        candidates = []
        last_confirmed_pos = -1
        for idx in range(toc_title_idx + 1, len(all_paras)):
            p = all_paras[idx]
            text_clean = p.text.strip()
            if not text_clean:
                has_protected_xml = (
                    p._element.xpath('.//w:sectPr | .//w:br | .//w:pageBreakBefore | .//w:drawing | .//w:pict')
                )
                if not has_protected_xml:
                    candidates.append((False, p))
                else:
                    # Jangan pernah melewati paragraf kosong yang memiliki section/page break
                    break
                continue

            if is_old_toc_entry(p, p.text.strip(), text_clean):
                candidates.append((True, p))
                last_confirmed_pos = len(candidates) - 1
                continue

            break

        paras_to_remove = [p for _, p in candidates[:last_confirmed_pos + 1]] if last_confirmed_pos >= 0 else []
        affected_sdt_contents = set()
        for p_rem in paras_to_remove:
            parent = p_rem._element.getparent()
            if parent is not None:
                if parent.tag == qn('w:sdtContent'):
                    affected_sdt_contents.add(parent)
                parent.remove(p_rem._element)

        # Hapus wadah <w:sdt> pembungkus TOC lama jika isinya sekarang kosong total
        for sdt_content in affected_sdt_contents:
            if len(sdt_content) == 0 or not sdt_content.findall('.//' + qn('w:p')):
                sdt_el = sdt_content.getparent()
                if sdt_el is not None and sdt_el.tag == qn('w:sdt') and sdt_el.getparent() is not None:
                    sdt_el.getparent().remove(sdt_el)

        return {
            'action': 'replaced',
            'title_para': toc_title_para,
            'moved_sectPr': None,
        }

    # Belum ada DAFTAR ISI: cari titik penyisipan sebelum DAFTAR TABEL, GAMBAR, atau BAB I
    target_para = None
    for p in all_paras:
        t = p.text.strip().upper()
        if (
            t in ('DAFTAR TABEL', 'DAFTAR GAMBAR', 'DAFTAR LAMPIRAN')
            or BAB_PATTERN.match(t)
            or any(t == kw or t.startswith(kw + ' ') for kw in KNOWN_CHAPTER_KEYWORDS)
        ):
            target_para = p
            break

    if target_para is None and all_paras:
        target_para = all_paras[0]

    # Jika paragraf tepat sebelum target_para membawa <w:sectPr>, lepaskan sementara
    # untuk dipindahkan ke entri TOC terakhir agar DAFTAR ISI tidak ikut masuk section BAB I.
    moved_sectPr = None
    if target_para is not None:
        prev_el = target_para._element.getprevious()
        if prev_el is not None and prev_el.tag == qn('w:p'):
            prev_pPr = prev_el.find(qn('w:pPr'))
            if prev_pPr is not None:
                existing_sectPr = prev_pPr.find(qn('w:sectPr'))
                if existing_sectPr is not None:
                    prev_pPr.remove(existing_sectPr)
                    moved_sectPr = existing_sectPr
        title_para = target_para.insert_paragraph_before('DAFTAR ISI')
    else:
        title_para = doc.add_paragraph('DAFTAR ISI')

    title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if title_para.runs:
        run = title_para.runs[0]
    else:
        run = title_para.add_run('DAFTAR ISI')
    run.font.name = 'Times New Roman'
    run.font.size = Pt(12)
    run.font.bold = True

    return {
        'action': 'created',
        'title_para': title_para,
        'moved_sectPr': moved_sectPr,
    }


def sync_headings_to_word(doc, headings):
    """
    Menyinkronkan setiap paragraf heading di body dokumen agar dikenali oleh Microsoft Word
    TANPA mengubah isi, struktur paragraf, style visual, font, warna, maupun perataan teks asli:
    1. Menetapkan outline level (w:outlineLvl) sesuai hierarki heading (0=L1, 1=L2, 2=L3).
    2. Menambahkan bookmark _TocXXXX pada setiap heading untuk hyperlink dan field PAGEREF Word.
    """
    processed_elements = set()

    for idx, heading in enumerate(headings):
        p = heading.get('paragraph')
        if p is None or p._element in processed_elements:
            continue
        processed_elements.add(p._element)

        lvl = min(max(heading.get('level', 1), 1), 3)
        pPr = p._element.get_or_add_pPr()

        # 1. Tetapkan outline level (w:outlineLvl) tanpa mengubah pStyle/font visual asli dokumen
        outline_val = str(lvl - 1)
        existing_outline = pPr.find(qn('w:outlineLvl'))
        if existing_outline is not None:
            existing_outline.set(qn('w:val'), outline_val)
        else:
            new_outline = OxmlElement('w:outlineLvl')
            new_outline.set(qn('w:val'), outline_val)
            rPr = pPr.find(qn('w:rPr'))
            sectPr = pPr.find(qn('w:sectPr'))
            target = rPr if rPr is not None else sectPr
            if target is not None:
                target.addprevious(new_outline)
            else:
                pPr.append(new_outline)

        # 2. Tambahkan bookmark _TocXXXX untuk anchor Word native hyperlink & PAGEREF
        bm_name = f"_Toc{idx + 1:04d}"
        heading['bookmark_name'] = bm_name
        bm_id = str(idx + 100)

        has_bm = any(b.get(qn('w:name')) == bm_name for b in p._element.findall(qn('w:bookmarkStart')))
        if not has_bm:
            bm_start = OxmlElement('w:bookmarkStart')
            bm_start.set(qn('w:id'), bm_id)
            bm_start.set(qn('w:name'), bm_name)
            pPr_elm = p._element.find(qn('w:pPr'))
            if pPr_elm is not None:
                pPr_elm.addnext(bm_start)
            else:
                p._element.insert(0, bm_start)

            bm_end = OxmlElement('w:bookmarkEnd')
            bm_end.set(qn('w:id'), bm_id)
            p._element.append(bm_end)


def get_available_paragraphs_info(doc):
    """
    Mengembalikan daftar paragraf non-kosong untuk UI pemilih BAB & Sub Bab manual:
    - 'index': indeks di doc.paragraphs (kompatibel dengan section_breaks / page_numbering)
    - 'toc_index': indeks di iter_all_paragraphs(doc) (untuk sinkronisasi bookmark & urutan TOC)
    - 'text': teks mentah paragraf
    - 'display_text': teks disertai awalan list Word (misal 'A. Latar Belakang') jika ada <w:numPr>
    - 'style': nama style paragraf
    """
    all_paras = iter_all_paragraphs(doc)
    list_labels = build_paragraph_list_labels(doc, all_paras)
    elem_to_all_idx = {p._element: idx for idx, p in enumerate(all_paras)}

    result = []
    for body_idx, p in enumerate(doc.paragraphs):
        raw = p.text.strip()
        if not raw:
            continue
        clean = re.sub(r'\s+', ' ', raw)
        toc_idx = elem_to_all_idx.get(p._element)
        display_text = clean
        if toc_idx is not None and toc_idx in list_labels:
            lbl = list_labels[toc_idx].get('label', '')
            if (
                lbl
                and not clean.startswith(lbl + ' ')
                and not LETTERED_SUBSECTION_PATTERN.match(clean)
                and not NUMBERED_SUBSECTION_PATTERN.match(clean)
                and not NUMBERED_SUBSUBSECTION_PATTERN.match(clean)
                and not BAB_PATTERN.match(clean.upper())
            ):
                display_text = f"{lbl} {clean}"
        result.append({
            'index': body_idx,
            'toc_index': toc_idx,
            'text': raw,
            'display_text': display_text,
            'style': p.style.name if p.style else '',
        })
    return result


def resolve_headings_from_payload(doc, payload_items):
    """
    Mengubah daftar item TOC dari frontend (otomatis + manual) menjadi struktur headings
    lengkap dengan referensi Paragraph asli untuk disinkronkan ke Word.
    """
    all_paras = iter_all_paragraphs(doc)
    total = len(all_paras)
    resolved = []
    for item in payload_items:
        text = str(item.get('text', '')).strip()
        if not text:
            continue
        lvl = int(item.get('level', 2) or 2)
        lvl = min(max(lvl, 1), 3)
        idx = item.get('index')
        para = None
        if isinstance(idx, int) and 0 <= idx < total:
            para = all_paras[idx]
        htype = item.get('type')
        if not htype:
            if BAB_PATTERN.match(text.upper()):
                htype = 'BAB'
            elif lvl == 1:
                htype = 'PRELIMINARY'
            elif lvl == 2:
                htype = 'SUBSECTION'
            else:
                htype = 'SUBSUBSECTION'
        resolved.append({
            'index': idx if isinstance(idx, int) else -1,
            'text': text,
            'level': lvl,
            'type': htype,
            'paragraph': para,
        })
    return resolved


def _create_toc_entry_paragraph(doc, prev_element, heading, page_str, is_first, is_last, tab_pos, toc_depth=3):
    r"""
    Membuat satu elemen paragraf entri TOC dengan spesifikasi OpenXML Word native:
    - Gaya TOC1 / TOC2 / TOC3
    - Tab stop kanan dengan dot leader (titik-titik rapi)
    - Indentasi bertingkat sesuai hierarki level
    - Wrapper field code Word TOC (\o "1-3" \h \z \u)
    - Link bookmark dan field PAGEREF
    """
    new_p_elm = OxmlElement('w:p')
    prev_element.addnext(new_p_elm)
    para = Paragraph(new_p_elm, doc)

    pPr = new_p_elm.get_or_add_pPr()

    # Style TOC1, TOC2, TOC3
    lvl = min(max(heading.get('level', 1), 1), 3)
    pStyle = OxmlElement('w:pStyle')
    pStyle.set(qn('w:val'), f'TOC{lvl}')
    pPr.append(pStyle)

    # Indentasi hierarki: Level 1 = 0, Level 2 = 360 dxa (0.25"), Level 3 = 720 dxa (0.5")
    ind = OxmlElement('w:ind')
    left_indent = (lvl - 1) * 360
    ind.set(qn('w:left'), str(left_indent))
    pPr.append(ind)

    # Tab stop kanan dengan dot leader
    tabs = OxmlElement('w:tabs')
    tab = OxmlElement('w:tab')
    tab.set(qn('w:val'), 'right')
    tab.set(qn('w:leader'), 'dot')
    tab.set(qn('w:pos'), str(tab_pos))
    tabs.append(tab)
    pPr.append(tabs)

    # Spasi antar baris
    spacing = OxmlElement('w:spacing')
    spacing.set(qn('w:before'), '40')
    spacing.set(qn('w:after'), '40')
    spacing.set(qn('w:line'), '240')
    spacing.set(qn('w:lineRule'), 'auto')
    pPr.append(spacing)

    # Elemen field code pembuka di entri pertama
    if is_first:
        r_fld_begin = para.add_run()
        fc_begin = OxmlElement('w:fldChar')
        fc_begin.set(qn('w:fldCharType'), 'begin')
        instr = OxmlElement('w:instrText')
        instr.set(qn('xml:space'), 'preserve')
        instr.text = f' TOC \\o "1-{toc_depth}" \\h \\z \\u '
        fc_sep = OxmlElement('w:fldChar')
        fc_sep.set(qn('w:fldCharType'), 'separate')
        r_fld_begin._element.append(fc_begin)
        r_fld_begin._element.append(instr)
        r_fld_begin._element.append(fc_sep)

    bm_name = heading.get('bookmark_name')

    # Teks Heading dengan hyperlink anchor ke bookmark jika ada
    if bm_name:
        hl = OxmlElement('w:hyperlink')
        hl.set(qn('w:anchor'), bm_name)
        hl.set(qn('w:history'), '1')

        r_text_elm = OxmlElement('w:r')
        rPr_text = OxmlElement('w:rPr')
        rFonts = OxmlElement('w:rFonts')
        rFonts.set(qn('w:ascii'), 'Times New Roman')
        rFonts.set(qn('w:hAnsi'), 'Times New Roman')
        rPr_text.append(rFonts)
        sz = OxmlElement('w:sz')
        sz.set(qn('w:val'), '24')
        rPr_text.append(sz)
        if lvl == 1 and heading.get('type') in ('BAB', 'BACK_MATTER'):
            rPr_text.append(OxmlElement('w:b'))
        r_text_elm.append(rPr_text)
        t_elm = OxmlElement('w:t')
        t_elm.text = heading['text']
        r_text_elm.append(t_elm)
        hl.append(r_text_elm)
        para._element.append(hl)
    else:
        r_text = para.add_run(heading['text'])
        r_text.font.name = 'Times New Roman'
        r_text.font.size = Pt(12)
        if lvl == 1 and heading.get('type') in ('BAB', 'BACK_MATTER'):
            r_text.font.bold = True

    # Tab pemisah ke nomor halaman
    r_tab = para.add_run()
    tab_char = OxmlElement('w:tab')
    r_tab._element.append(tab_char)

    # Nomor halaman dengan field PAGEREF dan fallback nilai terhitung
    if bm_name:
        r_page_fld = para.add_run()
        fc_p1 = OxmlElement('w:fldChar')
        fc_p1.set(qn('w:fldCharType'), 'begin')
        instr_p = OxmlElement('w:instrText')
        instr_p.set(qn('xml:space'), 'preserve')
        instr_p.text = f' PAGEREF {bm_name} \\h '
        fc_p2 = OxmlElement('w:fldChar')
        fc_p2.set(qn('w:fldCharType'), 'separate')
        r_page_fld._element.append(fc_p1)
        r_page_fld._element.append(instr_p)
        r_page_fld._element.append(fc_p2)

        r_page = para.add_run(page_str)
        r_page.font.name = 'Times New Roman'
        r_page.font.size = Pt(12)
        if lvl == 1 and heading.get('type') in ('BAB', 'BACK_MATTER'):
            r_page.font.bold = True

        r_page_end = para.add_run()
        fc_p3 = OxmlElement('w:fldChar')
        fc_p3.set(qn('w:fldCharType'), 'end')
        r_page_end._element.append(fc_p3)
    else:
        r_page = para.add_run(page_str)
        r_page.font.name = 'Times New Roman'
        r_page.font.size = Pt(12)
        if lvl == 1 and heading.get('type') in ('BAB', 'BACK_MATTER'):
            r_page.font.bold = True

    # Elemen field code penutup di entri terakhir
    if is_last:
        r_fld_end = para.add_run()
        fc_end = OxmlElement('w:fldChar')
        fc_end.set(qn('w:fldCharType'), 'end')
        r_fld_end._element.append(fc_end)

    return new_p_elm


def insert_table_of_contents(doc, headings=None):
    """
    Mengintegrasikan Daftar Isi otomatis ke dalam dokumen:
    1. Mendeteksi seluruh judul bab dan heading yang valid.
    2. Menyinkronkan heading paragraf di dokumen (outlineLvl, styles, bookmarks).
    3. Menempatkan atau memperbarui bagian DAFTAR ISI.
    4. Membangun field TOC native Microsoft Word dengan dot leader dan indentasi.
    5. Mengaktifkan updateFields agar Word memperbarui nomor halaman presisi saat dibuka.
    6. Mengembalikan ringkasan proses yang informatif.
    """
    if headings is None:
        headings = detect_headings(doc)

    if not headings:
        # Jalankan diagnostik untuk membantu developer/pengguna mengetahui kenapa tidak ada heading
        all_paras = iter_all_paragraphs(doc)
        diag_sample = []
        for idx, p in enumerate(all_paras[:15]):
            t = p.text.strip()
            diag_sample.append({
                "index": idx,
                "text": t[:40] + ("..." if len(t) > 40 else ""),
                "style": p.style.name if p.style else "",
                "accepted": False,
                "rejection_reason": "No heading pattern matched",
            })

        return {
            'status': 'no_headings',
            'headings_count': 0,
            'action': 'none',
            'message': 'No table of contents entries found.',
            'headings': [],
            'diagnostics': {
                'total_paragraphs_inspected': len(all_paras),
                'representative_sample': diag_sample,
            },
        }

    # Sinkronkan heading ke struktur native Microsoft Word (outline level, styles, bookmarks)
    sync_headings_to_word(doc, headings)

    loc_info = find_or_create_toc_location(doc, headings)
    title_para = loc_info['title_para']
    tab_pos = _get_tab_stop_pos(doc)

    # Hitung estimasi nomor halaman awal
    curr_roman = 1
    curr_arabic = 1
    seen_first_bab = False

    curr_element = title_para._element
    total_headings = len(headings)
    toc_depth = 3 if any(h.get('level', 1) >= 3 for h in headings) else 2

    for idx, heading in enumerate(headings):
        is_first = (idx == 0)
        is_last = (idx == total_headings - 1)

        htype = heading.get('type')
        hlvl = heading.get('level', 1)

        if htype == 'BAB':
            seen_first_bab = True

        if not seen_first_bab:
            page_str = int_to_roman(curr_roman)
            curr_roman += 1
        else:
            page_str = str(curr_arabic)
            if htype == 'BAB' or hlvl == 1:
                curr_arabic += 4
            elif hlvl == 2:
                curr_arabic += 1

        curr_element = _create_toc_entry_paragraph(
            doc=doc,
            prev_element=curr_element,
            heading=heading,
            page_str=page_str,
            is_first=is_first,
            is_last=is_last,
            tab_pos=tab_pos,
            toc_depth=toc_depth,
        )

    # Jika ada <w:sectPr> tepat sebelum titik penyisipan DAFTAR ISI baru,
    # kembalikan ke paragraf TOC terakhir agar DAFTAR ISI tetap berada di section Romawi awal.
    moved_sectPr = loc_info.get('moved_sectPr')
    if moved_sectPr is not None:
        last_pPr = curr_element.get_or_add_pPr()
        last_pPr.append(moved_sectPr)

    # Aktifkan update otomatis saat dokumen dibuka di Microsoft Word
    enable_word_update_fields(doc)

    action_label = "diperbarui" if loc_info['action'] == 'replaced' else "dibuat baru"

    return {
        'status': 'success',
        'headings_count': total_headings,
        'action': loc_info['action'],
        'message': f"Daftar Isi otomatis berhasil {action_label} ({total_headings} entri).",
        'headings': [
            {
                'index': h.get('index'),
                'text': h['text'],
                'level': h['level'],
                'type': h.get('type'),
            }
            for h in headings
        ],
    }
