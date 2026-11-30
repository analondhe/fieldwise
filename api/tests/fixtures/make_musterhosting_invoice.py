"""Generate `musterhosting_invoice_2_pages.pdf`: a fictional German 2-page invoice.

Every company, person, and number in it is made up. Its layout follows a typical German
hosting invoice so the source-check and table tests have a realistic multi-page case:
"Total EUR 34,73" appears only on page 2, and the line items span both pages.

    uv run --with reportlab python tests/fixtures/make_musterhosting_invoice.py
"""

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

OUT = Path(__file__).parent / "musterhosting_invoice_2_pages.pdf"
SELLER = "Musterhosting GmbH - Beispielweg 12 - D-10115 Berlin"
CUSTOMER = ["Beispiel Handels Ltd.", "1 Example Road", "Sampletown", "Exampleland"]
ITEMS = [
    ("1", "1", "Small Business StandardExchange 2010", "3,89", "standard"),
    ("2", "1", "Small Business QualityExchange 2010", "5,39", "anna"),
    ("3", "1", "Small Business QualityExchange 2010", "5,39", "ben"),
    ("4", "1", "Small Business QualityExchange 2010", "5,39", "clara"),
    ("5", "1", "Small Business QualityExchange 2010", "5,39", "david"),
    ("6", "1", "Small Business QualityExchange 2010", "5,39", "eva"),
    ("7", "1", "Small Business StandardExchange 2010", "3,89", "office"),
]
FOOTER = [
    "Musterhosting GmbH · Beispielweg 12 · D-10115 Berlin · Geschäftsführung: Max Mustermann",
    "Bank: Beispielbank · IBAN DE00 0000 0000 0000 0000 00 · Steuer-Nr. 00/000/00000",
]


def header(c: canvas.Canvas, page: int) -> float:
    c.setFont("Helvetica", 7)
    c.drawString(50, 790, SELLER)
    c.setFont("Helvetica", 10)
    y = 770
    for line in CUSTOMER:
        c.drawString(50, y, line)
        y -= 13
    c.setFont("Helvetica-Bold", 14)
    c.drawString(50, 690, f"Rechnung Seite {page}")
    c.setFont("Helvetica", 10)
    c.drawString(50, 670, "Rechnungsnr. 30064443")
    c.drawString(250, 670, "Kundennr. 47774")
    c.drawString(50, 656, "Rechnungsdatum 7. Mai 2014")
    c.setFont("Helvetica-Bold", 9)
    for x, label in [(50, "Pos."), (80, "Menge"), (120, "Beschreibung"), (430, "VK-Preis")]:
        c.drawString(x, 630, label)
    c.drawString(490, 630, "Zeilenbetrag")
    c.setFont("Helvetica", 9)
    return 610


def item(c: canvas.Canvas, y: float, pos, qty, text, price, service) -> float:
    c.drawString(50, y, pos)
    c.drawString(80, y, qty)
    c.drawString(120, y, text)
    c.drawRightString(470, y, price)
    c.drawRightString(540, y, price)
    c.setFont("Helvetica", 8)
    c.drawString(120, y - 11, "Grundgebühr pro Einheit")
    c.drawString(120, y - 21, f"Dienst: MUSTER_{service}")
    c.drawString(120, y - 31, "01.05.14-31.05.14")
    c.setFont("Helvetica", 9)
    return y - 50


def footer(c: canvas.Canvas) -> None:
    c.setFont("Helvetica", 7)
    for i, line in enumerate(FOOTER):
        c.drawString(50, 60 - i * 10, line)


def main() -> None:
    c = canvas.Canvas(str(OUT), pagesize=A4, invariant=True)  # invariant: reproducible bytes
    c.setTitle("Rechnung 30064443 (fictional)")
    y = header(c, 1)
    for row in ITEMS[:6]:
        y = item(c, y, *row)
    footer(c)
    c.showPage()
    y = header(c, 2)
    y = item(c, y, *ITEMS[6])
    c.setFont("Helvetica-Bold", 10)
    c.drawString(350, y - 10, "Total EUR 34,73")
    c.setFont("Helvetica", 9)
    c.drawString(50, y - 40, "Zahlungsform Banküberweisung")
    c.drawString(50, y - 53, "Zahlungsbedingungen 14 Tage netto")
    c.drawString(50, y - 66, "Zahlungsziel 21.05.14")
    footer(c)
    c.showPage()
    c.save()


if __name__ == "__main__":
    main()
