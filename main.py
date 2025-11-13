from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse

import invitation_routes
from crud_operations import SurveyCRUD
from pdf_generator import SurveyPDFGenerator
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func, desc, and_
from typing import List, Optional, Dict, Any
import uuid
import pdf_routes
from datetime import datetime
import json
import io
import os

# Importar modelos y esquemas actualizados
from database import get_db, Survey as DBSurvey, Question as DBQuestion, SurveySection as DBSurveySection, \
    SurveyResponse as DBSurveyResponse, QuestionResponse as DBQuestionResponse, UploadedFile as DBUploadedFile, \
    SurveyRespondent as DBSurveyRespondent
from schemas import (
    Survey, SurveyCreate, SurveyUpdate, SurveyWithStats,
    Question, QuestionCreate, QuestionUpdate,
    Section, SectionCreate, SectionUpdate, SectionWithQuestions,
    SurveyResponse, SurveyResponseCreate, QuestionResponseCreate,
    SurveyStat, QuestionStat, SectionStat,
    UploadedFile
)

app = FastAPI(title="Survey API with Sections", version="2.0.0")

app.include_router(pdf_routes.pdf_router)
app.include_router(invitation_routes.router)


# Configurar CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "https://your-frontend-domain.com"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Funciones auxiliares para conversión de datos
def db_survey_to_pydantic(db_survey: DBSurvey) -> Survey:
    """Convierte un objeto Survey de la BD a Pydantic con secciones"""

    # Organizar preguntas por sección
    sections_with_questions = []
    questions_without_section = []

    # Crear diccionario de secciones
    sections_dict = {section.id: section for section in db_survey.sections}

    # Procesar secciones con sus preguntas
    for section in db_survey.sections:
        section_questions = [
            Question(
                id=str(q.id),
                question_text=q.question_text,
                question_type=q.question_type,
                question_image_url=q.question_image_url,
                help_text=q.help_text,
                is_required=q.is_required,
                question_order=q.question_order,
                section_id=str(q.section_id) if q.section_id else None,
                created_at=q.created_at.isoformat(),
                survey_id=str(q.survey_id)
            )
            for q in db_survey.questions
            if q.section_id == section.id
        ]

        sections_with_questions.append(
            SectionWithQuestions(
                id=str(section.id),
                title=section.title,
                description=section.description,
                section_order=section.section_order,
                survey_id=str(section.survey_id),
                created_at=section.created_at.isoformat(),
                questions=sorted(section_questions, key=lambda x: x.question_order)
            )
        )

    # Preguntas sin sección
    questions_without_section = [
        Question(
            id=str(q.id),
            question_text=q.question_text,
            question_type=q.question_type,
            question_image_url=q.question_image_url,
            help_text=q.help_text,
            is_required=q.is_required,
            question_order=q.question_order,
            section_id=None,
            created_at=q.created_at.isoformat(),
            survey_id=str(q.survey_id)
        )
        for q in db_survey.questions
        if q.section_id is None
    ]

    return Survey(
        id=str(db_survey.id),
        title=db_survey.title,
        description=db_survey.description or "",
        instructions=db_survey.instructions,
        header_image_url=db_survey.header_image_url,
        footer_text=db_survey.footer_text,
        pdf_settings=db_survey.pdf_settings or {},
        created_at=db_survey.created_at.isoformat(),
        updated_at=db_survey.updated_at.isoformat(),
        is_active=db_survey.is_active,
        sections=sorted(sections_with_questions, key=lambda x: x.section_order),
        questions=sorted(questions_without_section, key=lambda x: x.question_order)
    )


# ENDPOINTS ACTUALIZADOS

@app.get("/surveys", response_model=List[SurveyWithStats])
async def get_surveys(db: Session = Depends(get_db)):
    """Obtener todas las encuestas con estadísticas"""
    try:
        surveys = db.query(DBSurvey).options(
            joinedload(DBSurvey.sections).joinedload(DBSurveySection.questions),
            joinedload(DBSurvey.questions),
            joinedload(DBSurvey.responses)
        ).all()

        result = []
        for survey in surveys:
            survey_data = db_survey_to_pydantic(survey)

            # Calcular estadísticas
            total_responses = db.query(DBSurveyResponse).filter(
                DBSurveyResponse.survey_id == survey.id
            ).count()

            result.append(SurveyWithStats(
                **survey_data.model_dump(),
                total_responses=total_responses
            ))

        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al obtener encuestas: {str(e)}")


