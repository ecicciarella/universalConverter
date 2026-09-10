"""Core PDF operations using pypdf and reportlab.

Every long-running operation accepts an optional ``progress`` callback, invoked as
``progress(fraction, detail)`` with *fraction* in 0..1 and *detail* a short Italian
description of the current step. It is always optional: the functions are usable
as a plain library without a GUI attached.
"""
import os
import io
import shutil
import tempfile
import zlib
from pathlib import Path


# Fraction of the progress bar spent processing pages; the remainder covers the
# final write, which is far from instantaneous on large documents.
_WORK_SHARE = 0.92


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load_pypdf():
    try:
        from pypdf import PdfReader, PdfWriter
        return PdfReader, PdfWriter
    except ImportError:
        raise ImportError("pypdf non installato. Esegui: pip install pypdf")


def _load_reportlab():
    try:
        from reportlab.pdfgen import canvas
        from reportlab.lib.pagesizes import A4
        return canvas, A4
    except ImportError:
        raise ImportError("reportlab non installato. Esegui: pip install reportlab")


def _progress_cb(progress):
    """Normalize the optional progress callback into something always callable."""
    if progress is None:
        return lambda fraction, detail="": None
    return progress


def _write_pdf(writer, output_path, report):
    """Write the assembled PDF, reporting the final slice of progress."""
    report(_WORK_SHARE, "Scrittura del file di output…")
    with open(output_path, "wb") as f:
        writer.write(f)
    report(1.0, "Completato")


def _page_count(path):
    """Best-effort page count, used only to make progress messages more useful."""
    try:
        PdfReader, _ = _load_pypdf()
        return len(PdfReader(path).pages)
    except Exception:
        return 0


# ---------------------------------------------------------------------------
# ORGANIZE
# ---------------------------------------------------------------------------

def merge_pdfs(input_paths: list, output_path: str, progress=None) -> str:
    report = _progress_cb(progress)
    PdfReader, PdfWriter = _load_pypdf()
    writer = PdfWriter()
    total = len(input_paths) or 1
    for i, path in enumerate(input_paths):
        report(_WORK_SHARE * i / total, f"File {i + 1} di {total}: {Path(path).name}")
        reader = PdfReader(path)
        for page in reader.pages:
            writer.add_page(page)
    _write_pdf(writer, output_path, report)
    return output_path


def split_pdf(input_path: str, output_dir: str, pages_per_file: int = 1, progress=None) -> list:
    report = _progress_cb(progress)
    PdfReader, PdfWriter = _load_pypdf()
    reader = PdfReader(input_path)
    total = len(reader.pages)
    stem = Path(input_path).stem
    outputs = []
    starts = list(range(0, total, pages_per_file))
    for n, start in enumerate(starts):
        writer = PdfWriter()
        for page in reader.pages[start:start + pages_per_file]:
            writer.add_page(page)
        out = os.path.join(output_dir, f"{stem}_part{n + 1}.pdf")
        with open(out, "wb") as f:
            writer.write(f)
        outputs.append(out)
        report((n + 1) / len(starts), f"Creato file {n + 1} di {len(starts)}")
    return outputs


def remove_pages(input_path: str, output_path: str, pages_to_remove: list, progress=None) -> str:
    """pages_to_remove: 1-based page numbers."""
    report = _progress_cb(progress)
    PdfReader, PdfWriter = _load_pypdf()
    reader = PdfReader(input_path)
    writer = PdfWriter()
    remove_set = set(p - 1 for p in pages_to_remove)
    total = len(reader.pages) or 1
    for i, page in enumerate(reader.pages):
        if i not in remove_set:
            writer.add_page(page)
        report(_WORK_SHARE * (i + 1) / total, f"Pagina {i + 1} di {total}")
    _write_pdf(writer, output_path, report)
    return output_path


def extract_pages(input_path: str, output_path: str, pages_to_extract: list, progress=None) -> str:
    """pages_to_extract: 1-based page numbers."""
    report = _progress_cb(progress)
    PdfReader, PdfWriter = _load_pypdf()
    reader = PdfReader(input_path)
    writer = PdfWriter()
    total = len(pages_to_extract) or 1
    for i, p in enumerate(pages_to_extract):
        writer.add_page(reader.pages[p - 1])
        report(_WORK_SHARE * (i + 1) / total, f"Pagina {p} ({i + 1} di {total})")
    _write_pdf(writer, output_path, report)
    return output_path


def reorder_pages(input_path: str, output_path: str, new_order: list, progress=None) -> str:
    """new_order: list of 1-based page numbers in the desired order."""
    report = _progress_cb(progress)
    PdfReader, PdfWriter = _load_pypdf()
    reader = PdfReader(input_path)
    writer = PdfWriter()
    total = len(new_order) or 1
    for i, p in enumerate(new_order):
        writer.add_page(reader.pages[p - 1])
        report(_WORK_SHARE * (i + 1) / total, f"Pagina {p} in posizione {i + 1} di {total}")
    _write_pdf(writer, output_path, report)
    return output_path


def images_to_pdf(image_paths: list, output_path: str, progress=None) -> str:
    """Convert one or more image files to a single PDF (one page per image)."""
    report = _progress_cb(progress)
    if not image_paths:
        raise ValueError("Nessuna immagine fornita.")
    total = len(image_paths)
    try:
        # img2pdf is lossless for JPEG but refuses images with alpha channel:
        # fall back to Pillow in that case (or if img2pdf is not installed).
        import img2pdf
        report(0.15, f"Unione di {total} immagini…")
        data = img2pdf.convert(list(image_paths))
        report(_WORK_SHARE, "Scrittura del file di output…")
        with open(output_path, "wb") as f:
            f.write(data)
        report(1.0, "Completato")
        return output_path
    except Exception:
        pass
    from PIL import Image
    images = []
    try:
        for i, p in enumerate(image_paths):
            report(_WORK_SHARE * i / total, f"Immagine {i + 1} di {total}: {Path(p).name}")
            with Image.open(p) as img:
                if img.mode in ("RGBA", "LA", "P", "PA"):
                    rgba = img.convert("RGBA")
                    flat = Image.new("RGB", rgba.size, (255, 255, 255))
                    flat.paste(rgba, mask=rgba.getchannel("A"))
                    images.append(flat)
                else:
                    images.append(img.convert("RGB"))
        report(_WORK_SHARE, "Scrittura del file di output…")
        images[0].save(output_path, save_all=True, append_images=images[1:],
                       resolution=150.0)
        report(1.0, "Completato")
    finally:
        for img in images:
            img.close()
    return output_path


# ---------------------------------------------------------------------------
# OPTIMIZE
# ---------------------------------------------------------------------------

# Compression presets: (max DPI for embedded images, JPEG quality).
COMPRESSION_LEVELS = {
    "leggera":     (200, 85),
    "consigliata": (144, 72),
    "massima":     (96, 50),
}

# Codecs left untouched: bilevel scans (JBIG2/CCITT) and JPEG2000 are already
# well compressed for their content and would only grow as baseline JPEG.
_KEEP_CODECS = {"/JBIG2Decode", "/CCITTFaxDecode", "/JPXDecode"}


def _load_pikepdf():
    try:
        import pikepdf
        return pikepdf
    except ImportError:
        return None


def _stream_filters(obj) -> set:
    import pikepdf
    filt = obj.get("/Filter")
    if filt is None:
        return set()
    if isinstance(filt, pikepdf.Array):
        return {str(x) for x in filt}
    return {str(filt)}


def _longest_page_inches(pdf) -> float:
    """Longest page edge in inches — the cap for how many pixels an image needs."""
    try:
        box = pdf.pages[0].MediaBox
        w = abs(float(box[2]) - float(box[0])) / 72.0
        h = abs(float(box[3]) - float(box[1])) / 72.0
        return max(w, h) or 11.0
    except Exception:
        return 11.0


def _soft_mask_ids(pdf) -> set:
    """Ids of images used as transparency masks, which must stay lossless."""
    import pikepdf
    masks = set()
    for obj in pdf.objects:
        if not isinstance(obj, (pikepdf.Stream, pikepdf.Dictionary)):
            continue
        for key in ("/SMask", "/Mask"):
            try:
                ref = obj.get(key)
            except Exception:
                continue
            if isinstance(ref, pikepdf.Stream):
                masks.add(ref.objgen)
    return masks


