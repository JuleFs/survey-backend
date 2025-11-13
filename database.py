from sqlalchemy import create_engine, Column, String, Text, Boolean, Integer, Float, DateTime, ForeignKey, TIMESTAMP, \
    DECIMAL, JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from sqlalchemy.dialects.postgresql import UUID, INET
import uuid
from datetime import datetime
import os
from dotenv import load_dotenv
from typing import Generator

load_dotenv()

# URL de conexión a la base de datos
DATABASE_URL = os.getenv("DATABASE_URL")

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


# Modelos SQLAlchemy que reflejan la estructura de la base de datos
class Survey(Base):
    __tablename__ = "surveys"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title = Column(String(255), nullable=False)
    description = Column(Text)
    instructions = Column(Text)
    header_image_url = Column(Text)
    footer_text = Column(Text)
    pdf_settings = Column(JSON, default={})
    created_at = Column(TIMESTAMP(timezone=True), default=datetime.now)
    updated_at = Column(TIMESTAMP(timezone=True), default=datetime.now)
    is_active = Column(Boolean, default=True)

    # Relaciones
    sections = relationship("SurveySection", back_populates="survey", cascade="all, delete-orphan", order_by="SurveySection.section_order")
    questions = relationship("Question", back_populates="survey", cascade="all, delete-orphan")
    responses = relationship("SurveyResponse", back_populates="survey", cascade="all, delete-orphan")


class Question(Base):
    __tablename__ = "questions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    survey_id = Column(UUID(as_uuid=True), ForeignKey("surveys.id", ondelete="CASCADE"), nullable=False)
    section_id = Column(UUID(as_uuid=True), ForeignKey("survey_sections.id", ondelete="SET NULL"), nullable=True)
    question_image_url = Column(Text, nullable=True)
    help_text = Column(Text, nullable=True)
    question_text = Column(Text, nullable=False)
    question_type = Column(String(20), nullable=False)
    is_required = Column(Boolean, default=True)
    question_order = Column(Integer, nullable=False)
    created_at = Column(TIMESTAMP(timezone=True), default=datetime.now)

    # Relaciones
    survey = relationship("Survey", back_populates="questions")
    section = relationship("SurveySection", back_populates="questions")
    responses = relationship("QuestionResponse", back_populates="question", cascade="all, delete-orphan")


# Modelo para secciones
class SurveySection(Base):
    __tablename__ = "survey_sections"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    survey_id = Column(UUID(as_uuid=True), ForeignKey("surveys.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(255), nullable=False)
    description = Column(Text)
    section_order = Column(Integer, nullable=False)
    created_at = Column(TIMESTAMP(timezone=True), default=datetime.now)

    # Relaciones
    survey = relationship("Survey", back_populates="sections")
    questions = relationship("Question", back_populates="section", cascade="all, delete-orphan")


class UploadedFile(Base):
    __tablename__ = "uploaded_files"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    filename = Column(String(255), nullable=False)
    original_filename = Column(String(255), nullable=False)
    file_path = Column(Text, nullable=False)
    file_size = Column(Integer, nullable=False)
    mime_type = Column(String(100), nullable=False)
    uploaded_by = Column(String(255))
    created_at = Column(TIMESTAMP(timezone=True), default=datetime.now)


class SurveyResponse(Base):
    __tablename__ = "survey_responses"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    survey_id = Column(UUID(as_uuid=True), ForeignKey("surveys.id", ondelete="CASCADE"), nullable=False)
    respondent_id = Column(String(255))
    submitted_at = Column(TIMESTAMP(timezone=True), default=datetime.now)
    ip_address = Column(INET)
    user_agent = Column(Text)

    # Relaciones
    survey = relationship("Survey", back_populates="responses")
    question_responses = relationship("QuestionResponse", back_populates="survey_response",
                                      cascade="all, delete-orphan")


class QuestionResponse(Base):
    __tablename__ = "question_responses"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    survey_response_id = Column(UUID(as_uuid=True), ForeignKey("survey_responses.id", ondelete="CASCADE"),
                                nullable=False)
    question_id = Column(UUID(as_uuid=True), ForeignKey("questions.id", ondelete="CASCADE"), nullable=False)
    response_value = Column(Text, nullable=False)
    numeric_value = Column(DECIMAL(10, 2))
    created_at = Column(TIMESTAMP(timezone=True), default=datetime.now)

    # Relaciones
    survey_response = relationship("SurveyResponse", back_populates="question_responses")
    question = relationship("Question", back_populates="responses")


class SurveyInvitation(Base):
    """Modelo para invitaciones/links compartibles de encuestas"""
    __tablename__ = "survey_invitations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    survey_id = Column(UUID(as_uuid=True), ForeignKey("surveys.id", ondelete="CASCADE"), nullable=False)
    token = Column(String(255), unique=True, nullable=False, index=True)
    expires_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    is_active = Column(Boolean, default=True)

    # Relación
    survey = relationship("Survey", backref="invitations")

    def is_expired(self) -> bool:
        """Verifica si la invitación ha expirado"""
        return datetime.utcnow() > self.expires_at

    def __repr__(self):
        return f"<SurveyInvitation {self.token}>"


class SurveyRespondent(Base):
    """Modelo para rastrear respondientes y evitar duplicados"""
    __tablename__ = "survey_respondents"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    survey_id = Column(UUID(as_uuid=True), ForeignKey("surveys.id", ondelete="CASCADE"), nullable=False)
    respondent_identifier = Column(String(255), nullable=False)  # Hash del browser/dispositivo
    has_responded = Column(Boolean, default=False)
    responded_at = Column(DateTime, nullable=True)
    invitation_token = Column(String(255), ForeignKey("survey_invitations.token"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relación
    survey = relationship("Survey", backref="respondents")
    invitation = relationship("SurveyInvitation", backref="respondents")

    def __repr__(self):
        return f"<SurveyRespondent {self.survey_id}>"


# Función para obtener una sesión de base de datos
def get_db() -> Generator:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