@app.get("/surveys/{survey_id}", response_model=Survey)
async def get_survey(survey_id: str, db: Session = Depends(get_db)):
    """Obtener una encuesta específica con sus secciones y preguntas"""
    try:
        survey = db.query(DBSurvey).options(
            joinedload(DBSurvey.sections).joinedload(DBSurveySection.questions),
            joinedload(DBSurvey.questions)
        ).filter(DBSurvey.id == uuid.UUID(survey_id)).first()

        if not survey:
            raise HTTPException(status_code=404, detail="Encuesta no encontrada")

        return db_survey_to_pydantic(survey)
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de encuesta inválido")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al obtener encuesta: {str(e)}")


@app.post("/surveys", response_model=Survey, status_code=201)
async def create_survey(survey_data: SurveyCreate, db: Session = Depends(get_db)):
    """Crear una nueva encuesta con secciones y preguntas"""
    try:
        # Validaciones adicionales
        if not survey_data.title.strip():
            raise HTTPException(status_code=400, detail="El título es requerido")

        if not survey_data.questions:
            raise HTTPException(status_code=400, detail="Debe incluir al menos una pregunta")

        # Validar que todas las preguntas tengan texto
        for i, question in enumerate(survey_data.questions):
            if not question.question_text.strip():
                raise HTTPException(status_code=400, detail=f"La pregunta {i + 1} debe tener texto")

        # Crear la encuesta principal
        db_survey = DBSurvey(
            title=survey_data.title,
            description=survey_data.description,
            instructions=survey_data.instructions,
            header_image_url=survey_data.header_image_url,
            footer_text=survey_data.footer_text,
            pdf_settings=survey_data.pdf_settings.model_dump() if survey_data.pdf_settings else {},
            is_active=survey_data.is_active
        )

        db.add(db_survey)
        db.flush()  # Para obtener el ID de la encuesta

        # Crear secciones
        section_id_mapping = {}  # Para mapear IDs temporales con IDs reales

        for section_data in survey_data.sections:
            if not section_data.title.strip():
                raise HTTPException(status_code=400,
                                    detail=f"La sección en posición {section_data.section_order} debe tener título")

            db_section = DBSurveySection(
                survey_id=db_survey.id,
                title=section_data.title,
                description=section_data.description,
                section_order=section_data.section_order
            )
            db.add(db_section)
            db.flush()  # Para obtener el ID de la sección

            # Mapear ID temporal (si existe) con ID real
            section_id_mapping[f"section_{section_data.section_order}"] = db_section.id
            section_id_mapping[str(section_data.section_order)] = db_section.id

        # Crear preguntas
        for question_data in survey_data.questions:
            # Resolver section_id si es necesario
            section_id = None
            if question_data.section_id:
                try:
                    # Intentar usar como UUID directo
                    section_id = uuid.UUID(question_data.section_id)
                except ValueError:
                    # Si no es UUID válido, buscar en el mapeo
                    section_id = section_id_mapping.get(question_data.section_id)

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

        # Recargar la encuesta con todas las relaciones
        db.refresh(db_survey)
        survey = db.query(DBSurvey).options(
            joinedload(DBSurvey.sections).joinedload(DBSurveySection.questions),
            joinedload(DBSurvey.questions)
        ).filter(DBSurvey.id == db_survey.id).first()

        return db_survey_to_pydantic(survey)

    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error al crear encuesta: {str(e)}")


