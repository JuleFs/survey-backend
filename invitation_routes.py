from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from datetime import datetime
import logging
import hashlib
from database import get_db

from invitation_crud import InvitationCRUD

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/surveys/{survey_id}/invitations")
def create_survey_invitation(
        survey_id: str,
        expires_in_hours: int = Query(24, ge=1, le=720),
        db: Session = Depends(get_db)
):
    """
    Crea una nueva invitación para compartir una encuesta.

    Args:
        survey_id: ID de la encuesta
        expires_in_hours: Horas hasta que expire (1-720)

    Returns:
        Datos de la invitación creada
    """
    try:
        crud = InvitationCRUD(db)
        invitation = crud.create_invitation(survey_id, expires_in_hours)

        return {
            "success": True,
            "invitation": invitation,
            "share_url": f"/survey/{survey_id}?token={invitation['token']}"
        }
    except Exception as e:
        logger.error(f"Error al crear invitación: {str(e)}")
        raise HTTPException(status_code=400, detail="Error al crear invitación")


@router.get("/surveys/{survey_id}/invitations")
def get_survey_invitations(
        survey_id: str,
        db: Session = Depends(get_db)
):
    """Obtiene todas las invitaciones de una encuesta"""
    try:
        crud = InvitationCRUD(db)
        invitations = crud.get_invitations(survey_id)

        return {
            "success": True,
            "invitations": invitations
        }
    except Exception as e:
        logger.error(f"Error al obtener invitaciones: {str(e)}")
        raise HTTPException(status_code=400, detail="Error al obtener invitaciones")


@router.get("/surveys/validate-invitation/{token}")
def validate_invitation(
        token: str,
        db: Session = Depends(get_db)
):
    """Valida si una invitación es válida"""
    try:
        crud = InvitationCRUD(db)
        result = crud.validate_invitation(token)

        if not result["valid"]:
            raise HTTPException(status_code=410, detail=result.get("error", "Invitación no válida"))

        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error al validar invitación: {str(e)}")
        raise HTTPException(status_code=400, detail="Error al validar invitación")


@router.post("/surveys/{survey_id}/check-respondent")
def check_respondent(
        survey_id: str,
        respondent_identifier: str = Query(...),
        db: Session = Depends(get_db)
):
    """Verifica si un respondiente ya respondió"""
    try:
        crud = InvitationCRUD(db)
        can_respond = crud.check_respondent_can_respond(survey_id, respondent_identifier)

        return {
            "can_respond": can_respond
        }
    except Exception as e:
        logger.error(f"Error al verificar respondiente: {str(e)}")
        raise HTTPException(status_code=400, detail="Error al verificar respondiente")


@router.post("/surveys/{survey_id}/deactivate-invitation/{token}")
def deactivate_invitation(
        survey_id: str,
        token: str,
        db: Session = Depends(get_db)
):
    """Desactiva una invitación"""
    try:
        crud = InvitationCRUD(db)
        success = crud.deactivate_invitation(token)

        if not success:
            raise HTTPException(status_code=404, detail="Invitación no encontrada")

        return {
            "success": True,
            "message": "Invitación desactivada"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error al desactivar invitación: {str(e)}")
        raise HTTPException(status_code=400, detail="Error al desactivar invitación")
