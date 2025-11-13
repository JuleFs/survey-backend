# ⚙️ Plataforma de encuestas API – Backend (FastAPI)

![Python](https://img.shields.io/badge/python-3.11-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-Framework-green)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Database-blue)
![Status](https://img.shields.io/badge/status-En%20desarrollo-yellow)
![License](https://img.shields.io/badge/license-MIT-lightgrey)

> API REST para la gestión de encuestas académicas.  
> Desarrollada con **FastAPI**, **SQLAlchemy**, **Pydantic**, y **PostgreSQL** (contenedor Docker).

---

## 🧠 Descripción General

El backend expone endpoints para:
- Crear, listar y administrar **encuestas** y **preguntas**.
- Recibir y almacenar **respuestas** de estudiantes.
- Calcular métricas y promedios por encuesta o pregunta.
- Proveer datos a un frontend (React + Next.js).

---

## 🚀 Tecnologías Utilizadas

| Componente | Tecnología |
|-------------|-------------|
| **Framework** | FastAPI |
| **ORM** | SQLAlchemy |
| **Validación** | Pydantic |
| **Base de datos** | PostgreSQL |
| **Servidor** | Uvicorn |
| **Contenedor** | Docker Compose |

---

## 📁 Estructura del Proyecto

```bash
📦 survey-backend/
├── crud_operations.py/ # Operaciones CRUD para bd
├── database.py # Modelos SQLAlchemy y conexión a PostgreSQL
├── invitation_crud/ # Operaciones CRUD en invitaciones de encuestas
├── invitation_routes/ # Router de invitaciones
├── main.py # Punto de entrada principal
├── pdf_generator/ # Configuración de generador de pdf
├── pdf_routes/ # Router de generador de pdf
├── README.md
├── requirements.txt
└── schemas/ # Esquemas Pydantic
```

## ⚙️ Instalación y Ejecución

### 1️⃣ Clonar el repositorio
```bash
git clone https://github.com/UASFIM/btecnologicas-back
cd btecnologicas-back
```

2️⃣ Variables de entorno

Crea un archivo .env en la raíz del proyecto con el siguiente contenido:

```env
DATABASE_URL=postgresql://postgres:password@db:5432/surveydb
ENV=development
```

3️⃣ Ejecutar
```bash
pip install -r requirements.txt
uvicorn main:app --reload
```

FastAPI se iniciará en:
👉 http://localhost:8000

| Método     | Endpoint                         | Descripción                                                                     | Modelo de Respuesta                        |
| ---------- | -------------------------------- | ------------------------------------------------------------------------------- | ------------------------------------------ |
| **GET**    | `/surveys`                       | Obtiene todas las encuestas con sus estadísticas (incluye total de respuestas). | `List[SurveyWithStats]`                    |
| **GET**    | `/surveys/{survey_id}`           | Obtiene una encuesta específica con secciones y preguntas.                      | `Survey`                                   |
| **POST**   | `/surveys`                       | Crea una nueva encuesta con secciones y preguntas.                              | `Survey`                                   |
| **PUT**    | `/surveys/{survey_id}`           | Actualiza una encuesta existente (info general, secciones, preguntas).          | `Survey`                                   |
| **DELETE** | `/surveys/{survey_id}`           | Elimina una encuesta.                                                           | `{ message: string }`                      |
| **POST**   | `/surveys/{survey_id}/responses` | Envía respuestas de un usuario a una encuesta, registrando metadatos.           | `{ message: string, response_id: string }` |
| **GET**    | `/surveys/{survey_id}/stats`     | Devuelve estadísticas de la encuesta por secciones y preguntas.                 | `SurveyStat`                               |
| **GET**    | `/surveys/{survey_id}/export`    | Exporta todos los datos de la encuesta (estructura + respuestas).               | `object`                                   |
| **POST**   | `/upload`                        | Sube un archivo (JPEG, PNG, GIF, WebP) y guarda metadatos.                      | `UploadedFile`                             |
| **GET**    | `/health`                        | Verifica estado del servidor y versión del API.                                 | `{ status, version, features }`            |

Documentación interactiva:
Swagger UI → http://localhost:8000/docs

🧩 Arquitectura

El backend sigue un patrón clean architecture + service layer simplificado:

```nginx
Request → Router → Service → Model → Database → Response
```

Ventajas:
- Desacopla la lógica de negocio.
- Facilita testing y mantenibilidad.
- Permite reusar la capa de servicio en otros endpoints.

🧩 Funcionalidades Pendientes
- Configurar storage de imágenes para generación de pdf.
- Crear tests unitarios y de integración.
- Incluir endpoint de métricas agregadas por encuesta.

🛠️ Reconstrucción de la Base de Datos desde el Esquema (schema.sql)

Este proyecto incluye un archivo schema.sql que contiene únicamente la estructura de la base de datos, sin datos iniciales.
Esto permite que cualquier desarrollador recree la base para desarrollo sin contaminarla con datos locales.

⚙️ 1. Crear la base de datos vacía
Opción A — PostgreSQL instalado en tu máquina
```bash
createdb surveydb
```

Opción B — Dentro de Docker Compose
Si estás usando el contenedor nombre-de-tu-contenedor:
```bash
docker exec -it nombre-de-tu-contenedor psql -U postgres -c "CREATE DATABASE surveydb;"
```

📥 2. Importar el esquema
Opción A — Local (fuera de Docker)
```bash
psql -U postgres -d surveydb -f survey-backend/db/schema.sql
```

Opción B — Con Docker (recomendado)
Si tu contenedor PostgreSQL está corriendo:
```bash
docker exec -i nombre-de-tu-contenedor psql -U postgres -d surveydb < survey-backend/db/schema.sql
```

🎉 3. Verificar que la base quedó lista

Listar las tablas con:
```bash
docker exec -it survey-db psql -U postgres -d surveydb -c "\dt"
```

Deberías ver todas las tablas necesarias del backend sin ningún registro cargado.

💡 Nota importante

El archivo schema.sql no contiene datos, solo CREATE TABLE, índices, relaciones, tipos, etc.

Esto lo hace perfecto para desarrollo y testing local.