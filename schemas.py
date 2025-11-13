from pydantic import BaseModel, UUID4, Field, field_validator, ConfigDict
from typing import List, Optional, Union, Dict, Any
from datetime import datetime
import uuid


# Esquemas Pydantic para validación de datos y respuestas API
class SectionBase(BaseModel):
    title: str
    description: Optional[str] = None
    section_order: int


class SectionCreate(SectionBase):
    pass


class SectionUpdate(SectionBase):
    title: Optional[str] = None
    description: Optional[str] = None
    section_order: Optional[int] = None


class Section(SectionBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID4
    survey_id: UUID4
    created_at: datetime


class QuestionBase(BaseModel):
    question_text: str
    question_type: str
    question_image_url: Optional[str] = None
    help_text: Optional[str] = None
    is_required: bool = True
    question_order: int
    section_id: Optional[str] = None


class PDFSettings(BaseModel):
    page_size: str = "A4"
    orientation: str = "portrait"
    margins: Dict[str, int] = {"top": 20, "bottom": 20, "left": 15, "right": 15}
    include_header: bool = True
    include_footer: bool = True
    watermark: Optional[str] = None


class QuestionCreate(QuestionBase):
    pass


class QuestionUpdate(QuestionBase):
    question_text: Optional[str] = None
    question_type: Optional[str] = None
    is_required: Optional[bool] = None
    question_order: Optional[int] = None
    section_id: Optional[str] = None


class Question(QuestionBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID4
    survey_id: UUID4
    created_at: datetime


class SectionWithQuestions(Section):
    questions: List[Question] = []


class SurveyBase(BaseModel):
    title: str
    description: Optional[str] = None
    instructions: Optional[str] = None
    header_image_url: Optional[str] = None
    footer_text: Optional[str] = None
    pdf_settings: Optional[PDFSettings] = None
    is_active: bool = True


class SurveyCreate(SurveyBase):
    sections: List[SectionCreate] = []
    questions: List[QuestionCreate] = []


class SurveyUpdate(SurveyBase):
    title: Optional[str] = None
    description: Optional[str] = None
    instructions: Optional[str] = None
    header_image_url: Optional[str] = None
    footer_text: Optional[str] = None
    pdf_settings: Optional[PDFSettings] = None
    is_active: Optional[bool] = None
    sections: Optional[List[Union[SectionCreate, SectionUpdate]]] = None
    questions: Optional[List[Union[QuestionCreate, QuestionUpdate]]] = None


class Survey(SurveyBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID4
    created_at: datetime
    updated_at: datetime
    sections: List[SectionWithQuestions] = []
    questions: List[Question] = []


class SurveyWithStats(Survey):
    model_config = ConfigDict(from_attributes=True)

    total_responses: int = 0


class UploadedFile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID4
    filename: str
    original_filename: str
    file_path: str
    file_size: int
    mime_type: str
    uploaded_by: Optional[str] = None
    created_at: datetime


class QuestionResponseCreate(BaseModel):
    question_id: UUID4
    response_value: str

    @field_validator('response_value')
    @classmethod
    def validate_response_value(cls, v: str) -> str:
        # Aquí podrías agregar validaciones específicas según el tipo de pregunta
        return v


class SurveyResponseCreate(BaseModel):
    survey_id: UUID4
    respondent_id: Optional[str] = None
    responses: List[QuestionResponseCreate]


class QuestionResponseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    question_id: UUID4
    response_value: str
    numeric_value: Optional[float] = None


class SurveyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID4
    survey_id: UUID4
    respondent_id: Optional[str] = None
    submitted_at: datetime
    question_responses: List[QuestionResponseOut] = []


class ResponseDistribution(BaseModel):
    response_value: str
    count: int
    percentage: float


class QuestionStat(BaseModel):
    question_id: UUID4
    question_text: str
    question_type: str
    total_responses: int
    average_value: Optional[float] = None
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    distribution: Dict[str, int] = {}


class SectionStat(BaseModel):
    section_id: str
    section_title: str
    questions: List[QuestionStat] = []


class SurveyStat(BaseModel):
    survey_id: UUID4
    title: str
    total_responses: int
    sections: List[SectionStat] = []
    questions: List[QuestionStat] = []