def _recompress_image(obj, max_side: int, quality: int, is_mask: bool) -> int:
    """Downsample and re-encode one image XObject in place; returns bytes saved."""
    import pikepdf
    from PIL import Image
    try:
        original = len(obj.read_raw_bytes())
    except Exception:
        return 0
    # Icons and hairlines cost more in JPEG headers than they save.
    if original < 4096:
        return 0
    if _stream_filters(obj) & _KEEP_CODECS or int(obj.get("/BitsPerComponent", 8)) == 1:
        return 0
    try:
        pil = pikepdf.PdfImage(obj).as_pil_image()
    except Exception:
        return 0

    w, h = pil.size
    scale = min(1.0, max_side / max(w, h))
    if scale < 1.0:
        pil = pil.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.LANCZOS)

    if is_mask:
        # JPEG ringing on a soft mask shows up as a halo around the shape it
        # cuts out, so masks are only downsampled, never re-encoded lossily.
        if pil.mode != "L":
            pil = pil.convert("L")
        data = zlib.compress(pil.tobytes(), 9)
        new_filter = pikepdf.Name("/FlateDecode")
        colorspace = pikepdf.Name("/DeviceGray")
    else:
        mode = "L" if pil.mode in ("1", "L", "LA") else "RGB"
        if pil.mode != mode:
            pil = pil.convert(mode)
        buf = io.BytesIO()
        pil.save(buf, "JPEG", quality=quality, optimize=True, progressive=True)
        data = buf.getvalue()
        new_filter = pikepdf.Name("/DCTDecode")
        colorspace = pikepdf.Name("/DeviceGray" if mode == "L" else "/DeviceRGB")

    if len(data) >= original:
        return 0
    obj.write(data, filter=new_filter)
    obj.Width, obj.Height = pil.size
    obj.ColorSpace = colorspace
    obj.BitsPerComponent = 8
    for key in ("/DecodeParms", "/Decode"):
        if key in obj:
            del obj[key]
    return original - len(data)


def compress_pdf(input_path: str, output_path: str,
                 level: str = "consigliata", progress=None) -> str:
    """Shrink a PDF by downsampling and re-encoding the images it embeds.

    In slide decks and scanned documents almost all the weight sits in images,
    not in the content streams, so recompressing the streams alone barely moves
    the file size. level is a key of COMPRESSION_LEVELS.
    """
    report = _progress_cb(progress)
    pikepdf = _load_pikepdf()
    if pikepdf is None:
        return _compress_streams_only(input_path, output_path, report)

    dpi, quality = COMPRESSION_LEVELS.get(level, COMPRESSION_LEVELS["consigliata"])
    report(0.02, "Apertura del documento…")
    pdf = pikepdf.open(input_path)
    try:
        max_side = int(_longest_page_inches(pdf) * dpi)
        report(0.04, "Analisi delle immagini…")
        masks = _soft_mask_ids(pdf)
        # Walking every object rather than page.images also reaches the images
        # nested inside form XObjects, which is where most of them hide.
        images = [o for o in pdf.objects
                  if isinstance(o, pikepdf.Stream) and str(o.get("/Subtype", "")) == "/Image"]

        total = len(images)
        saved = 0
        for i, obj in enumerate(images):
            report(0.06 + 0.80 * i / (total or 1),
                   f"Immagine {i + 1} di {total} — {saved / (1 << 20):.1f} MB risparmiati")
            saved += _recompress_image(obj, max_side, quality, obj.objgen in masks)

        report(0.88, "Rimozione delle risorse inutilizzate…")
        pdf.remove_unreferenced_resources()
        report(0.92, "Scrittura del file di output…")
        pdf.save(output_path, compress_streams=True, recompress_flate=True,
                 object_stream_mode=pikepdf.ObjectStreamMode.generate,
                 min_version="1.5")
    finally:
        pdf.close()
    report(1.0, "Completato")
    return output_path


def _compress_streams_only(input_path: str, output_path: str, report) -> str:
    """Fallback without pikepdf: recompress content streams, leaving images alone."""
    PdfReader, PdfWriter = _load_pypdf()
    reader = PdfReader(input_path)
    writer = PdfWriter()
    total = len(reader.pages) or 1
    for i, page in enumerate(reader.pages):
        # pypdf requires the page to already belong to the writer before its
        # content streams can be recompressed.
        writer.add_page(page).compress_content_streams()
        report(_WORK_SHARE * (i + 1) / total, f"Pagina {i + 1} di {total} compressa")
    _write_pdf(writer, output_path, report)
    return output_path


def repair_pdf(input_path: str, output_path: str, progress=None) -> str:
    """Basic repair: read and rewrite via pypdf (fixes many structural issues)."""
    report = _progress_cb(progress)
    PdfReader, PdfWriter = _load_pypdf()
    report(0.02, "Lettura del PDF danneggiato…")
    reader = PdfReader(input_path, strict=False)
    writer = PdfWriter()
    total = len(reader.pages) or 1
    for i, page in enumerate(reader.pages):
        writer.add_page(page)
        report(_WORK_SHARE * (i + 1) / total, f"Pagina {i + 1} di {total} recuperata")
    _write_pdf(writer, output_path, report)
    return output_path


