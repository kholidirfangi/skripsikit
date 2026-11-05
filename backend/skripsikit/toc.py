import re
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt
from docx.text.paragraph import Paragraph

from .constants import (
    BAB_PATTERN,
    KNOWN_CHAPTER_KEYWORDS,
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
    3. Numbered section headings (1.1, 1.2, 1.2.1, 2.1, A., B.).
    4. Recognizable preliminary & final sections (KATA PENGANTAR, ABSTRAK, DAFTAR PUSTAKA, dsb.).
    5. Conservative formatting-based fallback detection.

    Menghindari:
    - DAFTAR ISI itu sendiri.
    - Entri dari daftar isi lama atau caption tabel/gambar.
    - Paragraf isi biasa / teks panjang.
    - Duplikasi entri berulang.
    """
    all_paras = iter_all_paragraphs(doc)
    headings = []
    diagnostics = {
        "total_paragraphs": len(all_paras),
        "inspected_sample": [],
    }

    in_bab = False
    in_lettered_section = False
    inside_old_toc_block = False

    i = 0
    total_paras = len(all_paras)

    while i < total_paras:
        p = all_paras[i]
        text_raw = p.text.strip()
        text_clean = re.sub(r'\s+', ' ', text_raw)

        style_name, xml_style, heading_level, outline_lvl = get_paragraph_style_info(p)
        in_table = is_inside_table(p)

        # 1. Lewati paragraf kosong
        if not text_clean:
            if inside_old_toc_block and i + 1 < total_paras:
                # Periksa apakah blok TOC lama sudah berakhir
                next_t = all_paras[i + 1].text.strip().upper()
                if (
                    BAB_PATTERN.match(next_t)
                    or any(next_t == kw or next_t.startswith(kw + ' ') for kw in KNOWN_PRELIMINARY_KEYWORDS)
                    or any(next_t == kw or next_t.startswith(kw + ' ') for kw in KNOWN_CHAPTER_KEYWORDS)
                ):
                    inside_old_toc_block = False
            i += 1
            continue

        text_upper = text_clean.upper()

        # 2. Tangani Heading DAFTAR ISI itu sendiri
        if is_toc_title(text_clean):
            inside_old_toc_block = True
            if len(diagnostics["inspected_sample"]) < 20:
                diagnostics["inspected_sample"].append({
                    "index": i,
                    "text": text_clean[:50],
                    "style": style_name,
                    "accepted": False,
                    "rejection_reason": "TOC title (excluded from TOC entries)",
                })
            i += 1
            continue

        # 3. Tangani entri dari Daftar Isi lama di bawah DAFTAR ISI
        if inside_old_toc_block:
            # Periksa apakah ini entri TOC lama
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
                # Jika bukan baris TOC lama dan berupa heading konten nyata, blok TOC lama telah berakhir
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

        # 5. Abaikan keterangan gambar/tabel (Caption)
        if CAPTION_PATTERN.match(text_clean):
            if len(diagnostics["inspected_sample"]) < 20:
                diagnostics["inspected_sample"].append({
                    "index": i,
                    "text": text_clean[:50],
                    "style": style_name,
                    "accepted": False,
                    "rejection_reason": "Caption pattern",
                })
            i += 1
            continue

        # 6. Filter paragraf dalam tabel: hanya terima jika benar-benar heading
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

        # =============================================================
        # PRIORITAS 1: Word Paragraph Styles & Outline Levels
        # =============================================================
        if heading_level is not None:
            if len(text_clean) < 160:
                headings.append({
                    'index': i,
                    'text': text_clean,
                    'level': heading_level,
                    'type': 'HEADING',
                    'paragraph': p,
                })
                if heading_level == 1 and BAB_PATTERN.match(text_upper):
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
            title = text_clean

            # Tangani kasus judul bab 2 baris (Baris 1: BAB I, Baris 2: PENDAHULUAN)
            if (BAB_PATTERN.fullmatch(text_upper) or len(text_upper) <= 12) and i + 1 < total_paras:
                next_p = all_paras[i + 1]
                next_text = re.sub(r'\s+', ' ', next_p.text.strip())
                if (
                    next_text
                    and len(next_text) < 120
                    and not BAB_PATTERN.match(next_text.upper())
                    and not CAPTION_PATTERN.match(next_text)
                    and not TOC_LINE_PATTERN.search(next_text)
                ):
                    title = f"{text_clean} {next_text}"
                    i += 1  # konsumsi paragraf judul bab

            headings.append({
                'index': i,
                'text': title,
                'level': 1,
                'type': 'BAB',
                'paragraph': p,
            })
            i += 1
            continue

        # Bab tanpa kata "BAB" tapi cocok dengan keyword judul bab skripsi
        matched_chapter_kw = False
        for ckw in KNOWN_CHAPTER_KEYWORDS:
            if text_upper == ckw or text_upper.startswith(ckw + ' '):
                if len(text_clean) < 100 and not text_clean.endswith('.'):
                    in_bab = True
                    in_lettered_section = False
                    headings.append({
                        'index': i,
                        'text': text_clean,
                        'level': 1,
                        'type': 'BAB',
                        'paragraph': p,
                    })
                    matched_chapter_kw = True
                    break
        if matched_chapter_kw:
            i += 1
            continue

        # =============================================================
        # PRIORITAS 3: Subbab Bernomor (1.1, 1.2, 1.2.1) & Berhuruf (A., B.)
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

        if in_bab:
            m_let = LETTERED_SUBSECTION_PATTERN.match(text_clean)
            if m_let and len(text_clean) < 120 and not text_clean.endswith('.'):
                in_lettered_section = True
                headings.append({
                    'index': i,
                    'text': text_clean,
                    'level': 2,
                    'type': 'SUBSECTION',
                    'paragraph': p,
                })
                i += 1
                continue

            if in_lettered_section:
                m_num_item = NUMBERED_ITEM_HEADING_PATTERN.match(text_clean)
                if m_num_item and len(text_clean) < 100 and not text_clean.endswith('.'):
                    headings.append({
                        'index': i,
                        'text': text_clean,
                        'level': 3,
                        'type': 'SUBSUBSECTION',
                        'paragraph': p,
                    })
                    i += 1
                    continue

        # =============================================================
        # PRIORITAS 4: Bagian Awal (Preliminary) & Akhir (Back Matter)
        # =============================================================
        matched_prelim = False
        for kw in KNOWN_PRELIMINARY_KEYWORDS:
            if text_upper == kw or text_upper.startswith(kw + ' '):
                if len(text_clean) < 100 and not text_clean.endswith('.'):
                    headings.append({
                        'index': i,
                        'text': text_clean,
                        'level': 1,
                        'type': 'PRELIMINARY',
                        'paragraph': p,
                    })
                    matched_prelim = True
                    break
        if matched_prelim:
            i += 1
            continue

        matched_back = False
        for kw in KNOWN_BACK_MATTER_KEYWORDS:
            if text_upper == kw or text_upper.startswith(kw + ' '):
                if len(text_clean) < 100 and not text_clean.endswith('.'):
                    headings.append({
                        'index': i,
                        'text': text_clean,
                        'level': 1,
                        'type': 'BACK_MATTER',
                        'paragraph': p,
                    })
                    matched_back = True
                    break
        if matched_back:
            i += 1
            continue

        # =============================================================
        # PRIORITAS 5: Fallback Konservatif (Teks Tebal / Header Khusus)
        # =============================================================
        is_bold_title = False
        if p.runs and len(text_clean) < 60 and not text_clean.endswith('.'):
            # Jika seluruh run pada paragraf bernilai bold
            runs_with_text = [r for r in p.runs if r.text.strip()]
            if runs_with_text and all(r.bold for r in runs_with_text):
                is_bold_title = True

        if is_bold_title and (text_clean.isupper() or text_clean.istitle()):
            # Pastikan bukan kalimat naratif
            if len(text_clean.split()) <= 8:
                headings.append({
                    'index': i,
                    'text': text_clean,
                    'level': 2 if in_bab else 1,
                    'type': 'FALLBACK_HEADING',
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
        if is_toc_title(p.text.strip()):
            toc_title_para = p
            toc_title_idx = i
            break

    if toc_title_para is not None:
        # Bersihkan hanya paragraf entri TOC lama di bawah DAFTAR ISI sampai heading nyata berikutnya
        paras_to_remove = []
        for idx in range(toc_title_idx + 1, len(all_paras)):
            p = all_paras[idx]
            text_clean = p.text.strip()
            if not text_clean:
                paras_to_remove.append(p)
                continue

            text_upper = text_clean.upper()
            # Jika paragraf merupakan heading nyata (bukan baris TOC lama), hentikan pembersihan
            if is_old_toc_entry(p, p.text.strip(), text_clean):
                paras_to_remove.append(p)
            elif (
                BAB_PATTERN.match(text_upper)
                or any(text_upper == kw or text_upper.startswith(kw + ' ') for kw in KNOWN_PRELIMINARY_KEYWORDS)
                or any(text_upper == kw or text_upper.startswith(kw + ' ') for kw in KNOWN_CHAPTER_KEYWORDS)
                or any(text_upper == kw or text_upper.startswith(kw + ' ') for kw in KNOWN_BACK_MATTER_KEYWORDS)
            ):
                break
            elif p.style and p.style.name and p.style.name.startswith(('Heading 1', 'Judul 1')):
                break
            else:
                paras_to_remove.append(p)

        for p_rem in paras_to_remove:
            parent = p_rem._element.getparent()
            if parent is not None:
                parent.remove(p_rem._element)

        return {
            'action': 'replaced',
            'title_para': toc_title_para,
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

    if target_para is not None:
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
    }


def _create_toc_entry_paragraph(doc, prev_element, heading, page_str, is_first, is_last, tab_pos):
    r"""
    Membuat satu elemen paragraf entri TOC dengan spesifikasi OpenXML Word native:
    - Gaya TOC1 / TOC2 / TOC3
    - Tab stop kanan dengan dot leader (titik-titik rapi)
    - Indentasi bertingkat sesuai hierarki level
    - Wrapper field code Word TOC (\o "1-3" \h \z \u)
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
        instr.text = r' TOC \o "1-3" \h \z \u '
        fc_sep = OxmlElement('w:fldChar')
        fc_sep.set(qn('w:fldCharType'), 'separate')
        r_fld_begin._element.append(fc_begin)
        r_fld_begin._element.append(instr)
        r_fld_begin._element.append(fc_sep)

    # Teks Heading
    r_text = para.add_run(heading['text'])
    r_text.font.name = 'Times New Roman'
    r_text.font.size = Pt(12)
    if lvl == 1:
        if heading.get('type') in ('BAB', 'BACK_MATTER'):
            r_text.font.bold = True

    # Tab pemisah ke nomor halaman
    r_tab = para.add_run()
    tab_char = OxmlElement('w:tab')
    r_tab._element.append(tab_char)

    # Nomor halaman estimasi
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
    2. Menempatkan atau memperbarui bagian DAFTAR ISI.
    3. Membangun field TOC native Microsoft Word dengan dot leader dan indentasi.
    4. Mengaktifkan updateFields agar Word memperbarui nomor halaman presisi saat dibuka.
    5. Mengembalikan ringkasan proses yang informatif.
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

    loc_info = find_or_create_toc_location(doc, headings)
    title_para = loc_info['title_para']
    tab_pos = _get_tab_stop_pos(doc)

    # Hitung estimasi nomor halaman awal
    curr_roman = 1
    curr_arabic = 1
    seen_first_bab = False

    curr_element = title_para._element
    total_headings = len(headings)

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
        )

    # Aktifkan update otomatis saat dokumen dibuka di Microsoft Word
    enable_word_update_fields(doc)

    action_label = "diperbarui" if loc_info['action'] == 'replaced' else "dibuat baru"

    return {
        'status': 'success',
        'headings_count': total_headings,
        'action': loc_info['action'],
        'message': f"Daftar Isi otomatis berhasil {action_label} ({total_headings} entri).",
        'headings': [{'text': h['text'], 'level': h['level'], 'type': h.get('type')} for h in headings],
    }
