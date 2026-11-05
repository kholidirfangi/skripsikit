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
        self.assertIn("HALAMAN JUDUL", texts)
        self.assertIn("NOTA DINAS PEMBIMBING", texts)
        self.assertIn("KATA PENGANTAR", texts)
        self.assertIn("DAFTAR TABEL", texts)
        self.assertIn("DAFTAR GAMBAR", texts)
        self.assertIn("ABSTRAK", texts)
        self.assertIn("ABSTRACT", texts)

        # Pastikan seluruh preliminary berada di level 1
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

        # DAFTAR ISI sendiri TIDAK boleh masuk ke list headings
        headings = detect_headings(doc)
        texts = [h["text"] for h in headings]
        self.assertNotIn("DAFTAR ISI", texts)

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