@app.put("/surveys/{survey_id}", response_model=Survey)
async def update_survey(survey_id: str, survey_data: SurveyUpdate, db: Session = Depends(get_db)):
    """Actualizar una encuesta existente"""
    try:
        survey = db.query(DBSurvey).filter(DBSurvey.id == uuid.UUID(survey_id)).first()
        if not survey:
            raise HTTPException(status_code=404, detail="Encuesta no encontrada")

        # Actualizar campos básicos de la encuesta
        update_data = survey_data.model_dump(exclude_unset=True, exclude={'sections', 'questions'})
        for field, value in update_data.items():
            if field == 'pdf_settings' and value:
                setattr(survey, field, value.model_dump() if hasattr(value, 'model_dump') else value)
            else:
                setattr(survey, field, value)

        survey.updated_at = datetime.now()

        # Actualizar secciones si se proporcionan
        if survey_data.sections is not None:
            # Eliminar secciones existentes
            db.query(DBSurveySection).filter(DBSurveySection.survey_id == survey.id).delete()

            # Crear nuevas secciones
            section_id_mapping = {}
            for section_data in survey_data.sections:
                db_section = DBSurveySection(
                    survey_id=survey.id,
                    title=section_data.title,
                    description=section_data.description,
                    section_order=section_data.section_order
                )
                db.add(db_section)
                db.flush()
                section_id_mapping[f"section_{section_data.section_order}"] = db_section.id

        # Actualizar preguntas si se proporcionan
        if survey_data.questions is not None:
            # Eliminar preguntas existentes
            db.query(DBQuestion).filter(DBQuestion.survey_id == survey.id).delete()

            # Crear nuevas preguntas
            for question_data in survey_data.questions:
                section_id = None
                if question_data.section_id:
                    try:
                        section_id = uuid.UUID(question_data.section_id)
                    except ValueError:
                        section_id = section_id_mapping.get(question_data.section_id)

                db_question = DBQuestion(
                    survey_id=survey.id,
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

        # Recargar la encuesta actualizada
        updated_survey = db.query(DBSurvey).options(
            joinedload(DBSurvey.sections).joinedload(DBSurveySection.questions),
            joinedload(DBSurvey.questions)
        ).filter(DBSurvey.id == survey.id).first()

        return db_survey_to_pydantic(updated_survey)

    except ValueError:
        raise HTTPException(status_code=400, detail="ID de encuesta inválido")
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error al actualizar encuesta: {str(e)}")


@app.delete("/surveys/{survey_id}")
async def delete_survey(survey_id: str, db: Session = Depends(get_db)):
    """Eliminar una encuesta"""
    try:
        survey = db.query(DBSurvey).filter(DBSurvey.id == uuid.UUID(survey_id)).first()
        if not survey:
            raise HTTPException(status_code=404, detail="Encuesta no encontrada")

        db.delete(survey)
        db.commit()

        return {"message": "Encuesta eliminada exitosamente"}
    except ValueError:
        raise HTTPException(status_code=400, detail="ID de encuesta inválido")
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error al eliminar encuesta: {str(e)}")


def ensure_uuid(value):
    return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))


@app.post("/surveys/{survey_id}/responses")
async def submit_response(
        survey_id: str,
        response_data: SurveyResponseCreate,
        request: Request,
        db: Session = Depends(get_db)
):
    """Enviar respuesta a una encuesta"""
    try:
        survey_uuid = ensure_uuid(survey_id)
        # Verificar que la encuesta existe y está activa
        survey = db.query(DBSurvey).filter(
            DBSurvey.id == uuid.UUID(survey_id),
            DBSurvey.is_active == True
        ).first()

        if not survey:
            raise HTTPException(status_code=404, detail="Encuesta no encontrada o inactiva")

        # Crear respuesta principal
        db_response = DBSurveyResponse(
            survey_id=ensure_uuid(survey_id),
            respondent_id=response_data.respondent_id,
            ip_address=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent")
        )

        db.add(db_response)
        db.flush()

        # Crear respuestas individuales
        for question_response in response_data.responses:
            # Verificar que la pregunta existe
            question = db.query(DBQuestion).filter(
                DBQuestion.id == ensure_uuid(question_response.question_id),
                DBQuestion.survey_id == ensure_uuid(survey_id)
            ).first()

            if not question:
                raise HTTPException(
                    status_code=400,
                    detail=f"Pregunta {question_response.question_id} no encontrada"
                )

            # Convertir valor numérico si es posible
            numeric_value = None
            try:
                numeric_value = float(question_response.response_value)
            except (ValueError, TypeError):
                pass

            respondent = DBSurveyRespondent(
                survey_id=ensure_uuid(survey_id),
                respondent_identifier=response_data.respondent_id,
                has_responded=True
            )
            db.add(respondent)

            db_question_response = DBQuestionResponse(
                survey_response_id=db_response.id,
                question_id=ensure_uuid(question_response.question_id),
                response_value=question_response.response_value,
                numeric_value=numeric_value
            )
            db.add(db_question_response)

        db.commit()

        return {
            "message": "Respuesta enviada exitosamente",
            "response_id": str(db_response.id)
        }

    except ValueError:
        raise HTTPException(status_code=400, detail="ID inválido")
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error al enviar respuesta: {str(e)}")


