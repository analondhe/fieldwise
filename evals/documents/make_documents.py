"""Generate the fictional eval documents: a receipt, a French electricity bill, a bank
statement, and a 2-page lease summary.

Every company, person, address, and number in them is made up. Each one exercises
something different: a table of items, French dates and amounts, a transactions table,
and a value spread over two pages plus a boolean, a list, and a field that is absent.

    cd api && uv run --with reportlab python ../evals/documents/make_documents.py
"""

from pathlib import Path

from reportlab.lib.pagesizes import A4, LETTER
from reportlab.pdfgen import canvas

HERE = Path(__file__).parent


def new(name: str, title: str, size=LETTER) -> canvas.Canvas:
    c = canvas.Canvas(str(HERE / name), pagesize=size, invariant=True)  # reproducible bytes
    c.setTitle(f"{title} (fictional)")
    return c


def receipt() -> None:
    c = new("brightside_receipt.pdf", "Receipt", size=(288, 560))
    y = 530
    c.setFont("Helvetica-Bold", 13)
    c.drawCentredString(144, y, "BRIGHTSIDE HARDWARE")
    c.setFont("Helvetica", 8)
    for line in ["Store #0412 - 88 Sample Avenue", "Riverton, OR 97000", "Tel (555) 010-2299"]:
        y -= 11
        c.drawCentredString(144, y, line)
    y -= 22
    c.drawString(20, y, "Date: Mar 14, 2026   10:42 AM")
    y -= 11
    c.drawString(20, y, "Receipt No. R-0412-58817")
    y -= 18
    c.setFont("Helvetica-Bold", 8)
    c.drawString(20, y, "QTY  ITEM")
    c.drawRightString(268, y, "AMOUNT")
    c.setFont("Helvetica", 8)
    for qty, item, amount in [
        ("2", "Wood screws 3in box", "13.98"),
        ("1", "Claw hammer 16oz", "17.49"),
        ("3", "Sandpaper sheet 120 grit", "4.47"),
        ("1", "Painter's tape 2in", "7.99"),
    ]:
        y -= 12
        c.drawString(20, y, f"{qty:>3}  {item}")
        c.drawRightString(268, y, amount)
    y -= 18
    for label, amount in [("Subtotal", "43.93"), ("Sales tax 7.5%", "3.30")]:
        c.drawString(150, y, label)
        c.drawRightString(268, y, amount)
        y -= 12
    c.setFont("Helvetica-Bold", 10)
    c.drawString(150, y - 2, "TOTAL")
    c.drawRightString(268, y - 2, "$47.23")
    c.setFont("Helvetica", 8)
    y -= 24
    c.drawString(20, y, "Paid by: VISA ending 4417")
    y -= 11
    c.drawString(20, y, "Returns accepted within 30 days with receipt.")
    c.showPage()
    c.save()


def electricity_bill() -> None:
    c = new("energie_exemple_facture.pdf", "Facture", size=A4)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(50, 790, "Énergie Exemple SA")
    c.setFont("Helvetica", 8)
    c.drawString(50, 776, "12 rue de l'Exemple - 69000 Lyon - SIREN 000 000 000")
    c.setFont("Helvetica", 10)
    for i, line in enumerate(["Camille Exemple", "5 allée des Tilleuls", "38000 Grenoble"]):
        c.drawString(360, 740 - i * 13, line)
    c.setFont("Helvetica-Bold", 14)
    c.drawString(50, 680, "Facture d'électricité")
    c.setFont("Helvetica", 10)
    rows = [
        ("Numéro de facture", "FE-2026-004127"),
        ("Référence client", "CL-778 204"),
        ("Date de facture", "3 février 2026"),
        ("Période de consommation", "du 1er janvier 2026 au 31 janvier 2026"),
        ("Consommation", "412 kWh"),
    ]
    y = 650
    for label, value in rows:
        c.drawString(50, y, label)
        c.drawString(230, y, value)
        y -= 16
    y -= 14
    c.setFont("Helvetica-Bold", 10)
    c.drawString(50, y, "Détail")
    c.drawRightString(540, y, "Montant")
    c.setFont("Helvetica", 10)
    for label, amount in [
        ("Abonnement (1 mois)", "14,90 €"),
        ("Consommation 412 kWh x 0,2016 €", "83,06 €"),
        ("Taxes et contributions", "9,44 €"),
        ("TVA", "21,00 €"),
    ]:
        y -= 16
        c.drawString(50, y, label)
        c.drawRightString(540, y, amount)
    y -= 26
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y, "Montant total TTC")
    c.drawRightString(540, y, "128,40 €")
    c.setFont("Helvetica", 10)
    y -= 22
    c.drawString(50, y, "À payer avant le 18 février 2026 par prélèvement automatique.")
    c.setFont("Helvetica", 7)
    c.drawString(50, 60, "Document fictif généré pour les tests de Fieldwise.")
    c.showPage()
    c.save()


