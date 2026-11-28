
import pymupdf


def extract_text_from_pdf(pdf_bytes: bytes):
    """
    Extract text from a PDF and return it page by page.
    Page numbers start from 1.
    """

    document = None

    try:
        document = pymupdf.open(
            stream=pdf_bytes,
            filetype="pdf"
        )

        if document.is_encrypted:
            raise ValueError(
                "Password-protected PDFs are not supported."
            )

        if document.page_count == 0:
            raise ValueError("The PDF contains no pages.")

        pages = []

        for page_number, page in enumerate(document, start=1):
            text = page.get_text("text").strip()

            pages.append({
                "page_number": page_number,
                "text": text
            })

        if not any(page["text"] for page in pages):
            raise ValueError(
                "No readable text found. Scanned PDFs are not supported yet."
            )

        return pages

    except pymupdf.FileDataError:
        raise ValueError("Invalid or corrupted PDF file.")

    except pymupdf.PasswordError:
        raise ValueError(
            "Password-protected PDFs are not supported."
        )

    finally:
        if document is not None:
            document.close()