def ocr_pdf(input_path: str, output_path: str, lang: str = "ita+eng", progress=None) -> str:
    report = _progress_cb(progress)
    try:
        from pdf2image import convert_from_path
        import pytesseract
        from PIL import Image
        from reportlab.pdfgen import canvas as rl_canvas
        from reportlab.lib.pagesizes import letter
    except ImportError as e:
        raise ImportError(f"Dipendenza mancante per OCR: {e}")

    report(0.02, "Rendering delle pagine…")
    pages = convert_from_path(input_path, dpi=200)
    total = len(pages) or 1
    pdf_pages = []
    tmpdir = tempfile.mkdtemp()
    try:
        for i, page_img in enumerate(pages):
            report(0.25 + 0.65 * i / total, f"OCR pagina {i + 1} di {total} ({lang})")
            pdf_bytes = pytesseract.image_to_pdf_or_hocr(page_img, extension="pdf", lang=lang)
            p = os.path.join(tmpdir, f"page_{i}.pdf")
            with open(p, "wb") as f:
                f.write(pdf_bytes)
            pdf_pages.append(p)
        report(0.92, "Unione delle pagine…")
        merge_pdfs(pdf_pages, output_path)
        report(1.0, "Completato")
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    return output_path


# ---------------------------------------------------------------------------
# CONVERT TO PDF
# ---------------------------------------------------------------------------

def word_to_pdf(input_path: str, output_path: str, progress=None) -> str:
    report = _progress_cb(progress)
    try:
        import win32com.client
        report(0.15, "Avvio di Microsoft Word…")
        word = win32com.client.Dispatch("Word.Application")
        word.Visible = False
        report(0.35, f"Apertura di {Path(input_path).name}…")
        doc = word.Documents.Open(os.path.abspath(input_path))
        report(0.55, "Esportazione in PDF…")
        doc.SaveAs(os.path.abspath(output_path), FileFormat=17)
        doc.Close()
        word.Quit()
        report(1.0, "Completato")
        return output_path
    except ImportError:
        pass
    # fallback: python-docx → reportlab (plain text)
    from docx import Document as DocxDocument
    canvas_mod, A4 = _load_reportlab()
    report(0.05, "Lettura del documento…")
    doc = DocxDocument(input_path)
    paragraphs = doc.paragraphs
    total = len(paragraphs) or 1
    c = canvas_mod.Canvas(output_path, pagesize=A4)
    width, height = A4
    y = height - 50
    for i, para in enumerate(paragraphs):
        text = para.text
        if not text.strip():
            y -= 14
        else:
            c.setFont("Helvetica", 11)
            c.drawString(50, y, text[:120])
            y -= 16
        if y < 50:
            c.showPage()
            y = height - 50
        report(_WORK_SHARE * (i + 1) / total, f"Paragrafo {i + 1} di {total}")
    report(_WORK_SHARE, "Scrittura del file di output…")
    c.save()
    report(1.0, "Completato")
    return output_path


def pptx_to_pdf(input_path: str, output_path: str, progress=None) -> str:
    report = _progress_cb(progress)
    try:
        import win32com.client
        report(0.15, "Avvio di Microsoft PowerPoint…")
        pp = win32com.client.Dispatch("PowerPoint.Application")
        pp.Visible = True
        report(0.35, f"Apertura di {Path(input_path).name}…")
        prs = pp.Presentations.Open(os.path.abspath(input_path))
        report(0.55, "Esportazione in PDF…")
        prs.SaveAs(os.path.abspath(output_path), 32)  # 32 = ppSaveAsPDF
        prs.Close()
        pp.Quit()
        report(1.0, "Completato")
        return output_path
    except ImportError:
        raise ImportError(
            "Conversione PPTX→PDF richiede Microsoft PowerPoint installato (win32com).\n"
            "Installa pywin32: pip install pywin32"
        )


def excel_to_pdf(input_path: str, output_path: str, progress=None) -> str:
    report = _progress_cb(progress)
    try:
        import win32com.client
        report(0.15, "Avvio di Microsoft Excel…")
        xl = win32com.client.Dispatch("Excel.Application")
        xl.Visible = False
        report(0.35, f"Apertura di {Path(input_path).name}…")
        wb = xl.Workbooks.Open(os.path.abspath(input_path))
        report(0.55, "Esportazione in PDF…")
        wb.ExportAsFixedFormat(0, os.path.abspath(output_path))
        wb.Close(False)
        xl.Quit()
        report(1.0, "Completato")
        return output_path
    except ImportError:
        raise ImportError(
            "Conversione EXCEL→PDF richiede Microsoft Excel installato (win32com).\n"
            "Installa pywin32: pip install pywin32"
        )


