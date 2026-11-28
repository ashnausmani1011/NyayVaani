
import pymupdf

pdf = pymupdf.open()

page = pdf.new_page()

demo_text = """
NYAYVAANI - DEMO DOCUMENT
FICTIONAL COURT ORDER
NOT A REAL LEGAL DOCUMENT

Court: Demo District Court
Case Number: DEMO-001
Case Type: Civil Suit

ORDER

The matter was presented before the court.

The plaintiff and defendant were present.

The court directs both parties to submit
their required documents before the next hearing.

The next hearing date mentioned in this
fictional example is 15 December 2026.

This document is created only for testing
the NyayVaani PDF upload and text extraction
functionality.
"""

page.insert_textbox(
    pymupdf.Rect(50, 50, 550, 750),
    demo_text,
    fontsize=12,
    lineheight=1.5
)

pdf.save("demo_court_order.pdf")
pdf.close()

print("Demo PDF created successfully!")
