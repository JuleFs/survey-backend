from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, letter, legal
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm, cm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image, PageBreak
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_JUSTIFY
from io import BytesIO
from datetime import datetime
import base64
from typing import Optional, Dict, List, Any


class SurveyPDFGenerator:
    def __init__(self, survey: Dict[str, Any], pdf_settings: Optional[Dict[str, Any]] = None):
        self.survey = survey
        self.pdf_settings = pdf_settings or {}
        self.page_size = self._get_page_size()
        self.styles = getSampleStyleSheet()
        self._create_custom_styles()

    def _get_page_size(self):
        """Obtener el tamaño de página según configuración"""
        size_map = {
            "A4": A4,
            "Letter": letter,
            "Legal": legal,
        }
        page_size = size_map.get(self.pdf_settings.get("page_size", "A4"), A4)

        # Si es horizontal, intercambiar dimensiones
        if self.pdf_settings.get("orientation") == "landscape":
            return page_size[1], page_size[0]
        return page_size

    def _create_custom_styles(self):
        """Crear estilos personalizados para el PDF"""
        # Estilo para títulos de sección
        self.styles.add(ParagraphStyle(
            name='SectionTitle',
            parent=self.styles['Heading2'],
            fontSize=16,
            textColor=colors.HexColor(self.survey.get("theme_color", "#000000")),
            spaceAfter=12,
            spaceBefore=12,
            fontName='Helvetica-Bold',
        ))

        # Estilo para preguntas
        self.styles.add(ParagraphStyle(
            name='QuestionText',
            parent=self.styles['Normal'],
            fontSize=11,
            spaceAfter=6,
            fontName='Helvetica-bold',
        ))

        # Estilo para instrucciones
        self.styles.add(ParagraphStyle(
            name='Instructions',
            parent=self.styles['Normal'],
            fontSize=10,
            textColor=colors.HexColor("#000000"),
            spaceAfter=12,
            fontName='Helvetica',
        ))

    def generate(self) -> BytesIO:
        """Generar el PDF y retornar como BytesIO"""
        buffer = BytesIO()

        # Obtener márgenes
        margins = self.pdf_settings.get("margins", {})
        top_margin = margins.get("top", 20) * mm
        bottom_margin = margins.get("bottom", 20) * mm
        left_margin = margins.get("left", 15) * mm
        right_margin = margins.get("right", 15) * mm

        # Crear documento
        doc = SimpleDocTemplate(
            buffer,
            pagesize=self.page_size,
            topMargin=top_margin,
            bottomMargin=bottom_margin,
            leftMargin=left_margin,
            rightMargin=right_margin,
        )

        # Construir contenido
        story = []
        story.extend(self._build_header())
        story.extend(self._build_title_and_description())
        story.extend(self._build_instructions())
        story.extend(self._build_questions())
        story.extend(self._build_footer())

        # Generar PDF
        doc.build(story)
        buffer.seek(0)
        return buffer

    def _build_header(self) -> List:
        """Construir sección de cabecera"""
        elements = []

        if self.pdf_settings.get("include_header") and self.survey.get("header_image_url"):
            try:
                # Si es una URL local (blob), usar directamente
                image_url = self.survey.get("header_image_url")
                img = Image(image_url, width=150 * mm, height=40 * mm)
                elements.append(img)
                elements.append(Spacer(1, 0.5 * cm))
            except Exception as e:
                print(f"Error al cargar imagen de cabecera: {e}")

        return elements

    def _build_title_and_description(self) -> List:
        """Construir sección de título y descripción"""
        elements = []

        # Título
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=self.styles['Heading1'],
            fontSize=20,
            textColor=colors.HexColor(self.survey.get("theme_color", "#000000")),
            alignment=TA_CENTER,
            spaceAfter=6,
            fontName='Helvetica-Bold',
        )
        elements.append(Paragraph(self.survey.get("title", "Encuesta"), title_style))

        # Descripción
        if self.survey.get("description"):
            desc_style = ParagraphStyle(
                'Description',
                parent=self.styles['Normal'],
                fontSize=11,
                alignment=TA_CENTER,
                spaceAfter=12,
                textColor=colors.HexColor("#000000"),
            )
            elements.append(Paragraph(self.survey.get("description", ""), desc_style))

        elements.append(Spacer(1, 0.3 * cm))
        return elements

    def _build_instructions(self) -> List:
        """Construir sección de instrucciones"""
        elements = []

        if self.survey.get("instructions"):
            elements.append(Paragraph("<b>Instrucciones:</b>", self.styles['Instructions']))
            instructions_text = self.survey.get("instructions", "").replace("\n", "<br/>")
            elements.append(Paragraph(instructions_text, self.styles['Instructions']))
            elements.append(Spacer(1, 0.3 * cm))

        return elements

    def _build_questions(self) -> List:
        """Construir sección de preguntas"""
        elements = []
        question_counter = 1

        # Procesar secciones
        sections = self.survey.get("sections", [])
        for section in sections:
            if self.pdf_settings.get("show_section_breaks"):
                elements.append(Spacer(1, 0.2 * cm))
                # Separador visual
                elements.append(Table([[""]], colWidths=[self.page_size[0] - 60 * mm]))
                elements.append(Spacer(1, 0.2 * cm))

            # Título de sección
            if self.pdf_settings.get("section_numbering"):
                section_title = f"{len([s for s in sections[:sections.index(section) + 1]])}. {section.get('title', '')}"
            else:
                section_title = section.get("title", "")

            elements.append(Paragraph(section_title, self.styles['SectionTitle']))

            # Descripción de sección
            if section.get("description"):
                elements.append(Paragraph(section.get("description"), self.styles['Instructions']))

            # Preguntas de la sección
            for question in section.get("questions", []):
                elements.extend(self._build_question(question, question_counter))
                question_counter += 1
                elements.append(Spacer(1, 0.2 * cm))

        # Preguntas sin sección
        questions_without_section = self.survey.get("questions", [])
        if questions_without_section:
            if self.pdf_settings.get("show_section_breaks") and sections:
                elements.append(Spacer(1, 0.3 * cm))

            for question in questions_without_section:
                elements.extend(self._build_question(question, question_counter))
                question_counter += 1
                elements.append(Spacer(1, 0.2 * cm))

        return elements

    def _build_question(self, question: Dict[str, Any], counter: int) -> List:
        """Construir una pregunta individual"""
        elements = []

        # Número de pregunta
        question_label = f"{counter}. " if self.survey.get("show_question_numbers") else ""

        # Asterisco de requerida
        asterisk = " <font color=red>*</font>" if question.get("is_required") and self.survey.get(
            "show_required_asterisk") else ""

        question_text = f"{question_label}{question.get('question_text', '')}{asterisk}"
        elements.append(Paragraph(question_text, self.styles['QuestionText']))

        # Texto de ayuda
        if question.get("help_text"):
            help_style = ParagraphStyle(
                'HelpText',
                parent=self.styles['Normal'],
                fontSize=9,
                textColor=colors.HexColor("#999999"),
                spaceAfter=6,
                fontName='Helvetica-Oblique',
            )
            elements.append(Paragraph(f"<i>{question.get('help_text')}</i>", help_style))

        # Imagen de pregunta
        if question.get("question_image_url"):
            try:
                img = Image(question.get("question_image_url"), width=100 * mm, height=60 * mm)
                elements.append(img)
                elements.append(Spacer(1, 0.1 * cm))
            except Exception as e:
                print(f"Error al cargar imagen de pregunta: {e}")

        # Área de respuesta según tipo
        question_type = question.get("question_type", "likert")

        if question_type == "likert":
            elements.extend(self._build_likert_response())
        elif question_type == "yesno":
            elements.extend(self._build_yesno_response())
        elif question_type == "numeric":
            elements.extend(self._build_numeric_response())

        return elements

    def _build_likert_response(self) -> List:
        """Construir área de respuesta tipo Likert con diseño mejorado"""
        elements = []

        # Opciones de Likert en orden inverso (5 a 1)
        likert_options = [
            {"value": 5, "label": "Totalmente de\nacuerdo"},
            {"value": 4, "label": "De acuerdo"},
            {"value": 3, "label": "Ni en acuerdo ni\nen desacuerdo"},
            {"value": 2, "label": "En desacuerdo"},
            {"value": 1, "label": "Totalmente en\ndesacuerdo"}
        ]

        # Crear fila con los números en cuadros redondeados
        numbers_row = []
        for option in likert_options:
            # Crear celda con número en cuadro redondeado
            numbers_row.append(f"{option['value']}")

        # Crear fila con las etiquetas descriptivas
        labels_row = []
        for option in likert_options:
            labels_row.append(f"{option['label']}")

        # Tabla de números con bordes redondeados
        data_numbers = [numbers_row]
        table_numbers = Table(data_numbers, colWidths=[35*mm]*5)
        table_numbers.setStyle(TableStyle([
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 12),
            ('BORDER', (0, 0), (-1, -1), 1.5, colors.HexColor("#000000")),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('LEFTPADDING', (0, 0), (-1, -1), 4),
            ('RIGHTPADDING', (0, 0), (-1, -1), 4),
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor("#FAFAFA")),
            ('ROWBACKGROUNDS', (0, 0), (-1, -1), [colors.HexColor("#FFFFFF"), colors.HexColor("#FAFAFA")]),
        ]))

        elements.append(table_numbers)
        elements.append(Spacer(1, 0.15*mm))

        # Tabla de etiquetas
        data_labels = [labels_row]
        table_labels = Table(data_labels, colWidths=[35*mm]*5)
        table_labels.setStyle(TableStyle([
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
            ('TOPPADDING', (0, 0), (-1, -1), 2),
            ('LEFTPADDING', (0, 0), (-1, -1), 2),
            ('RIGHTPADDING', (0, 0), (-1, -1), 2),
        ]))

        elements.append(table_labels)

        return elements

    def _build_yesno_response(self) -> List:
        """Construir área de respuesta Sí/No"""
        elements = []

        data = [["☐ Sí", "☐ No"]]

        table = Table(data, colWidths=[30 * mm, 30 * mm])
        table.setStyle(TableStyle([
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
            ('TOPPADDING', (0, 0), (-1, -1), 4),
        ]))

        elements.append(table)
        return elements

    def _build_numeric_response(self) -> List:
        """Construir área de respuesta numérica"""
        elements = []

        # Escala del 0 al 10
        scale_data = [[str(i) for i in range(11)]]

        scale_table = Table(scale_data, colWidths=[8 * mm] * 11)
        scale_table.setStyle(TableStyle([
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
            ('TOPPADDING', (0, 0), (-1, -1), 2),
            ('BORDER', (0, 0), (-1, -1), 0.5, colors.grey),
        ]))

        elements.append(scale_table)

        # Línea de respuesta
        response_line = "Marcar su respuesta: __________"
        elements.append(Paragraph(f"<font size=9>{response_line}</font>", self.styles['Normal']))

        return elements

    def _build_footer(self) -> List:
        """Construir sección de pie de página"""
        elements = []

        if self.pdf_settings.get("include_footer"):
            elements.append(Spacer(1, 0.5 * cm))

            if self.survey.get("footer_text"):
                footer_style = ParagraphStyle(
                    'Footer',
                    parent=self.styles['Normal'],
                    fontSize=9,
                    textColor=colors.HexColor("#999999"),
                    alignment=TA_CENTER,
                )
                elements.append(Paragraph(self.survey.get("footer_text"), footer_style))

            # Fecha de generación
            date_text = f"Generado: {datetime.now().strftime('%d/%m/%Y %H:%M')}"
            elements.append(Paragraph(f"<font size=8 color=#cccccc>{date_text}</font>", self.styles['Normal']))

        return elements