def bank_statement() -> None:
    c = new("northwind_statement.pdf", "Bank statement")
    c.setFont("Helvetica-Bold", 15)
    c.drawString(50, 740, "Northwind Community Bank")
    c.setFont("Helvetica", 9)
    c.drawString(50, 726, "PO Box 100, Lakeview, MN 55000")
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, 690, "Checking Account Statement")
    c.setFont("Helvetica", 10)
    for i, (label, value) in enumerate(
        [
            ("Account holder", "Jordan Example"),
            ("Account number", "****4821"),
            ("Statement period", "February 1, 2026 to February 28, 2026"),
            ("Opening balance", "$2,310.55"),
            ("Closing balance", "$2,085.32"),
        ]
    ):
        c.drawString(50, 666 - i * 15, label)
        c.drawString(200, 666 - i * 15, value)
    y = 570
    c.setFont("Helvetica-Bold", 9)
    for x, label in [(50, "Date"), (120, "Description")]:
        c.drawString(x, y, label)
    c.drawRightString(470, y, "Amount")
    c.drawRightString(560, y, "Balance")
    c.setFont("Helvetica", 9)
    balance = 2310.55
    for when, text, amount in [
        ("Feb 2", "Payroll deposit - Example Logistics", 1840.00),
        ("Feb 3", "Rent payment - Maple Court Homes", -1450.00),
        ("Feb 9", "Grocery - Greenleaf Market", -86.41),
        ("Feb 14", "Utility - Riverton Water", -42.18),
        ("Feb 20", "Transfer to savings", -500.00),
        ("Feb 26", "Card refund - Brightside Hardware", 17.49),
        ("Feb 28", "Monthly service fee", -5.00),
        ("Feb 28", "Interest paid", 0.87),
    ]:
        y -= 15
        balance = round(balance + amount, 2)
        c.drawString(50, y, when)
        c.drawString(120, y, text)
        c.drawRightString(470, y, f"{amount:,.2f}")
        c.drawRightString(560, y, f"{balance:,.2f}")
    assert f"{balance:,.2f}" == "2,085.32", balance  # keeps the table consistent
    c.setFont("Helvetica", 8)
    c.drawString(50, y - 30, "Pending card authorizations of $115.00 are not included above.")
    c.drawString(50, 60, "Fictional statement generated for Fieldwise tests.")
    c.showPage()
    c.save()


def lease_summary() -> None:
    c = new("maple_court_lease.pdf", "Lease summary")
    c.setFont("Helvetica-Bold", 15)
    c.drawString(50, 740, "Residential Lease Summary")
    c.setFont("Helvetica", 10)
    text = c.beginText(50, 712)
    text.setLeading(15)
    for line in [
        "This summary accompanies the lease between Maple Court Homes LLC (the Landlord)",
        "and Riley Sample (the Tenant) for the property at 27 Example Lane, Unit 4B,",
        "Riverton, OR 97000. It does not replace the full lease.",
        "",
        "1. Term. The lease begins on June 1, 2026 and runs for a term of 12 months.",
        "",
        "2. Rent. Monthly rent is $1,850.00, due on the first day of each month.",
        "A late fee of $75.00 applies to rent received after the 5th.",
        "",
        "3. Utilities. The Landlord pays for water and trash collection. The Tenant",
        "pays for electricity, gas, and internet service.",
        "",
        "4. Pets. No pets are allowed on the property without written consent.",
    ]:
        text.textLine(line)
    c.drawText(text)
    c.setFont("Helvetica", 8)
    c.drawString(50, 60, "Page 1 of 2 - fictional document generated for Fieldwise tests.")
    c.showPage()
    c.setFont("Helvetica", 10)
    text = c.beginText(50, 740)
    text.setLeading(15)
    for line in [
        "5. Security deposit. The Tenant pays a security deposit of $2,775.00 at signing.",
        "It is returned within 21 days after move-out, less any lawful deductions.",
        "",
        "6. Notice. Either party may end the lease at the end of the term with",
        "60 days' written notice.",
        "",
        "Signed on May 12, 2026.",
    ]:
        text.textLine(line)
    c.drawText(text)
    c.setFont("Helvetica", 8)
    c.drawString(50, 60, "Page 2 of 2 - fictional document generated for Fieldwise tests.")
    c.showPage()
    c.save()


if __name__ == "__main__":
    receipt()
    electricity_bill()
    bank_statement()
    lease_summary()
