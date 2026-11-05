"""
API Unit & Integration Tests for SkripsiKit Backend Endpoints
Tests detect, process, and download functions directly with asyncio.
"""

import os
import sys
import json
import asyncio
import unittest
from io import BytesIO

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import docx
from starlette.datastructures import UploadFile
from api import detect, process, download


class TestSkripsiKitAPIEndpoints(unittest.TestCase):
    def _create_sample_docx_bytes(self):
        doc = docx.Document()
        doc.add_paragraph("HALAMAN JUDUL")
        doc.add_paragraph("KATA PENGANTAR")
        doc.add_paragraph("BAB I PENDAHULUAN")
        doc.add_paragraph("1.1 Latar Belakang")
        doc.add_paragraph("Isi latar belakang penelitian...")
        doc.add_paragraph("BAB II KAJIAN PUSTAKA")
        doc.add_paragraph("2.1 Teori Utama")
        doc.add_paragraph("DAFTAR PUSTAKA")

        buf = BytesIO()
        doc.save(buf)
        buf.seek(0)
        return buf

    def test_api_detect_and_process_flow(self):
        async def run_flow():
            # 1. Test /api/detect
            buf = self._create_sample_docx_bytes()
            upload_file = UploadFile(filename="skripsi_test.docx", file=buf)

            res = await detect(file=upload_file)
            self.assertEqual(res.status_code, 200)
            data = json.loads(res.body.decode("utf-8"))

            self.assertIn("file_id", data)
            self.assertIn("section_points", data)
            self.assertIn("toc_headings", data)
            self.assertIn("toc_detected_count", data)
            self.assertTrue(data["toc_detected_count"] > 0)

            file_id = data["file_id"]
            section_points_json = json.dumps(data["section_points"])

            # 2. Test /api/process with generate_toc = True
            proc_res = await process(
                file_id=file_id,
                section_points=section_points_json,
                generate_toc=True,
            )
            self.assertEqual(proc_res.status_code, 200)
            proc_data = json.loads(proc_res.body.decode("utf-8"))

            self.assertIn("summary", proc_data)
            self.assertIn("toc_summary", proc_data)
            self.assertIsNotNone(proc_data["toc_summary"])
            self.assertEqual(proc_data["toc_summary"]["status"], "success")

            # 3. Test /api/download
            dl_res = await download(file_id=file_id)
            self.assertEqual(dl_res.status_code, 200)
            self.assertTrue(os.path.exists(dl_res.path))

            # Verifikasi dokumen yang dihasilkan
            formatted_doc = docx.Document(dl_res.path)
            texts = [p.text for p in formatted_doc.paragraphs]
            self.assertIn("DAFTAR ISI", texts)

        asyncio.run(run_flow())

    def test_api_detect_invalid_file(self):
        async def run_invalid():
            buf = BytesIO(b"not a docx")
            upload_file = UploadFile(filename="test.txt", file=buf)
            res = await detect(file=upload_file)
            self.assertEqual(res.status_code, 400)
            data = json.loads(res.body.decode("utf-8"))
            self.assertIn("error", data)

        asyncio.run(run_invalid())

    def test_api_process_file_not_found(self):
        async def run_not_found():
            res = await process(
                file_id="nonexistent-uuid",
                section_points="[]",
                generate_toc=True,
            )
            self.assertEqual(res.status_code, 404)
            data = json.loads(res.body.decode("utf-8"))
            self.assertIn("error", data)

        asyncio.run(run_not_found())


if __name__ == "__main__":
    unittest.main(verbosity=2)

