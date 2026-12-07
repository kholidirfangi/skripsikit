"""
Unit & Integration Test Suite for SkripsiKit Automatic Table of Contents
Covers all 10 scenarios required by Phase 8 and tests with real thesis sample files.
"""

import os
import sys
import tempfile
import unittest
from io import BytesIO

# Pastikan import module backend/skripsikit tersedia
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import docx
from docx.shared import Inches, Pt
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from skripsikit.toc import (
    detect_headings,
    insert_table_of_contents,
    enable_word_update_fields,
    find_or_create_toc_location,
    get_available_paragraphs_info,
    resolve_headings_from_payload,
)
from skripsikit.detection import find_section_points
from skripsikit.section_breaks import create_section_breaks
from skripsikit.page_numbering import configure_page_numbers


class TestSkripsiKitTOC(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp()

    def _save_and_reopen(self, doc):
        path = os.path.join(self.temp_dir, "test_doc.docx")
        doc.save(path)
        return docx.Document(path)

    # =========================================================================
    # SCENARIO 1: Dokumen dengan style resmi Heading 1, Heading 2, Heading 3
    # =========================================================================
    def test_scenario_1_heading_styles(self):
        doc = docx.Document()
        doc.add_paragraph("BAB I PENDAHULUAN", style="Heading 1")
        doc.add_paragraph("Isi pendahuluan...")
        doc.add_paragraph("1.1 Latar Belakang", style="Heading 2")
        doc.add_paragraph("Isi latar belakang...")
        doc.add_paragraph("1.1.1 Identifikasi Masalah", style="Heading 3")
        doc.add_paragraph("Isi identifikasi...")

        headings = detect_headings(doc)
        self.assertEqual(len(headings), 3)
        self.assertEqual(headings[0]["level"], 1)
        self.assertEqual(headings[0]["text"], "BAB I PENDAHULUAN")
        self.assertEqual(headings[1]["level"], 2)
        self.assertEqual(headings[1]["text"], "1.1 Latar Belakang")
        self.assertEqual(headings[2]["level"], 3)
        self.assertEqual(headings[2]["text"], "1.1.1 Identifikasi Masalah")

        result = insert_table_of_contents(doc, headings)
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["headings_count"], 3)

        reopened = self._save_and_reopen(doc)
        texts = [p.text for p in reopened.paragraphs]
        self.assertIn("DAFTAR ISI", texts)
        self.assertTrue(any("BAB I PENDAHULUAN" in t for t in texts))

    # =========================================================================
    # SCENARIO 2: Dokumen dengan BAB I sampai BAB V (termasuk judul 2 baris)
    # =========================================================================
    def test_scenario_2_bab_i_through_bab_v(self):
        doc = docx.Document()
        # BAB I dua baris terpisah
        doc.add_paragraph("BAB I")
        doc.add_paragraph("PENDAHULUAN")
        doc.add_paragraph("Teks bab 1...")

        # BAB II satu baris
        doc.add_paragraph("BAB II TINJAUAN PUSTAKA")
        doc.add_paragraph("Teks bab 2...")

        # BAB III dengan baris baru (\n) di dalam paragraf yang sama
        doc.add_paragraph("BAB III\nMETODOLOGI PENELITIAN")
        doc.add_paragraph("Teks bab 3...")

        # BAB IV
        doc.add_paragraph("BAB IV HASIL DAN PEMBAHASAN")
        doc.add_paragraph("Teks bab 4...")

        # BAB V
        doc.add_paragraph("BAB V PENUTUP")
        doc.add_paragraph("Teks bab 5...")

        headings = detect_headings(doc)
        chapter_headings = [h for h in headings if h["type"] == "BAB"]
        self.assertEqual(len(chapter_headings), 5)
        self.assertIn("PENDAHULUAN", chapter_headings[0]["text"])
        self.assertIn("TINJAUAN PUSTAKA", chapter_headings[1]["text"])
        self.assertIn("METODOLOGI PENELITIAN", chapter_headings[2]["text"])
        self.assertIn("HASIL DAN PEMBAHASAN", chapter_headings[3]["text"])
        self.assertIn("PENUTUP", chapter_headings[4]["text"])

        result = insert_table_of_contents(doc, headings)
        self.assertEqual(result["status"], "success")
        reopened = self._save_and_reopen(doc)
        self.assertTrue(len(reopened.paragraphs) > 5)

    # =========================================================================
    # SCENARIO 3: Subbab bernomor (1.1, 1.2, 1.2.1) tanpa style resmi Heading
    # =========================================================================
    def test_scenario_3_numbered_headings(self):
        doc = docx.Document()
        doc.add_paragraph("BAB I PENDAHULUAN")
        doc.add_paragraph("1.1 Latar Belakang Masalah")
        doc.add_paragraph("Paragraf penjelasan latar belakang...")
        doc.add_paragraph("1.2 Rumusan Masalah")
        doc.add_paragraph("1.2.1 Batasan Masalah")
        doc.add_paragraph("1.2.2 Masalah Pokok")
        doc.add_paragraph("1.3 Tujuan Penelitian")

        headings = detect_headings(doc)
        texts = [h["text"] for h in headings]
        self.assertIn("BAB I PENDAHULUAN", texts)
        self.assertIn("1.1 Latar Belakang Masalah", texts)
        self.assertIn("1.2 Rumusan Masalah", texts)
        self.assertIn("1.2.1 Batasan Masalah", texts)
        self.assertIn("1.2.2 Masalah Pokok", texts)
        self.assertIn("1.3 Tujuan Penelitian", texts)

        # Cek level
        h_dict = {h["text"]: h["level"] for h in headings}
        self.assertEqual(h_dict["BAB I PENDAHULUAN"], 1)
        self.assertEqual(h_dict["1.1 Latar Belakang Masalah"], 2)
        self.assertEqual(h_dict["1.2.1 Batasan Masalah"], 3)

    # =========================================================================
    # SCENARIO 4: Dokumen dengan bagian awal (preliminary sections)
    # =========================================================================
    def test_scenario_4_preliminary_sections(self):
        doc = docx.Document()
        doc.add_paragraph("HALAMAN JUDUL")
        doc.add_paragraph("NOTA DINAS PEMBIMBING")
        doc.add_paragraph("LEMBAR PENGESAHAN")
        doc.add_paragraph("SURAT PERNYATAAN KEASLIAN")
        doc.add_paragraph("MOTTO")
        doc.add_paragraph("PERSEMBAHAN")
        doc.add_paragraph("KATA PENGANTAR")
        doc.add_paragraph("DAFTAR TABEL")
        doc.add_paragraph("DAFTAR GAMBAR")
        doc.add_paragraph("ABSTRAK")
        doc.add_paragraph("ABSTRACT")
        doc.add_paragraph("BAB I PENDAHULUAN")

        headings = detect_headings(doc)
        texts = [h["text"] for h in headings]
        # Judul halaman awal & lembar administratif resmi ikut masuk ke TOC sesuai format standar skripsi
        self.assertIn("HALAMAN JUDUL", texts)
        self.assertIn("NOTA DINAS PEMBIMBING", texts)
        self.assertIn("LEMBAR PENGESAHAN", texts)
        self.assertIn("SURAT PERNYATAAN KEASLIAN", texts)
        self.assertIn("MOTTO", texts)
        self.assertIn("PERSEMBAHAN", texts)

        # Bagian preliminary lainnya wajib masuk ke TOC
        self.assertIn("KATA PENGANTAR", texts)
        self.assertIn("DAFTAR TABEL", texts)
        self.assertIn("DAFTAR GAMBAR", texts)
        self.assertIn("ABSTRAK", texts)
        self.assertIn("ABSTRACT", texts)

        # Pastikan seluruh preliminary yang diterima berada di level 1
        for h in headings:
            if h["type"] == "PRELIMINARY":
                self.assertEqual(h["level"], 1)

    # =========================================================================
    # SCENARIO 5: Dokumen yang SUDAH memiliki Daftar Isi lama (replace, tidak duplikat)
    # =========================================================================
    def test_scenario_5_existing_table_of_contents(self):
        doc = docx.Document()
        doc.add_paragraph("KATA PENGANTAR")
        doc.add_paragraph("Teks kata pengantar...")
        # Daftar isi lama
        doc.add_paragraph("DAFTAR ISI")
        doc.add_paragraph("BAB I PENDAHULUAN\t1")
        doc.add_paragraph("BAB II TINJAUAN PUSTAKA\t10")
        doc.add_paragraph("DAFTAR TABEL")
        doc.add_paragraph("BAB I PENDAHULUAN")
        doc.add_paragraph("1.1 Latar Belakang")
        doc.add_paragraph("BAB II TINJAUAN PUSTAKA")
        doc.add_paragraph("2.1 Teori Dasar")

        # Entri lama dengan tab+halaman tidak boleh ikut terdeteksi; judul DAFTAR ISI masuk tepat 1x sebagai preliminary
        headings = detect_headings(doc)
        texts = [h["text"] for h in headings]
        self.assertEqual(texts.count("DAFTAR ISI"), 1)

        # Entri lama dengan tab+halaman tidak boleh ikut terdeteksi
        self.assertNotIn("BAB I PENDAHULUAN\t1", texts)

        res = insert_table_of_contents(doc, headings)
        self.assertEqual(res["action"], "replaced")

        reopened = self._save_and_reopen(doc)
        daftar_isi_count = sum(1 for p in reopened.paragraphs if p.text.strip().upper() == "DAFTAR ISI")
        self.assertEqual(daftar_isi_count, 1, "DAFTAR ISI harus tepat satu, tidak boleh duplikat!")

    # =========================================================================
    # SCENARIO 6: Paragraf isi yang mirip heading (hindari false positive)
    # =========================================================================
    def test_scenario_6_body_resembling_headings(self):
        doc = docx.Document()
        doc.add_paragraph("BAB I PENDAHULUAN")
        # Paragraf naratif yang memuat kata bab
        doc.add_paragraph("Pada bab ini penulis menguraikan mengenai fenomena yang terjadi di lapangan.")
        # Keterangan tabel dan gambar
        doc.add_paragraph("Tabel 1.1 Data Statistik Pertumbuhan Ekonomi Tahun 2020-2024")
        doc.add_paragraph("Gambar 2.1 Skema Alur Penelitian Kualitatif")
        # Paragraf dengan angka desimal atau NIM
        doc.add_paragraph("19.23024")
        doc.add_paragraph("Nilai 1.25 merupakan rasio likuiditas yang diperoleh dari laporan keuangan.")
        # Kalimat biasa panjang yang berakhiran titik
        doc.add_paragraph("1.1 Penelitian ini bertujuan untuk menguji hipotesis bahwa ada pengaruh signifikan antara variabel X terhadap Y.")

        headings = detect_headings(doc)
        detected_texts = [h["text"] for h in headings]

        self.assertNotIn("Pada bab ini penulis menguraikan mengenai fenomena yang terjadi di lapangan.", detected_texts)
        self.assertNotIn("Tabel 1.1 Data Statistik Pertumbuhan Ekonomi Tahun 2020-2024", detected_texts)
        self.assertNotIn("Gambar 2.1 Skema Alur Penelitian Kualitatif", detected_texts)
        self.assertNotIn("19.23024", detected_texts)
        self.assertNotIn("Nilai 1.25 merupakan rasio likuiditas yang diperoleh dari laporan keuangan.", detected_texts)

    # =========================================================================
    # SCENARIO 7: Dokumen tanpa heading sama sekali (graceful handling)
    # =========================================================================
    def test_scenario_7_no_detectable_headings(self):
        doc = docx.Document()
        doc.add_paragraph("Ini adalah dokumen teks biasa tanpa struktur bab atau heading apapun.")
        doc.add_paragraph("Paragraf kedua berisi penjelasan umum mengenai suatu topik.")

        headings = detect_headings(doc)
        self.assertEqual(len(headings), 0)

        # Proses TOC tidak boleh crash atau merusak file
        res = insert_table_of_contents(doc, headings)
        self.assertEqual(res["status"], "no_headings")

        reopened = self._save_and_reopen(doc)
        self.assertEqual(len(reopened.paragraphs), 2)
        self.assertEqual(reopened.paragraphs[0].text, "Ini adalah dokumen teks biasa tanpa struktur bab atau heading apapun.")

    # =========================================================================
    # SCENARIO 8: Dokumen dengan tabel, elemen gambar, dan multiple section breaks
    # =========================================================================
    def test_scenario_8_tables_images_and_section_breaks(self):
        doc = docx.Document()
        doc.add_paragraph("BAB I PENDAHULUAN")
        doc.add_paragraph("1.1 Latar Belakang")

        # Tambahkan tabel
        table = doc.add_table(rows=2, cols=2)
        table.cell(0, 0).text = "Kolom A"
        table.cell(0, 1).text = "Kolom B"
        table.cell(1, 0).text = "Data 1"
        table.cell(1, 1).text = "Data 2"

        # Tambahkan section baru
        sec2 = doc.add_section()
        sec2_para = doc.add_paragraph("BAB II KAJIAN PUSTAKA")
        doc.add_paragraph("2.1 Landasan Teori")

        initial_sections_count = len(doc.sections)
        initial_tables_count = len(doc.tables)

        headings = detect_headings(doc)
        res = insert_table_of_contents(doc, headings)
        self.assertEqual(res["status"], "success")

        reopened = self._save_and_reopen(doc)
        # Verifikasi integritas tabel dan section
        self.assertEqual(len(reopened.tables), initial_tables_count)
        self.assertEqual(reopened.tables[0].cell(0, 0).text, "Kolom A")
        self.assertEqual(len(reopened.sections), initial_sections_count)

    # =========================================================================
    # SCENARIO 9: Dokumen dengan DAFTAR PUSTAKA dan LAMPIRAN
    # =========================================================================
    def test_scenario_9_daftar_pustaka_and_lampiran(self):
        doc = docx.Document()
        doc.add_paragraph("BAB I PENDAHULUAN")
        doc.add_paragraph("DAFTAR PUSTAKA")
        doc.add_paragraph("LAMPIRAN")

        headings = detect_headings(doc)
        types = [h["type"] for h in headings]
        self.assertIn("BACK_MATTER", types)

        h_pustaka = next(h for h in headings if "DAFTAR PUSTAKA" in h["text"])
        self.assertEqual(h_pustaka["level"], 1)

        h_lampiran = next(h for h in headings if "LAMPIRAN" in h["text"])
        self.assertEqual(h_lampiran["level"], 1)

    # =========================================================================
    # SCENARIO 10: Dokumen dengan jumlah bab non-standar (misal 3 bab atau 6 bab)
    # =========================================================================
    def test_scenario_10_nonstandard_chapters(self):
        doc = docx.Document()
        doc.add_paragraph("BAB I PENGENALAN SISTEM")
        doc.add_paragraph("BAB II PERANCANGAN ARSITEKTUR")
        doc.add_paragraph("BAB III IMPLEMENTASI DAN PENGUJIAN")

        headings = detect_headings(doc)
        chapter_headings = [h for h in headings if h["type"] == "BAB"]
        self.assertEqual(len(chapter_headings), 3, "Harus mendukung dokumen dengan 3 bab tanpa asumsi 5 bab")

        res = insert_table_of_contents(doc, headings)
        self.assertEqual(res["status"], "success")
        self.assertEqual(res["headings_count"], 3)

    # =========================================================================
    # SCENARIO 11: Eksklusi Halaman Sampul, Nama Mahasiswa, dan Lembar Administratif
    # =========================================================================
    def test_scenario_11_cover_and_administrative_exclusion(self):
        doc = docx.Document()
        # Elemen Halaman Judul & Cover
        p_judul = doc.add_paragraph("PENGARUH MEDIA PEMBELAJARAN TERHADAP HASIL BELAJAR")
        p_skripsi = doc.add_paragraph("SKRIPSI")
        p_oleh = doc.add_paragraph("Oleh:")
        p_mhs = doc.add_paragraph("KHOLIFATUL MASITOH")
        p_nim = doc.add_paragraph("NIM: 20116948")
        p_prodi = doc.add_paragraph("PROGRAM STUDI PENDIDIKAN AGAMA ISLAM")
        p_fak = doc.add_paragraph("FAKULTAS TARBIYAH")
        p_inst = doc.add_paragraph("INSTITUT AGAMA ISLAM NAHDLATUL ULAMA (IAINU) KEBUMEN")
        
        # Lembar Administratif
        p_nota = doc.add_paragraph("NOTA DINAS PEMBIMBING")
        p_peng = doc.add_paragraph("HALAMAN PENGESAHAN")
        p_perny = doc.add_paragraph("SURAT PERNYATAAN KEASLIAN")

        # Berikan style Heading 1 atau bold pada beberapa elemen cover untuk menguji ketahanan
        p_mhs.runs[0].bold = True
        p_skripsi.runs[0].bold = True

        # Bagian resmi yang sah
        doc.add_paragraph("ABSTRAK")
        doc.add_paragraph("KATA PENGANTAR")
        doc.add_paragraph("BAB I PENDAHULUAN")
        doc.add_paragraph("1.1 Latar Belakang")

        headings = detect_headings(doc)
        texts = [h["text"] for h in headings]

        # Pastikan elemen teks cover/identitas ditolak, namun judul halaman resmi tetap masuk
        self.assertNotIn("PENGARUH MEDIA PEMBELAJARAN TERHADAP HASIL BELAJAR", texts)
        self.assertNotIn("Oleh:", texts)
        self.assertNotIn("KHOLIFATUL MASITOH", texts)
        self.assertNotIn("NIM: 20116948", texts)
        self.assertNotIn("PROGRAM STUDI PENDIDIKAN AGAMA ISLAM", texts)
        self.assertNotIn("FAKULTAS TARBIYAH", texts)
        self.assertNotIn("INSTITUT AGAMA ISLAM NAHDLATUL ULAMA (IAINU) KEBUMEN", texts)

        # Pastikan bagian resmi (cover title SKRIPSI, Nota Dinas, Pengesahan, Pernyataan, Abstrak, dst.) tetap terdeteksi
        self.assertIn("SKRIPSI", texts)
        self.assertIn("NOTA DINAS PEMBIMBING", texts)
        self.assertIn("HALAMAN PENGESAHAN", texts)
        self.assertIn("SURAT PERNYATAAN KEASLIAN", texts)
        self.assertIn("ABSTRAK", texts)
        self.assertIn("KATA PENGANTAR", texts)
        self.assertIn("BAB I PENDAHULUAN", texts)
        self.assertIn("1.1 Latar Belakang", texts)

    # =========================================================================
    # SCENARIO 12: Eksklusi Sitasi Tebal dan Paragraf Naratif yang Diawali Kata Tertentu
    # =========================================================================
    def test_scenario_12_citations_and_narrative_sentences(self):
        doc = docx.Document()
        doc.add_paragraph("BAB I PENDAHULUAN")
        doc.add_paragraph("1.1 Latar Belakang")

        # Paragraf tubuh yang diawali kata "Pernyataan"
        doc.add_paragraph(
            "Pernyataan diatas senada dengan yang disampaikan oleh guru PAI, beliau mengatakan bahwa pembelajaran aktif sangat membantu:"
        )

        # Kalimat naratif yang diawali kata "Kesimpulan"
        doc.add_paragraph(
            "Kesimpulan sementara yang dapat ditarik adalah variabel X berkorelasi positif dengan variabel Y."
        )

        # Sitasi tebal dalam tanda kurung
        p_cite1 = doc.add_paragraph("(Slameto, 2013)")
        p_cite1.runs[0].bold = True

        p_cite2 = doc.add_paragraph("(Nurlina Arliani, 2022)")
        p_cite2.runs[0].bold = True

        doc.add_paragraph("1.2 Rumusan Masalah")

        headings = detect_headings(doc)
        texts = [h["text"] for h in headings]

        self.assertNotIn(
            "Pernyataan diatas senada dengan yang disampaikan oleh guru PAI, beliau mengatakan bahwa pembelajaran aktif sangat membantu:",
            texts
        )
        self.assertNotIn(
            "Kesimpulan sementara yang dapat ditarik adalah variabel X berkorelasi positif dengan variabel Y.",
            texts
        )
        self.assertNotIn("(Slameto, 2013)", texts)
        self.assertNotIn("(Nurlina Arliani, 2022)", texts)

        self.assertIn("BAB I PENDAHULUAN", texts)
        self.assertIn("1.1 Latar Belakang", texts)
        self.assertIn("1.2 Rumusan Masalah", texts)

    # =========================================================================
    # SCENARIO 13: DAFTAR ISI Lama yang Diikuti Beberapa Paragraf Kosong
    # =========================================================================
    def test_scenario_13_existing_toc_with_multiple_empty_paragraphs(self):
        doc = docx.Document()
        doc.add_paragraph("KATA PENGANTAR")
        doc.add_paragraph("DAFTAR ISI")
        # Paragraf kosong beruntun di bawah DAFTAR ISI
        doc.add_paragraph("")
        doc.add_paragraph("")
        doc.add_paragraph("BAB I PENDAHULUAN\t1")
        doc.add_paragraph("1.1 Latar Belakang\t2")
        # Paragraf kosong beruntun setelah entri TOC lama
        doc.add_paragraph("")
        doc.add_paragraph("")
        doc.add_paragraph("")
        # Heading bab dokumen asli
        doc.add_paragraph("BAB I PENDAHULUAN")
        doc.add_paragraph("1.1 Latar Belakang")
        doc.add_paragraph("1.2 Rumusan Masalah")

        headings = detect_headings(doc)
        texts = [h["text"] for h in headings]

        self.assertEqual(texts.count("DAFTAR ISI"), 1)
        self.assertNotIn("BAB I PENDAHULUAN\t1", texts)
        self.assertNotIn("1.1 Latar Belakang\t2", texts)

        self.assertIn("KATA PENGANTAR", texts)
        self.assertIn("BAB I PENDAHULUAN", texts)
        self.assertIn("1.1 Latar Belakang", texts)
        self.assertIn("1.2 Rumusan Masalah", texts)

        # Uji juga pembersihan pada find_or_create_toc_location
        res = find_or_create_toc_location(doc, headings)
        self.assertEqual(res["action"], "replaced")

        reopened = self._save_and_reopen(doc)
        reopened_texts = [p.text.strip() for p in reopened.paragraphs if p.text.strip()]
        # Pastikan BAB I PENDAHULUAN dokumen asli TIDAK ikut terhapus
        self.assertIn("BAB I PENDAHULUAN", reopened_texts)
        self.assertIn("1.1 Latar Belakang", reopened_texts)
        self.assertIn("1.2 Rumusan Masalah", reopened_texts)

    # =========================================================================
    # SCENARIO 14: Sinkronisasi Outline Level & PAGEREF untuk Dokumen Berstyle Normal
    # =========================================================================
    def test_scenario_14_word_native_sync_outline_levels_and_pageref(self):
        doc = docx.Document()
        # Dokumen skripsi tanpa Heading style sama sekali (semua style Normal/tebal)
        doc.add_paragraph("KATA PENGANTAR")
        doc.add_paragraph("BAB I")
        doc.add_paragraph("PENDAHULUAN")
        doc.add_paragraph("1.1 Latar Belakang Masalah")
        doc.add_paragraph("1.1.1 Identifikasi Masalah")
        doc.add_paragraph("BAB II TINJAUAN PUSTAKA")
        doc.add_paragraph("DAFTAR PUSTAKA")

        headings = detect_headings(doc)
        self.assertEqual(len(headings), 6)

        # Jalankan insert_table_of_contents
        res = insert_table_of_contents(doc, headings)
        self.assertEqual(res["status"], "success")

        reopened = self._save_and_reopen(doc)

        # Verifikasi bahwa heading dalam dokumen telah disematkan outline level dan style Heading
        headings_found_with_outline = 0
        for p in reopened.paragraphs:
            pPr = p._element.find(qn("w:pPr"))
            if pPr is not None:
                outline = pPr.find(qn("w:outlineLvl"))
                if outline is not None:
                    headings_found_with_outline += 1

        self.assertGreaterEqual(
            headings_found_with_outline,
            5,
            "Heading paragraf di body dokumen harus memiliki outlineLvl agar Word tidak menampilkan 'No table of contents entries found'."
        )

        # Verifikasi field PAGEREF dan w:instrText pada TOC
        toc_xml = "".join(p._element.xml for p in reopened.paragraphs if "TOC" in p._element.xml or "PAGEREF" in p._element.xml)
        self.assertIn("PAGEREF", toc_xml)
        self.assertIn("TOC \\o \"1-3\" \\h \\z \\u", toc_xml)

    # =========================================================================
    # SCENARIO 15: Deteksi Heading Berakhiran Titik dan Tanpa Awalan Kata BAB
    # =========================================================================
    def test_scenario_15_headings_with_trailing_dots_and_no_bab_prefix(self):
        doc = docx.Document()
        doc.add_paragraph("PENDAHULUAN", style="Heading 1")
        doc.add_paragraph("1.1 Latar Belakang Masalah.")
        doc.add_paragraph("1.2 Rumusan Masalah:")
        doc.add_paragraph("1.2.1 Identifikasi Masalah.")
        doc.add_paragraph("TINJAUAN PUSTAKA", style="Heading 1")
        doc.add_paragraph("2.1 Kajian Teori.")

        headings = detect_headings(doc)
        texts = [h["text"] for h in headings]

        self.assertIn("PENDAHULUAN", texts)
        self.assertIn("1.1 Latar Belakang Masalah.", texts)
        self.assertIn("1.2 Rumusan Masalah:", texts)
        self.assertIn("1.2.1 Identifikasi Masalah.", texts)
        self.assertIn("TINJAUAN PUSTAKA", texts)
        self.assertIn("2.1 Kajian Teori.", texts)

    # =========================================================================
    # SCENARIO 16: Word Auto-Numbering (<w:numPr>) untuk Subbab A, B, C & 1, 2
    # =========================================================================
    def test_scenario_16_word_auto_numbering_prefixes(self):
        doc = docx.Document()
        # Tambahkan numbering.xml minimal dengan upperLetter (numId=1) dan decimal (numId=2)
        numbering_part = doc.part.numbering_part
        num_el = numbering_part.element
        abs_xml = (
            '<w:abstractNum xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" w:abstractNumId="99">'
            '  <w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="upperLetter"/><w:lvlText w:val="%1."/></w:lvl>'
            '  <w:lvl w:ilvl="1"><w:start w:val="1"/><w:numFmt w:val="decimal"/><w:lvlText w:val="%2."/></w:lvl>'
            '</w:abstractNum>'
        )
        num_xml = (
            '<w:num xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" w:numId="99">'
            '  <w:abstractNumId w:val="99"/>'
            '</w:num>'
        )
        from lxml import etree
        num_el.insert(0, etree.fromstring(abs_xml))
        num_el.append(etree.fromstring(num_xml))

        def add_num_para(text, ilvl, bold=True):
            p = doc.add_paragraph(text)
            if p.runs:
                p.runs[0].bold = bold
            pPr = p._element.get_or_add_pPr()
            numPr = OxmlElement("w:numPr")
            il = OxmlElement("w:ilvl")
            il.set(qn("w:val"), str(ilvl))
            ni = OxmlElement("w:numId")
            ni.set(qn("w:val"), "99")
            numPr.append(il)
            numPr.append(ni)
            pPr.append(numPr)
            return p

        doc.add_paragraph("BAB I PENDAHULUAN")
        add_num_para("Latar Belakang Masalah", 0, bold=True)
        add_num_para("Pembatasan Masalah", 0, bold=True)
        add_num_para("Fokus Utama", 1, bold=True)
        add_num_para("Fokus Tambahan", 1, bold=True)
        add_num_para("Rumusan Masalah", 0, bold=False)  # Tetap terdeteksi karena berbagi numId/ilvl dengan sibling bold

        headings = detect_headings(doc)
        texts = [h["text"] for h in headings]

        self.assertIn("A. Latar Belakang Masalah", texts)
        self.assertIn("B. Pembatasan Masalah", texts)
        self.assertIn("C. Rumusan Masalah", texts)
        # Pada struktur subbab A/B/C, item list angka (1., 2.) di dalam subbab tidak ikut mengotori TOC
        self.assertNotIn("1. Fokus Utama", texts)
        self.assertNotIn("2. Fokus Tambahan", texts)

        res = insert_table_of_contents(doc, headings)
        self.assertEqual(res["status"], "success")
        reopened = self._save_and_reopen(doc)
        reopened_texts = [p.text for p in reopened.paragraphs]
        self.assertTrue(any("A. Latar Belakang Masalah" in t for t in reopened_texts))
        self.assertTrue(any("B. Pembatasan Masalah" in t for t in reopened_texts))
        self.assertTrue(any("C. Rumusan Masalah" in t for t in reopened_texts))

    # =========================================================================
    # SCENARIO 18: Struktur Lengkap Skripsi IAINU/UIN (Front-Matter -> BAB I..V -> A/B/C -> Lampiran)
    # =========================================================================
    def test_scenario_18_standard_lettered_thesis_with_front_matter(self):
        doc = docx.Document()
        doc.add_paragraph("SKRIPSI")
        doc.add_paragraph("JUDUL SKRIPSI KAJIAN PENDIDIKAN")
        doc.add_paragraph("SKRIPSI")  # duplikat di halaman pengesahan tidak boleh muncul 2x
        doc.add_paragraph("NOTA DINAS PEMBIMBING")
        doc.add_paragraph("LEMBAR PENGESAHAN")
        doc.add_paragraph("PERNYATAAN")
        doc.add_paragraph("MOTTO")
        doc.add_paragraph("LEMBAR PERSEMBAHAN")
        doc.add_paragraph("ABSTRAK")
        doc.add_paragraph("ABSTACT")
        doc.add_paragraph("KATA PENGANTAR")
        doc.add_paragraph("DAFTAR ISI")
        doc.add_paragraph("BAB I PENDAHULUAN", style="Heading 1")
        doc.add_paragraph("A. Latar Belakang Masalah", style="Heading 2")
        doc.add_paragraph("1. Sub poin tidak perlu masuk TOC", style="Heading 3")
        doc.add_paragraph("B. Pembatasan Masalah", style="Heading 2")
        doc.add_paragraph("BAB V PENUTUP", style="Heading 1")
        doc.add_paragraph("A. Kesimpulan", style="Heading 2")
        doc.add_paragraph("B. Saran", style="Heading 2")
        doc.add_paragraph("C. Penutup", style="Heading 2")
        doc.add_paragraph("DAFTAR PUSTAKA", style="Heading 1")
        doc.add_paragraph("LAMPIRAN", style="Heading 1")

        headings = detect_headings(doc)
        texts = [h["text"] for h in headings]

        expected_order = [
            "SKRIPSI",
            "NOTA DINAS PEMBIMBING",
            "LEMBAR PENGESAHAN",
            "PERNYATAAN",
            "MOTTO",
            "LEMBAR PERSEMBAHAN",
            "ABSTRAK",
            "ABSTACT",
            "KATA PENGANTAR",
            "DAFTAR ISI",
            "BAB I PENDAHULUAN",
            "A. Latar Belakang Masalah",
            "B. Pembatasan Masalah",
            "BAB V PENUTUP",
            "A. Kesimpulan",
            "B. Saran",
            "C. Penutup",
            "DAFTAR PUSTAKA",
            "LAMPIRAN",
        ]
        self.assertEqual(texts, expected_order)

    # =========================================================================
    # SCENARIO 19: Pelestarian Isi & Format Asli Dokumen (Non-Destructive)
    # =========================================================================
    def test_scenario_19_content_and_formatting_preservation(self):
        from docx.shared import RGBColor
        doc = docx.Document()
        doc.add_paragraph("KATA PENGANTAR")
        p_toc = doc.add_paragraph("DAFTAR ISI")
        # Buat old TOC terbungkus <w:sdt><w:sdtContent>...</w:sdtContent></w:sdt> tepat di bawah DAFTAR ISI
        from lxml import etree
        sdt = etree.fromstring(
            '<w:sdt xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '  <w:sdtContent>'
            '    <w:p><w:pPr><w:pStyle w:val="TOC1"/></w:pPr><w:r><w:t>BAB I\t1</w:t></w:r></w:p>'
            '  </w:sdtContent>'
            '</w:sdt>'
        )
        p_toc._element.addnext(sdt)

        # Paragraf BAB 2-baris dengan font kustom Arial 14pt + warna kustom
        p_bab = doc.add_paragraph()
        r_bab = p_bab.add_run("BAB I")
        r_bab.font.name = "Arial"
        r_bab.font.size = Pt(14)
        r_bab.font.bold = True
        r_bab.font.color.rgb = RGBColor(0x11, 0x22, 0x33)

        p_judul_bab = doc.add_paragraph()
        r_j = p_judul_bab.add_run("PENDAHULUAN")
        r_j.font.name = "Arial"
        r_j.font.size = Pt(14)
        r_j.font.bold = True

        # Subbab dengan italic pada kata asing
        p_sub = doc.add_paragraph()
        r_s1 = p_sub.add_run("A. Metode ")
        r_s1.font.bold = True
        r_s2 = p_sub.add_run("Qualitative Research")
        r_s2.font.bold = True
        r_s2.font.italic = True

        p_body = doc.add_paragraph("Paragraf isi utama skripsi yang tidak boleh berubah sama sekali.")

        res = insert_table_of_contents(doc)
        self.assertEqual(res["status"], "success")
        reopened = self._save_and_reopen(doc)

        # Pastikan <w:sdt> kosong bekas TOC lama sudah dibersihkan
        self.assertEqual(len(reopened.element.body.xpath(".//w:sdt")), 0)

        # Pastikan BAB I dan PENDAHULUAN tetap 2 paragraf utuh dan font/ukuran/warna/style asli terjaga
        non_toc_paras = []
        for p in reopened.paragraphs:
            pPr = p._element.find(qn("w:pPr"))
            pStyle = pPr.find(qn("w:pStyle")) if pPr is not None else None
            xml_st = pStyle.get(qn("w:val"), "") if pStyle is not None else ""
            if not xml_st.upper().startswith("TOC"):
                non_toc_paras.append(p)
        texts_preserved = [p.text.strip() for p in non_toc_paras if p.text.strip()]
        self.assertIn("BAB I", texts_preserved)
        self.assertIn("PENDAHULUAN", texts_preserved)
        self.assertIn("Paragraf isi utama skripsi yang tidak boleh berubah sama sekali.", texts_preserved)

        p_bab_out = next(p for p in non_toc_paras if p.text.strip() == "BAB I")
        self.assertEqual(p_bab_out.style.name, "Normal")
        self.assertEqual(p_bab_out.runs[0].font.name, "Arial")
        self.assertEqual(p_bab_out.runs[0].font.size, Pt(14))
        self.assertEqual(p_bab_out.runs[0].font.color.rgb, RGBColor(0x11, 0x22, 0x33))

        p_sub_out = next(p for p in non_toc_paras if p.text.strip().startswith("A. Metode"))
        self.assertTrue(p_sub_out.runs[1].font.italic)

    # =========================================================================
    # SCENARIO 20: Deteksi Subbab Partial Bold / Tanpa Spasi & Tambah Manual
    # =========================================================================
    def test_scenario_20_missed_subchapters_and_manual_payload(self):
        doc = docx.Document()
        doc.add_paragraph("BAB I PENDAHULUAN", style="Heading 1")
        doc.add_paragraph("A. Latar Belakang Masalah", style="Heading 2")
        # Subbab tanpa spasi setelah titik
        p_nospace = doc.add_paragraph()
        r_ns = p_nospace.add_run("B.Pembatasan Masalah")
        r_ns.font.bold = True
        # Paragraf normal yang tidak otomatis terdeteksi sebagai subbab (untuk uji tambah manual)
        doc.add_paragraph("Fokus Tambahan Lapangan")
        doc.add_paragraph("Ini isi paragraf biasa yang menjelaskan kondisi lapangan secara rinci.")

        headings = detect_headings(doc)
        texts = [h["text"] for h in headings]
        self.assertIn("B. Pembatasan Masalah", texts)
        self.assertNotIn("Fokus Tambahan Lapangan", texts)

        # Simulasi user memilih paragraf "Fokus Tambahan Lapangan" lewat Tambah Sub Bab Manual
        avail = get_available_paragraphs_info(doc)
        target_item = next(item for item in avail if item["text"] == "Fokus Tambahan Lapangan")
        payload = [
            {"index": h["index"], "text": h["text"], "level": h["level"], "type": h["type"]}
            for h in headings
        ] + [
            {"index": target_item["toc_index"], "text": "C. Fokus Tambahan Lapangan", "level": 2, "type": "SUBSECTION"}
        ]
        resolved = resolve_headings_from_payload(doc, payload)
        res = insert_table_of_contents(doc, headings=resolved)
        self.assertEqual(res["status"], "success")
        self.assertEqual(res["headings_count"], len(headings) + 1)

        reopened = self._save_and_reopen(doc)
        toc_lines = []
        for p in reopened.paragraphs:
            pPr = p._element.find(qn("w:pPr"))
            pStyle = pPr.find(qn("w:pStyle")) if pPr is not None else None
            xml_st = pStyle.get(qn("w:val"), "") if pStyle is not None else ""
            if xml_st.upper().startswith("TOC"):
                toc_lines.append(p.text)
        self.assertTrue(any("C. Fokus Tambahan Lapangan" in line for line in toc_lines))

    # =========================================================================
    # SCENARIO 17: Eksklusi Cover Heading 1, Gelar, Back Matter, & Old TOC
    # =========================================================================
    def test_scenario_17_cover_heading1_degree_and_backmatter_exclusion(self):
        doc = docx.Document()
        # Cover title dengan style Heading 1 sebelum ABSTRAK / BAB I
        doc.add_paragraph("ANALISIS IMPLEMENTASI PEMBELAJARAN KITAB KUNING", style="Heading 1")
        doc.add_paragraph("ABSTRAK", style="Heading 1")
        # Old TOC dimulai langsung dengan BAB I PENDAHULUAN\t1
        doc.add_paragraph("DAFTAR ISI")
        p_old1 = doc.add_paragraph("BAB I PENDAHULUAN\t1")
        p_old2 = doc.add_paragraph("A. Latar Belakang\t1")

        # BAB I 2-baris sama-sama Heading 1
        doc.add_paragraph("BAB I", style="Heading 1")
        doc.add_paragraph("PENDAHULUAN", style="Heading 1")
        doc.add_paragraph("A. Latar Belakang")
        doc.add_paragraph("M.Pd")
        doc.add_paragraph("F Tabel")
        doc.add_paragraph("BAB V PENUTUP", style="Heading 1")
        doc.add_paragraph("A. Kesimpulan", style="Heading 2")
        doc.add_paragraph("B. Saran", style="Heading 2")
        doc.add_paragraph("C. Kata Penutup", style="Heading 2")
        doc.add_paragraph("DAFTAR PUSTAKA", style="Heading 1")
        doc.add_paragraph("A.Suciah, (2017) Pengaruh Biaya Operasional.")
        doc.add_paragraph("LAMPIRAN", style="Heading 1")
        doc.add_paragraph("Identitas Pribadi", style="List Paragraph")

        headings = detect_headings(doc)
        texts = [h["text"] for h in headings]

        self.assertNotIn("ANALISIS IMPLEMENTASI PEMBELAJARAN KITAB KUNING", texts)
        self.assertNotIn("M.Pd", texts)
        self.assertNotIn("F Tabel", texts)
        self.assertNotIn("A.Suciah, (2017) Pengaruh Biaya Operasional.", texts)
        self.assertNotIn("Identitas Pribadi", texts)

        self.assertIn("ABSTRAK", texts)
        self.assertIn("BAB I PENDAHULUAN", texts)
        self.assertIn("C. Kata Penutup", texts)
        self.assertIn("DAFTAR PUSTAKA", texts)
        self.assertIn("LAMPIRAN", texts)

        res = insert_table_of_contents(doc, headings)
        self.assertEqual(res["status"], "success")
        reopened = self._save_and_reopen(doc)
        reopened_texts = [p.text.strip() for p in reopened.paragraphs]
        # Pastikan entri old TOC BAB I PENDAHULUAN\t1 tidak tersisa duplikat dengan BAB I PENDAHULUAN\t1 baru hanya 1x
        bab1_toc_lines = [t for t in reopened_texts if t.startswith("BAB I PENDAHULUAN\t")]
        self.assertEqual(len(bab1_toc_lines), 1)

    # =========================================================================
    # INTEGRATION TEST: Full Pipeline dengan Section Breaks & Page Numbering
    # =========================================================================
    def test_full_pipeline_with_page_numbering(self):
        sample_path = "backend/sample_files/test2.docx"
        if not os.path.exists(sample_path):
            self.skipTest(f"{sample_path} tidak ditemukan.")

        doc = docx.Document(sample_path)
        pts = find_section_points(doc)
        self.assertTrue(len(pts) > 0)

        create_section_breaks(doc, pts)
        summary = configure_page_numbers(doc, pts)
        self.assertTrue(len(summary) > 0)

        # Generate TOC
        toc_res = insert_table_of_contents(doc)
        self.assertEqual(toc_res["status"], "success")

        reopened = self._save_and_reopen(doc)
        self.assertTrue(len(reopened.sections) >= 5)

        # Cek updateFields
        uf = reopened.settings.element.find(qn("w:updateFields"))
        self.assertIsNotNone(uf)
        self.assertEqual(uf.get(qn("w:val")), "true")


if __name__ == "__main__":
    unittest.main(verbosity=2)

