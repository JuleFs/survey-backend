from sqlalchemy.orm import Session, joinedload
from sqlalchemy import and_, func
from typing import List, Optional, Dict, Any
import uuid
import logging
from datetime import datetime

from database import (
    Survey as DBSurvey,
    Question as DBQuestion,
    SurveySection as DBSurveySection,
    SurveyResponse as DBSurveyResponse,
    QuestionResponse as DBQuestionResponse
)
from schemas import SurveyCreate, SurveyUpdate, SectionCreate, QuestionCreate

logger = logging.getLogger(__name__)


class SurveyCRUD:
    """Operaciones CRUD para encuestas con secciones"""

    @staticmethod
    def get_survey_with_relations(db: Session, survey_id: uuid.UUID) -> Optional[DBSurvey]:
        """Obtener encuesta con todas sus relaciones cargadas"""
        return db.query(DBSurvey).options(
            joinedload(DBSurvey.sections).joinedload(DBSurveySection.questions),
            joinedload(DBSurvey.questions),
            joinedload(DBSurvey.responses)
        ).filter(DBSurvey.id == survey_id).first()

    @staticmethod
    def create_survey_with_sections(db: Session, survey_data: SurveyCreate) -> DBSurvey:
        """Crear encuesta completa con secciones y preguntas"""
        try:
            # Crear encuesta principal
            db_survey = DBSurvey(
                title=survey_data.title,
                description=survey_data.description,
                instructions=survey_data.instructions,
                header_image_url=survey_data.header_image_url,
                footer_text=survey_data.footer_text,
                theme_color=survey_data.theme_color,
                font_size=survey_data.font_size,
                show_question_numbers=survey_data.show_question_numbers,
                show_required_asterisk=survey_data.show_required_asterisk,
                pdf_settings=survey_data.pdf_settings.model_dump() if survey_data.pdf_settings else {},
                is_active=survey_data.is_active
            )

            db.add(db_survey)
            db.flush()

            # Mapeo de secciones temporales a reales
            section_mapping = {}

            # Crear secciones
            for section_data in survey_data.sections:
                db_section = DBSurveySection(
                    survey_id=db_survey.id,
                    title=section_data.title,
                    description=section_data.description,
                    section_order=section_data.section_order
                )
                db.add(db_section)
                db.flush()

                # Mapear orden de sección a ID real
                section_mapping[section_data.section_order] = db_section.id

            # Crear preguntas
            for question_data in survey_data.questions:
                section_id = None

                # Resolver section_id
                if question_data.section_id:
                    try:
                        # Intentar como UUID directo
                        section_id = uuid.UUID(question_data.section_id)
                    except ValueError:
                        # Buscar por orden de sección si es un string como "section_0"
                        if question_data.section_id.startswith("section_"):
                            order = int(question_data.section_id.split("_")[1])
                            section_id = section_mapping.get(order)

                db_question = DBQuestion(
                    survey_id=db_survey.id,
                    section_id=section_id,
                    question_text=question_data.question_text,
                    question_type=question_data.question_type,
                    question_image_url=question_data.question_image_url,
                    help_text=question_data.help_text,
                    is_required=question_data.is_required,
                    question_order=question_data.question_order
                )
                db.add(db_question)

            db.commit()
            return db_survey

        except Exception as e:
            db.rollback()
            raise e

    @staticmethod
    def update_survey_with_sections(db: Session, survey_id: uuid.UUID, survey_data: SurveyUpdate) -> DBSurvey:
        """Actualizar encuesta con secciones y preguntas"""
        try:
            survey = db.query(DBSurvey).filter(DBSurvey.id == survey_id).first()
            if not survey:
                raise ValueError("Encuesta no encontrada")

            # Actualizar campos básicos
            update_data = survey_data.model_dump(exclude_unset=True, exclude={'sections', 'questions'})
            for field, value in update_data.items():
                if field == 'pdf_settings' and value:
                    setattr(survey, field, value.model_dump() if hasattr(value, 'model_dump') else value)
                else:
                    setattr(survey, field, value)

            survey.updated_at = datetime.now()

            # Actualizar secciones si se proporcionan
            if survey_data.sections is not None:
                # Eliminar secciones existentes (CASCADE eliminará preguntas relacionadas)
                db.query(DBSurveySection).filter(DBSurveySection.survey_id == survey_id).delete()

                # Crear nuevas secciones
                section_mapping = {}
                for section_data in survey_data.sections:
                    db_section = DBSurveySection(
                        survey_id=survey_id,
                        title=section_data.title,
                        description=section_data.description,
                        section_order=section_data.section_order
                    )
                    db.add(db_section)
                    db.flush()
                    section_mapping[section_data.section_order] = db_section.id

            # Actualizar preguntas si se proporcionan
            if survey_data.questions is not None:
                # Eliminar preguntas existentes
                db.query(DBQuestion).filter(DBQuestion.survey_id == survey_id).delete()

                # Crear nuevas preguntas
                for question_data in survey_data.questions:
                    section_id = None
                    if question_data.section_id:
                        try:
                            section_id = uuid.UUID(question_data.section_id)
                        except ValueError:
                            if question_data.section_id.startswith("section_"):
                                order = int(question_data.section_id.split("_")[1])
                                section_id = section_mapping.get(order)

                    db_question = DBQuestion(
                        survey_id=survey_id,
                        section_id=section_id,
                        question_text=question_data.question_text,
                        question_type=question_data.question_type,
                        question_image_url=question_data.question_image_url,
                        help_text=question_data.help_text,
                        is_required=question_data.is_required,
                        question_order=question_data.question_order
                    )
                    db.add(db_question)

            db.commit()
            return survey

        except Exception as e:
            db.rollback()
            raise e

    @staticmethod
    def get_survey_statistics(db: Session, survey_id: uuid.UUID) -> Dict[str, Any]:
        """Obtener estadísticas detalladas de una encuesta"""
        survey = SurveyCRUD.get_survey_with_relations(db, survey_id)
        if not survey:
            raise ValueError("Encuesta no encontrada")

        # Estadísticas básicas
        total_responses = db.query(DBSurveyResponse).filter(
            DBSurveyResponse.survey_id == survey_id
        ).count()

        # Estadísticas por sección
        sections_stats = []
        for section in sorted(survey.sections, key=lambda x: x.section_order):
            section_questions = [q for q in survey.questions if q.section_id == section.id]

            questions_stats = []
            for question in sorted(section_questions, key=lambda x: x.question_order):
                question_stats = SurveyCRUD._get_question_statistics(db, question.id, survey_id)
                question_stats['section_title'] = section.title
                questions_stats.append(question_stats)

            sections_stats.append({
                'section_id': str(section.id),
                'section_title': section.title,
                'questions': questions_stats
            })

        # Preguntas sin sección
        questions_without_section = [q for q in survey.questions if q.section_id is None]
        general_questions_stats = []
        for question in sorted(questions_without_section, key=lambda x: x.question_order):
            question_stats = SurveyCRUD._get_question_statistics(db, question.id, survey_id)
            general_questions_stats.append(question_stats)

        return {
            'survey_id': str(survey_id),
            'title': survey.title,
            'total_responses': total_responses,
            'sections': sections_stats,
            'questions': general_questions_stats
        }

    @staticmethod
    def _get_question_statistics(db: Session, question_id: uuid.UUID, survey_id: uuid.UUID) -> Dict[str, Any]:
        """Obtener estadísticas de una pregunta específica"""
        question = db.query(DBQuestion).filter(DBQuestion.id == question_id).first()

        # Obtener respuestas
        responses = db.query(DBQuestionResponse).join(DBSurveyResponse).filter(
            DBQuestionResponse.question_id == question_id,
            DBSurveyResponse.survey_id == survey_id
        ).all()

        response_values = [r.response_value for r in responses]
        numeric_values = [r.numeric_value for r in responses if r.numeric_value is not None]

        # Distribución de respuestas
        distribution = {}
        for value in response_values:
            distribution[value] = distribution.get(value, 0) + 1

        # Estadísticas numéricas
        avg_value = sum(numeric_values) / len(numeric_values) if numeric_values else None
        min_value = min(numeric_values) if numeric_values else None
        max_value = max(numeric_values) if numeric_values else None

        return {
            'question_id': str(question_id),
            'question_text': question.question_text,
            'question_type': question.question_type,
            'total_responses': len(responses),
            'average_value': avg_value,
            'min_value': min_value,
            'max_value': max_value,
            'distribution': distribution
        }

    @staticmethod
    def validate_survey_data(survey_data: SurveyCreate) -> List[str]:
        """Validar datos de encuesta antes de crear"""
        errors = []

        if not survey_data.title.strip():
            errors.append("El título es requerido")

        if not survey_data.questions:
            errors.append("Debe incluir al menos una pregunta")

        # Validar secciones
        section_orders = [s.section_order for s in survey_data.sections]
        if len(section_orders) != len(set(section_orders)):
            errors.append("Los órdenes de sección deben ser únicos")

        for section in survey_data.sections:
            if not section.title.strip():
                errors.append(f"La sección en posición {section.section_order} debe tener título")

        # Validar preguntas
        question_orders = [q.question_order for q in survey_data.questions]
        if len(question_orders) != len(set(question_orders)):
            errors.append("Los órdenes de pregunta deben ser únicos")

        for question in survey_data.questions:
            if not question.question_text.strip():
                errors.append(f"La pregunta en posición {question.question_order} debe tener texto")

            if question.question_type not in ['likert', 'yesno', 'numeric']:
                errors.append(f"Tipo de pregunta inválido: {question.question_type}")

        return errors

    @staticmethod
    def get_survey_dict(survey_id: str, db: Session) -> Optional[Dict[str, Any]]:
        """
        Obtiene una encuesta completa en formato diccionario para PDF.
        Incluye secciones, preguntas y toda la configuración.

        Args:
            survey_id: ID de la encuesta (puede ser string o UUID)

        Returns:
            Diccionario con la estructura completa de la encuesta o None
        """
        try:
            # Importar modelos aquí para evitar ciclos de importación
            from database import Survey, SurveySection, Question

            # Convertir string a UUID si es necesario
            survey_uuid = uuid.UUID(survey_id) if isinstance(survey_id, str) else survey_id

            # Obtener la encuesta con sus relaciones
            survey = db.query(Survey).filter(Survey.id == survey_uuid).first()

            if not survey:
                logger.warning(f"Encuesta no encontrada: {survey_id}")
                return None

            # Obtener secciones ordenadas
            sections = db.query(SurveySection).filter(
                SurveySection.survey_id == survey_uuid
            ).order_by(SurveySection.section_order).all()

            # Obtener todas las preguntas ordenadas
            questions = db.query(Question).filter(
                Question.survey_id == survey_uuid
            ).order_by(Question.question_order).all()

            # Construir estructura de secciones con sus preguntas
            sections_data = []
            for section in sections:
                section_questions = [q for q in questions if q.section_id == section.id]
                sections_data.append({
                    "id": str(section.id),
                    "title": section.title,
                    "description": section.description,
                    "section_order": section.section_order,
                    "questions": [
                        {
                            "id": str(q.id),
                            "question_text": q.question_text,
                            "question_type": q.question_type,
                            "question_image_url": q.question_image_url,
                            "help_text": q.help_text,
                            "is_required": q.is_required,
                            "question_order": q.question_order,
                        }
                        for q in section_questions
                    ]
                })

            # Obtener preguntas sin sección asignada
            general_questions = [q for q in questions if q.section_id is None]
            if general_questions:
                sections_data.append({
                    "id": "general",
                    "title": "Preguntas Generales",
                    "description": "",
                    "section_order": len(sections_data),
                    "questions": [
                        {
                            "id": str(q.id),
                            "question_text": q.question_text,
                            "question_type": q.question_type,
                            "question_image_url": q.question_image_url,
                            "help_text": q.help_text,
                            "is_required": q.is_required,
                            "question_order": q.question_order,
                        }
                        for q in general_questions
                    ]
                })

            # Construir diccionario de la encuesta
            survey_dict = {
                "id": str(survey.id),
                "title": survey.title,
                "description": survey.description or "",
                "instructions": survey.instructions or "",
                "header_image_url": survey.header_image_url,
                "footer_text": survey.footer_text or "",
                "is_active": survey.is_active,
                "created_at": survey.created_at.isoformat() if survey.created_at else None,
                "updated_at": survey.updated_at.isoformat() if survey.updated_at else None,
                "sections": sections_data,
                "pdf_settings": {
                    "page_size": survey.pdf_settings.get("page_size", "A4") if survey.pdf_settings else "A4",
                    "orientation": survey.pdf_settings.get("orientation",
                                                           "portrait") if survey.pdf_settings else "portrait",
                    "margins": survey.pdf_settings.get("margins", {
                        "top": 20,
                        "bottom": 20,
                        "left": 15,
                        "right": 15
                    }) if survey.pdf_settings else {
                        "top": 20,
                        "bottom": 20,
                        "left": 15,
                        "right": 15
                    },
                    "include_header": survey.pdf_settings.get("include_header", True) if survey.pdf_settings else True,
                    "include_footer": survey.pdf_settings.get("include_footer", True) if survey.pdf_settings else True,
                    "watermark": survey.pdf_settings.get("watermark") if survey.pdf_settings else None,
                }
            }

            logger.info(f"Encuesta {survey_id} obtenida exitosamente para PDF")
            return survey_dict

        except ValueError as e:
            logger.error(f"Error al convertir UUID: {str(e)}")
            return None
        except Exception as e:
            logger.error(f"Error al obtener encuesta para PDF: {str(e)}")
            return None


# Instancia global para usar en los endpoints
survey_crud = SurveyCRUD()