@app.get("/surveys/{survey_id}/stats", response_model=SurveyStat)
async def get_survey_stats(survey_id: str, db: Session = Depends(get_db)):
    """Obtener estadísticas de una encuesta organizadas por secciones"""
    try:
        survey = db.query(DBSurvey).options(
            joinedload(DBSurvey.sections),
            joinedload(DBSurvey.questions)
        ).filter(DBSurvey.id == uuid.UUID(survey_id)).first()

        if not survey:
            raise HTTPException(status_code=404, detail="Encuesta no encontrada")

        # Obtener total de respuestas
        total_responses = db.query(DBSurveyResponse).filter(
            DBSurveyResponse.survey_id == uuid.UUID(survey_id)
        ).count()

        # Estadísticas por sección
        sections_stats = []
        for section in survey.sections:
            section_questions = [q for q in survey.questions if q.section_id == section.id]
            questions_stats = []

            for question in section_questions:
                # Obtener respuestas de la pregunta
                responses = db.query(DBQuestionResponse).join(DBSurveyResponse).filter(
                    DBQuestionResponse.question_id == question.id,
                    DBSurveyResponse.survey_id == uuid.UUID(survey_id)
                ).all()

                # Calcular estadísticas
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

                questions_stats.append(QuestionStat(
                    question_id=str(question.id),
                    question_text=question.question_text,
                    question_type=question.question_type,
                    section_title=section.title,
                    total_responses=len(responses),
                    average_value=avg_value,
                    min_value=min_value,
                    max_value=max_value,
                    distribution=distribution
                ))

            sections_stats.append(SectionStat(
                section_id=str(section.id),
                section_title=section.title,
                questions=questions_stats
            ))

        # Preguntas sin sección
        questions_without_section = [q for q in survey.questions if q.section_id is None]
        general_questions_stats = []

        for question in questions_without_section:
            responses = db.query(DBQuestionResponse).join(DBSurveyResponse).filter(
                DBQuestionResponse.question_id == question.id,
                DBSurveyResponse.survey_id == uuid.UUID(survey_id)
            ).all()

            response_values = [r.response_value for r in responses]
            numeric_values = [r.numeric_value for r in responses if r.numeric_value is not None]

            distribution = {}
            for value in response_values:
                distribution[value] = distribution.get(value, 0) + 1

            avg_value = sum(numeric_values) / len(numeric_values) if numeric_values else None
            min_value = min(numeric_values) if numeric_values else None
            max_value = max(numeric_values) if numeric_values else None

            general_questions_stats.append(QuestionStat(
                question_id=str(question.id),
                question_text=question.question_text,
                question_type=question.question_type,
                section_title=None,
                total_responses=len(responses),
                average_value=avg_value,
                min_value=min_value,
                max_value=max_value,
                distribution=distribution
            ))

        return SurveyStat(
            survey_id=str(survey.id),
            title=survey.title,
            total_responses=total_responses,
            sections=sections_stats,
            questions=general_questions_stats
        )

    except ValueError:
        raise HTTPException(status_code=400, detail="ID de encuesta inválido")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al obtener estadísticas: {str(e)}")


