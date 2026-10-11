from pathlib import Path
import sys

import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, field_validator


# ============================================================
# PATH SETUP
# ============================================================

BASE_DIR = Path(__file__).resolve().parents[1]

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))


# ============================================================
# FASTAPI APP
# ============================================================

app = FastAPI(
    title="Yojana Mitra API",
    description=(
        "Personalized government scheme assistant "
        "powered by Gemini and RAG"
    ),
    version="1.0",
)


# ============================================================
# CORS
# ============================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================
# MASTER SCHEME DATASET
# ============================================================

CSV_PATH = BASE_DIR / "data" / "csv" / "yojana_mitra_master.csv"

if not CSV_PATH.exists():
    raise FileNotFoundError(
        f"Scheme dataset not found: {CSV_PATH}"
    )

schemes_df = pd.read_csv(CSV_PATH)


# ============================================================
# SUPPORTED RESPONSE LANGUAGES
# ============================================================

SUPPORTED_LANGUAGES = {
    "English",
    "Hindi",
    "Telugu",
    "Tamil",
    "Kannada",
    "Malayalam",
    "Marathi",
    "Gujarati",
    "Bengali",
    "Odia",
}


# ============================================================
# REQUEST MODELS
# ============================================================

class Profile(BaseModel):
    age: int
    state: str
    occupation: str
    income: float
    gender: str
    social_category: str

    # Optional fields for more specific recommendations.
    education_level: str | None = None
    course: str | None = None
    disability: str | None = None
    nationality: str | None = None


class AskRequest(BaseModel):
    profile: Profile
    question: str
    language: str = "English"

    @field_validator("question")
    @classmethod
    def validate_question(cls, value):
        value = value.strip()

        if not value:
            raise ValueError("Question cannot be empty.")

        return value

    @field_validator("language")
    @classmethod
    def validate_language(cls, value):
        value = value.strip()

        if value not in SUPPORTED_LANGUAGES:
            raise ValueError(
                "Unsupported language. Choose one of: "
                + ", ".join(sorted(SUPPORTED_LANGUAGES))
            )

        return value


# ============================================================
# API HOME
# ============================================================

@app.get("/api")
def api_home():
    return {
        "message": "Yojana Mitra API is running",
        "assistant": "Gemini and RAG",
    }


# ============================================================
# GET GOVERNMENT SCHEMES
# ============================================================

@app.get("/api/schemes")
def get_schemes(state: str | None = None):

    if state:
        state_schemes = schemes_df[
            schemes_df["state"]
            .fillna("")
            .astype(str)
            .str.contains(
                state,
                case=False,
                na=False,
                regex=False,
            )
        ]
    else:
        state_schemes = schemes_df

    schemes = (
        state_schemes
        .head(50)
        .fillna("")
        .to_dict(orient="records")
    )

    return {
        "state": state,
        "count": len(state_schemes),
        "schemes": schemes,
    }


# ============================================================
# GET A SINGLE SCHEME
# ============================================================

@app.get("/api/schemes/{scheme_id}")
def get_scheme_by_id(scheme_id: str):

    scheme = schemes_df[
        schemes_df["scheme_id"].astype(str) == str(scheme_id)
    ]

    if scheme.empty:
        raise HTTPException(
            status_code=404,
            detail="Scheme not found",
        )

    return scheme.iloc[0].fillna("").to_dict()


# ============================================================
# ASK YOJANA MITRA — GEMINI / RAG
# ============================================================

@app.post("/api/ask")
def ask_yojana_mitra(request: AskRequest):

    profile = request.profile.model_dump()

    try:
        from backend.rag.rag_pipeline import generate_answer

        answer = generate_answer(
            user_profile=profile,
            question=request.question,
            language=request.language,
            top_k=3,
        )

        return {
            "question": request.question,
            "language": request.language,
            "answer": answer,
        }

    except Exception as e:
        import traceback

        print("\n========== YOJANA MITRA RAG ERROR ==========")
        print(repr(e))
        traceback.print_exc()
        print("============================================\n")

        raise HTTPException(
            status_code=500,
            detail=(
                "Yojana Mitra could not generate an answer. "
                "Please check the backend logs."
            ),
        ) from e


# ============================================================
# SERVE REACT FRONTEND
# ============================================================

FRONTEND_DIST = BASE_DIR / "frontend" / "dist"

if FRONTEND_DIST.exists():

    assets_path = FRONTEND_DIST / "assets"

    if assets_path.exists():
        from fastapi.staticfiles import StaticFiles

        app.mount(
            "/assets",
            StaticFiles(directory=str(assets_path)),
            name="assets",
        )


# ============================================================
# FRONTEND FALLBACK
# ============================================================

@app.get("/{full_path:path}")
def serve_frontend(full_path: str):

    requested_file = FRONTEND_DIST / full_path

    if requested_file.exists() and requested_file.is_file():
        return FileResponse(requested_file)

    index_file = FRONTEND_DIST / "index.html"

    if index_file.exists():
        return FileResponse(index_file)

    return {
        "message": "Yojana Mitra API is running"
    }