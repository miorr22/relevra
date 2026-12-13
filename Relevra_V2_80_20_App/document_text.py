"""Read uploaded PDF/DOCX bytes, including DOCX tables in body order. No disk writes."""
from io import BytesIO
from pypdf import PdfReader
from docx import Document
from docx.text.paragraph import Paragraph
from docx.table import Table

def pdf_text(data):
    reader=PdfReader(BytesIO(data))
    if reader.is_encrypted and not reader.decrypt(''):
        raise ValueError('Password-protected PDF: upload an unlocked copy.')
    result='\n'.join(page.extract_text() or '' for page in reader.pages).strip()
    if not result:raise ValueError('No readable text found. Scanned PDFs need OCR; upload a text PDF or DOCX.')
    return result

def docx_text(data):
    doc=Document(BytesIO(data));parts=[]
    def blocks(parent):
        for element in parent:
            if element.tag.endswith('}p'):
                text=Paragraph(element,doc).text.strip()
                if text:parts.append(text)
            elif element.tag.endswith('}tbl'):
                table=Table(element,doc)
                for row in table.rows:
                    seen=set()
                    for cell in row.cells:
                        if cell._tc not in seen:
                            seen.add(cell._tc);blocks(cell._tc)
    blocks(doc.element.body)
    result='\n'.join(parts)
    if not result.strip():raise ValueError('No readable text found in DOCX.')
    return result

def uploaded_text(uploaded):
    name=uploaded.name.lower();data=uploaded.getvalue()
    if name.endswith('.pdf'):return pdf_text(data)
    if name.endswith('.docx'):return docx_text(data)
    raise ValueError('Please upload PDF or DOCX.')
