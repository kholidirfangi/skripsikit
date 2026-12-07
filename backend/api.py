import tempfile
import os
import uuid
import json
from typing import Optional

from fastapi import FastAPI, UploadFile, File, Form
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from docx import Document

from skripsikit.sanitize import sanitize_docx
from skripsikit.detection import find_section_points
from skripsikit.section_breaks import create_section_breaks
from skripsikit.page_numbering import configure_page_numbers
from skripsikit.toc import (
    detect_headings,
    insert_table_of_contents,
    get_available_paragraphs_info,
    resolve_headings_from_payload,
)

app = FastAPI(title="SkripsiKit API", version="1.1.0")

# Izinkan Next.js (jalan di port beda saat development) untuk akses API ini
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Folder sementara untuk simpan file yang sedang diproses
TEMP_DIR = tempfile.gettempdir()


@app.post("/api/detect")
async def detect(file: UploadFile = File(...)):
    """
    Tahap 1: terima upload file .docx, jalankan deteksi struktur BAB dan
    heading untuk Daftar Isi otomatis.
    """
    if not file.filename or not file.filename.lower().endswith(".docx"):
        return JSONResponse(
            {"error": "Hanya file berekstensi .docx yang didukung."},
            status_code=400,
        )

    file_id = str(uuid.uuid4())
    saved_path = os.path.join(TEMP_DIR, f"{file_id}.docx")

    try:
        content = await file.read()
        if len(content) == 0:
            return JSONResponse(
                {"error": "File yang diunggah kosong."},
                status_code=400,
            )

        with open(saved_path, "wb") as f:
            f.write(content)

        # Sanitasi integritas file ZIP DOCX
        sanitized_path = sanitize_docx(saved_path)
        if sanitized_path != saved_path:
            if os.path.exists(saved_path):
                os.remove(saved_path)
            os.replace(sanitized_path, saved_path)

        try:
            doc = Document(saved_path)
        except Exception:
            if os.path.exists(saved_path):
                os.remove(saved_path)
            return JSONResponse(
                {"error": "Format file tidak valid atau rusak. Pastikan file adalah dokumen Microsoft Word (.docx)."},
                status_code=400,
            )

        section_points = find_section_points(doc)
        toc_headings = detect_headings(doc)

        # Ambil paragraf non-kosong agar mahasiswa bisa memilih/menambahkan BAB maupun subbab secara manual
        available_paragraphs = get_available_paragraphs_info(doc)

        return JSONResponse({
            "file_id": file_id,
            "section_points": section_points,
            "available_paragraphs": available_paragraphs,
            "toc_headings": [
                {
                    "index": h["index"],
                    "text": h["text"],
                    "level": h["level"],
                    "type": h.get("type", "HEADING"),
                }
                for h in toc_headings
            ],
            "toc_detected_count": len(toc_headings),
        })

    except Exception as e:
        if os.path.exists(saved_path):
            try:
                os.remove(saved_path)
            except Exception:
                pass
        return JSONResponse(
            {"error": f"Terjadi kesalahan saat memproses file: {str(e)}"},
            status_code=500,
        )


@app.post("/api/process")
async def process(
    file_id: str = Form(...),
    section_points: str = Form(...),
    generate_toc: bool = Form(True),
    toc_headings: Optional[str] = Form(None),
):
    """
    Tahap 2: Menerapkan section break, penomoran halaman skripsi (Romawi/Arab),
    dan Daftar Isi otomatis sesuai pilihan pengguna.
    """
    input_path = os.path.join(TEMP_DIR, f"{file_id}.docx")
    if not os.path.exists(input_path):
        return JSONResponse(
            {"error": "File tidak ditemukan atau sesi sudah kedaluwarsa. Silakan upload ulang."},
            status_code=404,
        )

    try:
        final_points = json.loads(section_points)
    except Exception:
        return JSONResponse(
            {"error": "Format section points tidak valid."},
            status_code=400,
        )

    parsed_toc_headings = None
    if toc_headings is not None:
        try:
            parsed_toc_headings = json.loads(toc_headings)
            if not isinstance(parsed_toc_headings, list):
                parsed_toc_headings = None
        except Exception:
            parsed_toc_headings = None

    try:
        doc = Document(input_path)

        # 1. Terapkan section breaks dan penomoran halaman
        create_section_breaks(doc, final_points)
        summary = configure_page_numbers(doc, final_points)

        # 2. Terapkan Daftar Isi Otomatis jika diaktifkan
        toc_summary = None
        if generate_toc:
            try:
                resolved_toc = (
                    resolve_headings_from_payload(doc, parsed_toc_headings)
                    if parsed_toc_headings is not None
                    else None
                )
                toc_result = insert_table_of_contents(doc, headings=resolved_toc)
                toc_summary = toc_result

                if toc_result.get("status") == "success":
                    summary.insert(0, {
                        "label": "Daftar Isi Otomatis",
                        "format": f"{toc_result['message']} (Word native TOC field diterapkan).",
                    })
                elif toc_result.get("status") == "no_headings":
                    summary.insert(0, {
                        "label": "Daftar Isi Otomatis",
                        "format": "Tidak ada judul BAB atau subbab yang terdeteksi, Daftar Isi dilewati.",
                    })
            except Exception as toc_err:
                # Kegagalan TOC tidak merusak dokumen utama
                summary.insert(0, {
                    "label": "Daftar Isi Otomatis",
                    "format": f"Gagal membuat Daftar Isi: {str(toc_err)}. Dokumen utama tetap aman.",
                })

        output_path = os.path.join(TEMP_DIR, f"{file_id}_formatted.docx")
        doc.save(output_path)

        return JSONResponse({
            "file_id": file_id,
            "summary": summary,
            "toc_summary": toc_summary,
        })

    except Exception as e:
        return JSONResponse(
            {"error": f"Gagal memproses dokumen: {str(e)}"},
            status_code=500,
        )


@app.get("/api/download/{file_id}")
async def download(file_id: str):
    output_path = os.path.join(TEMP_DIR, f"{file_id}_formatted.docx")
    if not os.path.exists(output_path):
        return JSONResponse(
            {"error": "File tidak ditemukan atau sudah kedaluwarsa"},
            status_code=404,
        )

    return FileResponse(
        output_path,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename="skripsi_formatted.docx",
    )
