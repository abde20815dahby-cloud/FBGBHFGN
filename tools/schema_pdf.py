"""Standalone « Schéma du réseau » PDF (A4) with optional white-margin trim for raster uploads."""

import logging
import os
import shutil
import tempfile

from fpdf import FPDF
from PIL import Image, ImageOps

from .utils import safe_txt


def trim_white_margins(img_path, output_temp_path):
    """
    Crop uniform white margins around a CAD-style raster export.
    Returns ``output_temp_path`` on success, else ``img_path``.
    """
    try:
        image = Image.open(img_path).convert("RGB")
        invert_im = ImageOps.invert(image)
        image_box = invert_im.getbbox()
        if image_box:
            cropped = image.crop(image_box)
            cropped.save(output_temp_path)
            return output_temp_path
    except Exception as e:
        logging.error("trim_white_margins: %s", e, exc_info=True)
    return img_path


class _SchemaReseauPDF(FPDF):
    """Single-page layout: no running header/footer (title drawn in body)."""

    def __init__(self):
        super().__init__(orientation="P", unit="mm", format="A4")

    def header(self):
        pass

    def footer(self):
        self.set_y(-12)
        self.set_font("times", "", 9)
        self.set_text_color(100, 100, 100)
        self.cell(0, 8, safe_txt(f"Page {self.page_no()}"), align="R")


def _layout_image_mm(pil_path, max_w_mm, max_h_mm):
    """Return (w_mm, h_mm) to fit inside a box preserving aspect ratio."""
    with Image.open(pil_path) as im:
        pw, ph = im.size
    if pw <= 0 or ph <= 0:
        return max_w_mm, max_h_mm
    aspect = ph / float(pw)
    w_mm = max_w_mm
    h_mm = w_mm * aspect
    if h_mm > max_h_mm:
        h_mm = max_h_mm
        w_mm = h_mm / aspect if aspect else max_w_mm
    return float(w_mm), float(h_mm)


def build_standalone_schema_pdf(source_path, output_path):
    """
    Write ``Schéma_du_réseau.pdf`` to ``output_path``.

    - Raster (png/jpg/jpeg): auto white-trim, A4 page with title and CAD-style frame.
    - PDF: copied to ``output_path`` (no merge with other reports).
    """
    if not source_path or not os.path.isfile(source_path):
        return False

    low = source_path.lower()
    if low.endswith(".pdf"):
        try:
            shutil.copy2(source_path, output_path)
            return True
        except OSError as e:
            logging.error("Schéma PDF (copie): %s", e, exc_info=True)
            return False

    if not low.endswith((".png", ".jpg", ".jpeg")):
        logging.warning("Schéma: format non pris en charge (%s)", source_path)
        return False

    trimmed_path = source_path
    tmp_trim = None
    try:
        fd, tmp_trim = tempfile.mkstemp(suffix="_schema_trim.png")
        os.close(fd)
        trimmed_try = trim_white_margins(source_path, tmp_trim)
        if (
            trimmed_try == tmp_trim
            and os.path.isfile(tmp_trim)
            and os.path.getsize(tmp_trim) > 0
        ):
            trimmed_path = tmp_trim
        else:
            try:
                if tmp_trim and os.path.isfile(tmp_trim):
                    os.remove(tmp_trim)
            except OSError:
                pass
            tmp_trim = None

        pdf = _SchemaReseauPDF()
        pdf.set_margins(12, 12, 12)
        pdf.set_auto_page_break(False)
        pdf.add_page()

        pdf.set_draw_color(30, 30, 30)
        pdf.set_text_color(25, 25, 25)

        # Accent rule under title block
        pdf.set_line_width(0.6)
        pdf.line(18, 26, 210 - 18, 26)

        pdf.set_font("times", "B", 22)
        pdf.set_xy(12, 14)
        pdf.cell(186, 11, safe_txt("SCHÉMA DU RÉSEAU"), align="C")

        pdf.set_font("times", "I", 11)
        pdf.set_text_color(70, 70, 70)
        pdf.set_xy(12, 27)
        pdf.cell(186, 6, safe_txt("Plan de réseau — document autonome"), align="C")
        pdf.set_text_color(0, 0, 0)

        content_top = 38.0
        max_w, max_h = 186.0, 247.0
        w_mm, h_mm = _layout_image_mm(trimmed_path, max_w, max_h)
        x_img = 12.0 + (186.0 - w_mm) / 2.0

        pad = 1.2
        ox, oy = x_img - pad, content_top - pad
        ow, oh = w_mm + 2 * pad, h_mm + 2 * pad

        try:
            pdf.image(trimmed_path, x=x_img, y=content_top, w=w_mm, h=h_mm)
        except Exception as e:
            logging.error("Schéma image FPDF: %s", e, exc_info=True)
            pdf.set_font("times", "I", 12)
            pdf.set_xy(12, content_top + 20)
            pdf.multi_cell(186, 8, safe_txt(f"(Impossible d'afficher l'image : {e})"), align="C")
            pdf.output(output_path)
            return os.path.isfile(output_path)

        # CAD-style double frame on top of the raster
        pdf.set_draw_color(0, 0, 0)
        pdf.set_line_width(0.55)
        pdf.rect(ox, oy, ow, oh, style="D")

        pdf.set_draw_color(60, 60, 60)
        pdf.set_line_width(0.2)
        pdf.rect(ox + 1.0, oy + 1.0, ow - 2.0, oh - 2.0, style="D")

        pdf.output(output_path)
        return os.path.isfile(output_path)
    finally:
        if tmp_trim and os.path.isfile(tmp_trim):
            try:
                os.remove(tmp_trim)
            except OSError:
                pass