@app.get("/surveys/{survey_id}/export")
async def export_survey_data(survey_id: str, db: Session = Depends(get_db)):
    """Exportar datos completos de una encuesta"""
    try:
        survey = db.query(DBSurvey).options(
            joinedload(DBSurvey.sections).joinedload(DBSurveySection.questions),
            joinedload(DBSurvey.questions),
            joinedload(DBSurvey.responses).joinedload(DBSurveyResponse.question_responses)
        ).filter(DBSurvey.id == uuid.UUID(survey_id)).first()

        if not survey:
            raise HTTPException(status_code=404, detail="Encuesta no encontrada")

        # Preparar datos para exportación
        export_data = {
            "survey": {
                "id": str(survey.id),
                "title": survey.title,
                "description": survey.description,
                "created_at": survey.created_at.isoformat(),
                "total_responses": len(survey.responses)
            },
            "sections": [
                {
                    "id": str(section.id),
                    "title": section.title,
                    "description": section.description,
                    "order": section.section_order,
                    "questions": [
                        {
                            "id": str(q.id),
                            "text": q.question_text,
                            "type": q.question_type,
                            "required": q.is_required,
                            "order": q.question_order
                        }
                        for q in survey.questions if q.section_id == section.id
                    ]
                }
                for section in sorted(survey.sections, key=lambda x: x.section_order)
            ],
            "questions_without_section": [
                {
                    "id": str(q.id),
                    "text": q.question_text,
                    "type": q.question_type,
                    "required": q.is_required,
                    "order": q.question_order
                }
                for q in survey.questions if q.section_id is None
            ],
            "responses": [
                {
                    "id": str(response.id),
                    "submitted_at": response.submitted_at.isoformat(),
                    "respondent_id": response.respondent_id,
                    "answers": [
                        {
                            "question_id": str(qr.question_id),
                            "response_value": qr.response_value,
                            "numeric_value": float(qr.numeric_value) if qr.numeric_value else None
                        }
                        for qr in response.question_responses
                    ]
                }
                for response in survey.responses
            ]
        }

        return export_data

    except ValueError:
        raise HTTPException(status_code=400, detail="ID de encuesta inválido")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al exportar datos: {str(e)}")


@app.post("/upload", response_model=UploadedFile)
async def upload_file(file: UploadFile = File(...), db: Session = Depends(get_db)):
    """Subir archivo (imagen, etc.)"""
    try:
        # Validar tipo de archivo
        allowed_types = ["image/jpeg", "image/png", "image/gif", "image/webp"]
        if file.content_type not in allowed_types:
            raise HTTPException(status_code=400, detail="Tipo de archivo no permitido")

        # Generar nombre único
        file_extension = file.filename.split(".")[-1] if "." in file.filename else ""
        unique_filename = f"{uuid.uuid4()}.{file_extension}"

        # Crear directorio si no existe
        upload_dir = "uploads"
        os.makedirs(upload_dir, exist_ok=True)

        # Guardar archivo
        file_path = os.path.join(upload_dir, unique_filename)
        content = await file.read()

        with open(file_path, "wb") as f:
            f.write(content)

        # Guardar información en BD
        db_file = DBUploadedFile(
            filename=unique_filename,
            original_filename=file.filename,
            file_path=file_path,
            file_size=len(content),
            mime_type=file.content_type,
            uploaded_by=None  # Aquí podrías agregar autenticación
        )

        db.add(db_file)
        db.commit()
        db.refresh(db_file)

        return UploadedFile(
            id=str(db_file.id),
            filename=db_file.filename,
            original_filename=db_file.original_filename,
            file_path=f"/uploads/{db_file.filename}",  # URL pública
            file_size=db_file.file_size,
            mime_type=db_file.mime_type,
            uploaded_by=db_file.uploaded_by,
            created_at=db_file.created_at.isoformat()
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al subir archivo: {str(e)}")


@app.get("/health")
async def health_check():
    return {"status": "healthy", "version": "2.0.0", "features": ["sections", "pdf_generation", "file_upload"]}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)