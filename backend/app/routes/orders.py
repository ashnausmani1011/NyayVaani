
from typing import Literal

from fastapi import APIRouter, UploadFile, File, HTTPException
from pydantic import BaseModel, Field

from app.services.pdf_service import extract_text_from_pdf
from app.services.explanation_service import explain_order

from app.services.date_service import extract_hearing_dates

router = APIRouter(prefix="/api/orders", tags=["Orders"])

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB


# Request validation models
class PageData(BaseModel):
    page_number: int = Field(ge=1)
    text: str


class ExplainRequest(BaseModel):
    pages: list[PageData] = Field(min_length=1)
    language: Literal["hi", "mr"] = "hi"


@router.post("/upload")
async def upload_order(file: UploadFile = File(...)):

    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=400,
            detail="Only PDF files are allowed."
        )

    try:
        pdf_bytes = await file.read()

        if not pdf_bytes:
            raise HTTPException(
                status_code=400,
                detail="The uploaded PDF is empty."
            )

        if len(pdf_bytes) > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=413,
                detail="PDF size must not exceed 10 MB."
            )

        pages = extract_text_from_pdf(pdf_bytes)
        hearing_dates = extract_hearing_dates(pages)

        return {
             "success": True,
               "message": "PDF uploaded and text extracted successfully.",
               "document": {
                       "filename": file.filename,
                           "total_pages": len(pages)
                             },
                               "pages": pages,
                                 "hearing_dates": hearing_dates
                                 }

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    finally:
        await file.close()


@router.post("/explain")
async def explain_uploaded_order(payload: ExplainRequest):

    pages = [
        page.model_dump()
        for page in payload.pages
    ]

    try:
        return explain_order(pages, payload.language)

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )
