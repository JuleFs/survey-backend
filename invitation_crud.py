from sqlalchemy.orm import Session
from fastapi import Depends
from sqlalchemy import select
from uuid import UUID
import uuid
import logging
from datetime import datetime, timedelta
import secrets

logger = logging.getLogger(__name__)


class InvitationCRUD:
    """Clase para operaciones CRUD en invitaciones de encuestas"""

    def __init__(self, db: Session):
        self.db = db

    def create_invitation(self, survey_id: str, expires_in_hours: int = 24) -> dict:
        """
        Crea una nueva invitación para una encuesta.

        Args:
            survey_id: ID de la encuesta
            expires_in_hours: Horas hasta que expire la invitación

        Returns:
            Diccionario con los datos de la invitación
        """
        try:
            from database import SurveyInvitation

            survey_uuid = UUID(survey_id) if isinstance(survey_id, str) else survey_id

            # Generar token único
            token = secrets.token_urlsafe(32)

            # Calcular fecha de expiración
            expires_at = datetime.utcnow() + timedelta(hours=expires_in_hours)

            # Crear invitación
            invitation = SurveyInvitation(
                survey_id=survey_uuid,
                token=token,
                expires_at=expires_at,
                is_active=True
            )

            self.db.add(invitation)
            self.db.commit()

            logger.info(f"Invitación creada para encuesta {survey_id}")

            return {
                "id": str(invitation.id),
                "token": token,
                "survey_id": str(invitation.survey_id),
                "expires_at": invitation.expires_at.isoformat(),
                "created_at": invitation.created_at.isoformat(),
                "is_active": invitation.is_active,
            }
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error al crear invitación: {str(e)}")
            raise

    def validate_invitation(self, token: str) -> dict:
        """
        Valida si una invitación es válida y no ha expirado.

        Args:
            token: Token de la invitación

        Returns:
            Diccionario con datos de la invitación o errores
        """
        try:
            from database import SurveyInvitation

            invitation = self.db.query(SurveyInvitation).filter(
                SurveyInvitation.token == token
            ).first()

            if not invitation:
                return {"valid": False, "error": "Invitación no encontrada"}

            if not invitation.is_active:
                return {"valid": False, "error": "Invitación desactivada"}

            if invitation.is_expired():
                return {"valid": False, "error": "Invitación expirada"}

            return {
                "valid": True,
                "survey_id": str(invitation.survey_id),
                "token": token
            }
        except Exception as e:
            logger.error(f"Error al validar invitación: {str(e)}")
            return {"valid": False, "error": "Error al validar"}

    def check_respondent_can_respond(self, survey_id: str, respondent_identifier: str) -> bool:
        """
        Verifica si un respondiente ya ha respondido la encuesta.

        Args:
            survey_id: ID de la encuesta
            respondent_identifier: Identificador único del respondiente (hash del browser)

        Returns:
            True si puede responder, False si ya respondió
        """
        try:
            from database import SurveyRespondent

            survey_uuid = UUID(survey_id) if isinstance(survey_id, str) else survey_id

            respondent = self.db.query(SurveyRespondent).filter(
                SurveyRespondent.survey_id == survey_uuid,
                SurveyRespondent.respondent_identifier == respondent_identifier
            ).first()

            logger.error(f"respondiente: {str(respondent)}")

            if respondent and respondent.has_responded:
                return False

            return True
        except Exception as e:
            logger.error(f"Error al verificar respondiente: {str(e)}")
            return True

    def register_respondent(self, survey_id: str, respondent_identifier: str, token: str = None) -> dict:
        """
        Registra a un respondiente en la encuesta.

        Args:
            survey_id: ID de la encuesta
            respondent_identifier: Identificador único del respondiente
            token: Token de invitación (opcional)

        Returns:
            Diccionario con datos del respondiente
        """
        try:
            from database import SurveyRespondent

            survey_uuid = UUID(survey_id) if isinstance(survey_id, str) else survey_id

            # Buscar si ya existe
            respondent = self.db.query(SurveyRespondent).filter(
                SurveyRespondent.survey_id == survey_uuid,
                SurveyRespondent.respondent_identifier == respondent_identifier
            ).first()

            if not respondent:
                respondent = SurveyRespondent(
                    survey_id=survey_uuid,
                    respondent_identifier=respondent_identifier,
                    invitation_token=token
                )
                self.db.add(respondent)

            self.db.commit()

            return {
                "id": str(respondent.id),
                "survey_id": str(respondent.survey_id),
                "has_responded": respondent.has_responded,
            }
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error al registrar respondiente: {str(e)}")
            raise

    def mark_as_responded(self, survey_id: str, respondent_identifier: str) -> bool:
        """
        Marca a un respondiente como que ya respondió.

        Args:
            survey_id: ID de la encuesta
            respondent_identifier: Identificador único del respondiente

        Returns:
            True si se marcó correctamente
        """
        try:
            from database import SurveyRespondent

            survey_uuid = UUID(survey_id) if isinstance(survey_id, str) else survey_id

            respondent = self.db.query(SurveyRespondent).filter(
                SurveyRespondent.survey_id == survey_uuid,
                SurveyRespondent.respondent_identifier == respondent_identifier
            ).first()

            if respondent:
                respondent.has_responded = True
                respondent.responded_at = datetime.utcnow()
                self.db.commit()
                return True

            return False
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error al marcar respondiente: {str(e)}")
            return False

    def get_invitations(self, survey_id: str) -> list:
        """Obtiene todas las invitaciones de una encuesta"""
        try:
            from database import SurveyInvitation

            survey_uuid = UUID(survey_id) if isinstance(survey_id, str) else survey_id

            invitations = self.db.query(SurveyInvitation).filter(
                SurveyInvitation.survey_id == survey_uuid
            ).all()

            return [
                {
                    "id": str(inv.id),
                    "token": inv.token,
                    "expires_at": inv.expires_at.isoformat(),
                    "created_at": inv.created_at.isoformat(),
                    "is_active": inv.is_active,
                    "is_expired": inv.is_expired(),
                    "responses_count": len(inv.respondents),
                }
                for inv in invitations
            ]
        except Exception as e:
            logger.error(f"Error al obtener invitaciones: {str(e)}")
            return []

    def deactivate_invitation(self, token: str) -> bool:
        """Desactiva una invitación"""
        try:
            from database import SurveyInvitation

            invitation = self.db.query(SurveyInvitation).filter(
                SurveyInvitation.token == token
            ).first()

            if invitation:
                invitation.is_active = False
                self.db.commit()
                return True

            return False
        except Exception as e:
            self.db.rollback()
            logger.error(f"Error al desactivar invitación: {str(e)}")
            return False
