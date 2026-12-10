"""Permanent QR codes. They encode only the pharmacy URL, which never changes when stock changes."""
import io

import qrcode
import qrcode.image.svg
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from ..config import get_settings

GREEN = "#0F7B5F"


def pharmacy_url(slug: str) -> str:
    return f"{get_settings().public_base_url.rstrip('/')}/{slug}"


def _qr(url: str) -> qrcode.QRCode:
    q = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=12, border=4)
    q.add_data(url)
    q.make(fit=True)
    return q


def png(url: str) -> bytes:
    buf = io.BytesIO()
    _qr(url).make_image(fill_color="black", back_color="white").save(buf, format="PNG")
    return buf.getvalue()


def svg(url: str) -> bytes:
    buf = io.BytesIO()
    _qr(url).make_image(image_factory=qrcode.image.svg.SvgPathImage).save(buf)
    return buf.getvalue()


def poster_pdf(url: str, pharmacy_name: str, licence_number: str | None) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    w, h = A4
    c.setFillColor(HexColor(GREEN))
    c.rect(0, h - 120, w, 120, stroke=0, fill=1)
    c.setFillColor(HexColor("#FFFFFF"))
    c.setFont("Helvetica-Bold", 28)
    c.drawCentredString(w / 2, h - 65, pharmacy_name[:40])
    c.setFont("Helvetica", 14)
    c.drawCentredString(w / 2, h - 95, "Scan to see our licence, pharmacist and medicine stock")
    c.drawImage(ImageReader(io.BytesIO(png(url))), (w - 340) / 2, h - 500, 340, 340)
    c.setFillColor(HexColor("#111827"))
    c.setFont("Helvetica-Bold", 18)
    c.drawCentredString(w / 2, h - 540, url.replace("https://", ""))
    if licence_number:
        c.setFont("Helvetica", 13)
        c.drawCentredString(w / 2, h - 570, f"Drug Licence No.: {licence_number}")
    c.setFont("Helvetica", 11)
    c.setFillColor(HexColor("#4B5563"))
    c.drawCentredString(w / 2, 60, "Stock list updated weekly by the pharmacy. Powered by Dawayein.")
    c.showPage()
    c.save()
    return buf.getvalue()