def html_to_pdf(input_path: str, output_path: str, progress=None) -> str:
    report = _progress_cb(progress)
    try:
        import weasyprint
        report(0.20, "Rendering della pagina (weasyprint)…")
        weasyprint.HTML(filename=input_path).write_pdf(output_path)
        report(1.0, "Completato")
        return output_path
    except ImportError:
        pass
    try:
        import pdfkit
        report(0.20, "Rendering della pagina (pdfkit)…")
        pdfkit.from_file(input_path, output_path)
        report(1.0, "Completato")
        return output_path
    except ImportError:
        raise ImportError(
            "Conversione HTML→PDF richiede weasyprint o pdfkit.\n"
            "pip install weasyprint  oppure  pip install pdfkit"
        )


# ---------------------------------------------------------------------------
# CONVERT FROM PDF
# ---------------------------------------------------------------------------

def pdf_to_images(input_path: str, output_dir: str, fmt: str = "JPEG",
                  dpi: int = 150, progress=None) -> list:
    report = _progress_cb(progress)
    try:
        from pdf2image import convert_from_path
    except ImportError:
        raise ImportError("pdf2image non installato. Esegui: pip install pdf2image\nRichiede anche Poppler nel PATH.")
    report(0.02, f"Rendering delle pagine a {dpi} DPI…")
    pages = convert_from_path(input_path, dpi=dpi)
    stem = Path(input_path).stem
    ext = "jpg" if fmt.upper() == "JPEG" else fmt.lower()
    total = len(pages) or 1
    outputs = []
    for i, img in enumerate(pages):
        out = os.path.join(output_dir, f"{stem}_page{i + 1}.{ext}")
        img.save(out, fmt)
        outputs.append(out)
        report(0.35 + 0.65 * (i + 1) / total, f"Salvata pagina {i + 1} di {total}")
    report(1.0, "Completato")
    return outputs


def pdf_to_word(input_path: str, output_path: str, progress=None) -> str:
    report = _progress_cb(progress)
    try:
        from pdf2docx import Converter
    except ImportError:
        raise ImportError("pdf2docx non installato. Esegui: pip install pdf2docx")
    n = _page_count(input_path)
    pages_note = f" ({n} pagine)" if n else ""
    cv = Converter(input_path)
    try:
        # Splitting parse/make_docx gives two honest progress phases; older
        # pdf2docx releases only expose convert(), so fall back to that.
        if hasattr(cv, "parse") and hasattr(cv, "make_docx"):
            report(0.05, f"Analisi del layout{pages_note}…")
            cv.parse()
            report(0.65, "Creazione del documento Word…")
            cv.make_docx(output_path)
        else:
            report(0.05, f"Conversione in corso{pages_note}…")
            cv.convert(output_path, start=0, end=None)
    finally:
        cv.close()
    report(1.0, "Completato")
    return output_path


def pdf_to_excel(input_path: str, output_path: str, progress=None) -> str:
    report = _progress_cb(progress)
    try:
        import pdfplumber
        import openpyxl
    except ImportError:
        raise ImportError("pdfplumber/openpyxl non installati. Esegui: pip install pdfplumber openpyxl")
    wb = openpyxl.Workbook()
    with pdfplumber.open(input_path) as pdf:
        total = len(pdf.pages) or 1
        for page_num, page in enumerate(pdf.pages):
            report(_WORK_SHARE * page_num / total, f"Estrazione pagina {page_num + 1} di {total}")
            ws = wb.create_sheet(title=f"Page{page_num + 1}")
            tables = page.extract_tables()
            if tables:
                for table in tables:
                    for row in table:
                        ws.append([cell or "" for cell in row])
            else:
                text = page.extract_text() or ""
                for line in text.split("\n"):
                    ws.append([line])
    if "Sheet" in wb.sheetnames:
        del wb["Sheet"]
    report(_WORK_SHARE, "Scrittura del file di output…")
    wb.save(output_path)
    report(1.0, "Completato")
    return output_path


