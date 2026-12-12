from pathlib import Path
import fitz  # PyMuPDF


def extract_pdf_text(pdf_path: str | Path) -> str:
    """Extract selectable text from every page of a PDF."""
    chunks = []
    with fitz.open(pdf_path) as pdf:
        if pdf.is_encrypted:
            raise ValueError("This PDF is password-protected.")
        for page_number, page in enumerate(pdf, start=1):
            page_text = page.get_text("text").strip()
            if page_text:
                chunks.append(f"\n--- Page {page_number} ---\n{page_text}")
    return "\n".join(chunks)
