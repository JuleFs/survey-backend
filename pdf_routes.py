from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional
from io import BytesIO
from pdf_generator import SurveyPDFGenerator
from database import get_db
from crud_operations import SurveyCRUD
import logging

logger = logging.getLogger(__name__)
pdf_router = APIRouter(prefix="/surveys", tags=["surveys"])


@pdf_router.get("/{survey_id}/pdf", responses={200: {"content": {"application/pdf": {}}}})
async def generate_survey_pdf(survey_id: str, db: Session = Depends(get_db)):
    """
    Generar y descargar PDF de la encuesta
    """
    try:
        # Obtener encuesta
        crud = SurveyCRUD()
        survey_dict = crud.get_survey_dict(survey_id, db)

        if not survey_dict:
            raise HTTPException(status_code=404, detail="Encuesta no encontrada")

        # Generar PDF
        pdf_generator = SurveyPDFGenerator(survey_dict, survey_dict.get("pdf_settings"))
        pdf_buffer = pdf_generator.generate()

        # Retornar como descarga
        return StreamingResponse(
            iter([pdf_buffer.getvalue()]),
            media_type="application/pdf",
            headers={"Content-Disposition": f"attachment; filename=encuesta_{survey_id}.pdf"}
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error generando PDF para encuesta {survey_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error al generar PDF: {str(e)}")


@pdf_router.post("/{survey_id}/preview-pdf")
async def preview_survey_pdf(survey_id: str, db: Session = Depends(get_db)):
    """
    Generar vista previa del PDF en base64
    """
    try:
        crud = SurveyCRUD()
        survey_dict = crud.get_survey_dict(survey_id)

        if not survey_dict:
            raise HTTPException(status_code=404, detail="Encuesta no encontrada")

        # Generar PDF
        pdf_generator = SurveyPDFGenerator(survey_dict, survey_dict.get("pdf_settings"))
        pdf_buffer = pdf_generator.generate()

        # Convertir a base64 para vista previa
        import base64
        pdf_base64 = base64.b64encode(pdf_buffer.getvalue()).decode()

        return {
            "preview": f"data:application/pdf;base64,{pdf_base64}",
            "size": len(pdf_buffer.getvalue()),
            "filename": f"encuesta_{survey_id}.pdf"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error generando vista previa PDF: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error al generar vista previa: {str(e)}")