def pdf_to_pdfa(input_path: str, output_path: str, progress=None) -> str:
    """Basic PDF/A-1b conversion (metadata tagging via pypdf + reportlab)."""
    report = _progress_cb(progress)
    PdfReader, PdfWriter = _load_pypdf()
    reader = PdfReader(input_path)
    writer = PdfWriter()
    total = len(reader.pages) or 1
    for i, page in enumerate(reader.pages):
        writer.add_page(page)
        report(_WORK_SHARE * (i + 1) / total, f"Pagina {i + 1} di {total}")
    writer.add_metadata({
        "/Title": Path(input_path).stem,
        "/Creator": "Universal PDF Converter",
    })
    _write_pdf(writer, output_path, report)
    return output_path


def pdf_to_pptx(input_path: str, output_path: str, progress=None) -> str:
    """Convert each PDF page to an image slide in PPTX."""
    report = _progress_cb(progress)
    try:
        from pdf2image import convert_from_path
        from pptx import Presentation
        from pptx.util import Inches, Pt
    except ImportError:
        raise ImportError("Richiede: pip install pdf2image python-pptx\nE Poppler nel PATH.")
    report(0.02, "Rendering delle pagine…")
    pages = convert_from_path(input_path, dpi=150)
    prs = Presentation()
    blank_layout = prs.slide_layouts[6]
    total = len(pages) or 1
    tmpdir = tempfile.mkdtemp()
    try:
        for i, img in enumerate(pages):
            report(0.30 + 0.62 * i / total, f"Slide {i + 1} di {total}")
            img_path = os.path.join(tmpdir, f"slide_{i}.jpg")
            img.save(img_path, "JPEG")
            slide = prs.slides.add_slide(blank_layout)
            slide.shapes.add_picture(img_path, 0, 0, prs.slide_width, prs.slide_height)
        report(_WORK_SHARE, "Scrittura del file di output…")
        prs.save(output_path)
        report(1.0, "Completato")
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    return output_path


# ---------------------------------------------------------------------------
# EDIT
# ---------------------------------------------------------------------------

def rotate_pdf(input_path: str, output_path: str, angle: int,
               pages: list = None, progress=None) -> str:
    """angle: 90, 180, 270. pages: 1-based list or None for all."""
    report = _progress_cb(progress)
    PdfReader, PdfWriter = _load_pypdf()
    reader = PdfReader(input_path)
    writer = PdfWriter()
    target = set(p - 1 for p in pages) if pages else None
    total = len(reader.pages) or 1
    for i, page in enumerate(reader.pages):
        if target is None or i in target:
            page.rotate(angle)
        writer.add_page(page)
        report(_WORK_SHARE * (i + 1) / total, f"Pagina {i + 1} di {total}")
    _write_pdf(writer, output_path, report)
    return output_path


def add_page_numbers(input_path: str, output_path: str,
                     position: str = "bottom-center",
                     font_size: int = 10,
                     start_num: int = 1,
                     progress=None) -> str:
    report = _progress_cb(progress)
    PdfReader, PdfWriter = _load_pypdf()
    canvas_mod, _ = _load_reportlab()
    reader = PdfReader(input_path)
    writer = PdfWriter()
    total = len(reader.pages) or 1

    for i, page in enumerate(reader.pages):
        box = page.mediabox
        w = float(box.width)
        h = float(box.height)
        packet = io.BytesIO()
        c = canvas_mod.Canvas(packet, pagesize=(w, h))
        c.setFont("Helvetica", font_size)
        num_text = str(i + start_num)
        if position == "bottom-center":
            c.drawCentredString(w / 2, 20, num_text)
        elif position == "bottom-right":
            c.drawRightString(w - 20, 20, num_text)
        elif position == "bottom-left":
            c.drawString(20, 20, num_text)
        elif position == "top-center":
            c.drawCentredString(w / 2, h - 20, num_text)
        c.save()
        packet.seek(0)
        overlay_reader = PdfReader(packet)
        page.merge_page(overlay_reader.pages[0])
        writer.add_page(page)
        report(_WORK_SHARE * (i + 1) / total, f"Numerata pagina {i + 1} di {total}")

    _write_pdf(writer, output_path, report)
    return output_path


def add_watermark(input_path: str, output_path: str,
                  text: str = "CONFIDENTIAL",
                  opacity: float = 0.3,
                  angle: float = 45,
                  font_size: int = 48,
                  progress=None) -> str:
    report = _progress_cb(progress)
    PdfReader, PdfWriter = _load_pypdf()
    canvas_mod, _ = _load_reportlab()
    from reportlab.lib.colors import Color

    reader = PdfReader(input_path)
    writer = PdfWriter()

    # Build watermark page using first page dimensions
    report(0.02, "Creazione della filigrana…")
    first = reader.pages[0]
    box = first.mediabox
    w, h = float(box.width), float(box.height)
    packet = io.BytesIO()
    c = canvas_mod.Canvas(packet, pagesize=(w, h))
    c.saveState()
    c.setFillColor(Color(0, 0, 0, alpha=opacity))
    c.setFont("Helvetica-Bold", font_size)
    c.translate(w / 2, h / 2)
    c.rotate(angle)
    c.drawCentredString(0, 0, text)
    c.restoreState()
    c.save()
    packet.seek(0)
    wm_page = PdfReader(packet).pages[0]

    total = len(reader.pages) or 1
    for i, page in enumerate(reader.pages):
        page.merge_page(wm_page)
        writer.add_page(page)
        report(_WORK_SHARE * (i + 1) / total, f"Filigrana su pagina {i + 1} di {total}")

    _write_pdf(writer, output_path, report)
    return output_path


def crop_pdf(input_path: str, output_path: str,
             left: float, bottom: float, right: float, top: float,
             progress=None) -> str:
    """Crop in points (1 inch = 72 pts). Values from page edges."""
    report = _progress_cb(progress)
    PdfReader, PdfWriter = _load_pypdf()
    reader = PdfReader(input_path)
    writer = PdfWriter()
    total = len(reader.pages) or 1
    for i, page in enumerate(reader.pages):
        box = page.mediabox
        pw = float(box.width)
        ph = float(box.height)
        page.mediabox.lower_left  = (left, bottom)
        page.mediabox.upper_right = (pw - right, ph - top)
        writer.add_page(page)
        report(_WORK_SHARE * (i + 1) / total, f"Ritagliata pagina {i + 1} di {total}")
    _write_pdf(writer, output_path, report)
    return output_path


def add_text_overlay(input_path: str, output_path: str, text: str,
                     page_index: int = 0, x: float = 50, y: float = 50,
                     font_size: int = 12, progress=None) -> str:
    """Stamp a line of text onto one page (1-based page_index + 1 in the UI)."""
    report = _progress_cb(progress)
    PdfReader, PdfWriter = _load_pypdf()
    canvas_mod, _ = _load_reportlab()
    reader = PdfReader(input_path)
    writer = PdfWriter()
    total = len(reader.pages) or 1
    for i, page in enumerate(reader.pages):
        if i == page_index:
            box = page.mediabox
            pw, ph = float(box.width), float(box.height)
            packet = io.BytesIO()
            c = canvas_mod.Canvas(packet, pagesize=(pw, ph))
            c.setFont("Helvetica", font_size)
            c.setFillColorRGB(0, 0, 0)
            c.drawString(x, y, text)
            c.save()
            packet.seek(0)
            page.merge_page(PdfReader(packet).pages[0])
        writer.add_page(page)
        report(_WORK_SHARE * (i + 1) / total, f"Pagina {i + 1} di {total}")
    _write_pdf(writer, output_path, report)
    return output_path


def extract_form_data(input_path: str, progress=None) -> dict:
    report = _progress_cb(progress)
    PdfReader, _ = _load_pypdf()
    report(0.2, "Lettura dei campi modulo…")
    reader = PdfReader(input_path)
    fields = reader.get_fields()
    report(1.0, "Completato")
    return {k: v.get("/V", "") for k, v in (fields or {}).items()}


# ---------------------------------------------------------------------------
# SECURITY
# ---------------------------------------------------------------------------

def protect_pdf(input_path: str, output_path: str,
                user_password: str, owner_password: str = None,
                progress=None) -> str:
    report = _progress_cb(progress)
    PdfReader, PdfWriter = _load_pypdf()
    reader = PdfReader(input_path)
    writer = PdfWriter()
    total = len(reader.pages) or 1
    for i, page in enumerate(reader.pages):
        writer.add_page(page)
        report(_WORK_SHARE * 0.8 * (i + 1) / total, f"Pagina {i + 1} di {total}")
    report(_WORK_SHARE * 0.9, "Cifratura del documento…")
    writer.encrypt(user_password=user_password,
                   owner_password=owner_password or user_password,
                   use_128bit=True)
    _write_pdf(writer, output_path, report)
    return output_path


def unlock_pdf(input_path: str, output_path: str, password: str, progress=None) -> str:
    report = _progress_cb(progress)
    PdfReader, PdfWriter = _load_pypdf()
    report(0.05, "Apertura del documento protetto…")
    reader = PdfReader(input_path)
    if reader.is_encrypted:
        if not reader.decrypt(password):
            raise ValueError("Password errata.")
    writer = PdfWriter()
    total = len(reader.pages) or 1
    for i, page in enumerate(reader.pages):
        writer.add_page(page)
        report(_WORK_SHARE * (i + 1) / total, f"Pagina {i + 1} di {total}")
    _write_pdf(writer, output_path, report)
    return output_path


def redact_pdf(input_path: str, output_path: str, search_text: str, progress=None) -> str:
    """Black-box redaction: draw black rectangles over matching text."""
    report = _progress_cb(progress)
    try:
        import pdfplumber
    except ImportError:
        raise ImportError("pdfplumber non installato. Esegui: pip install pdfplumber")
    PdfReader, PdfWriter = _load_pypdf()
    canvas_mod, _ = _load_reportlab()
    from reportlab.lib.colors import black

    reader = PdfReader(input_path)
    writer = PdfWriter()
    hits = 0

    with pdfplumber.open(input_path) as pdf:
        total = min(len(pdf.pages), len(reader.pages)) or 1
        for page_idx, (plumber_page, pypdf_page) in enumerate(zip(pdf.pages, reader.pages)):
            box = pypdf_page.mediabox
            pw = float(box.width)
            ph = float(box.height)
            words = plumber_page.extract_words()
            matches = [w for w in words if search_text.lower() in w["text"].lower()]
            if matches:
                hits += len(matches)
                packet = io.BytesIO()
                c = canvas_mod.Canvas(packet, pagesize=(pw, ph))
                c.setFillColor(black)
                for m in matches:
                    x0 = m["x0"]
                    y0 = ph - m["bottom"]
                    x1 = m["x1"]
                    y1 = ph - m["top"]
                    c.rect(x0, y0, x1 - x0, y1 - y0, fill=1, stroke=0)
                c.save()
                packet.seek(0)
                overlay = PdfReader(packet).pages[0]
                pypdf_page.merge_page(overlay)
            writer.add_page(pypdf_page)
            report(_WORK_SHARE * (page_idx + 1) / total,
                   f"Pagina {page_idx + 1} di {total} — {hits} occorrenze oscurate")

    _write_pdf(writer, output_path, report)
    return output_path


def compare_pdfs(path1: str, path2: str, progress=None) -> dict:
    """Return a dict with page counts and differing page indices (text-based)."""
    report = _progress_cb(progress)
    PdfReader, _ = _load_pypdf()
    report(0.02, "Apertura dei due documenti…")
    r1 = PdfReader(path1)
    r2 = PdfReader(path2)
    n1, n2 = len(r1.pages), len(r2.pages)
    diffs = []
    total = min(n1, n2) or 1
    for i in range(min(n1, n2)):
        t1 = r1.pages[i].extract_text() or ""
        t2 = r2.pages[i].extract_text() or ""
        if t1.strip() != t2.strip():
            diffs.append(i + 1)
        report((i + 1) / total,
               f"Pagina {i + 1} di {total} — {len(diffs)} differenze")
    report(1.0, "Completato")
    return {
        "pages_a": n1,
        "pages_b": n2,
        "differing_pages": diffs,
        "identical": n1 == n2 and not diffs,
    }


def sign_pdf(input_path: str, output_path: str, sig_image_path: str,
             page: int = 1, x: float = 50, y: float = 50,
             width: float = 150, height: float = 50, progress=None) -> str:
    """Stamp a signature image onto the specified page (visual signature)."""
    report = _progress_cb(progress)
    PdfReader, PdfWriter = _load_pypdf()
    canvas_mod, _ = _load_reportlab()
    reader = PdfReader(input_path)
    writer = PdfWriter()
    target_idx = page - 1
    total = len(reader.pages) or 1
    for i, pdf_page in enumerate(reader.pages):
        if i == target_idx:
            report(_WORK_SHARE * (i + 1) / total, f"Apposizione firma su pagina {page}")
            box = pdf_page.mediabox
            pw = float(box.width)
            ph = float(box.height)
            packet = io.BytesIO()
            c = canvas_mod.Canvas(packet, pagesize=(pw, ph))
            c.drawImage(sig_image_path, x, y, width=width, height=height, mask="auto")
            c.save()
            packet.seek(0)
            overlay = PdfReader(packet).pages[0]
            pdf_page.merge_page(overlay)
        else:
            report(_WORK_SHARE * (i + 1) / total, f"Pagina {i + 1} di {total}")
        writer.add_page(pdf_page)
    _write_pdf(writer, output_path, report)
    return output_path
