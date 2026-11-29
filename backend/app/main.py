
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routes.orders import router as orders_router
from app.routes.cases import router as cases_router

app = FastAPI(
    title="NyayVaani API",
    description="Voice-first multilingual court order explanation assistant",
    version="1.0.0"
)

# Allow React frontend to communicate with FastAPI
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


@app.get("/")
def home():
    return {
        "success": True,
        "message": "Welcome to NyayVaani API"
    }


@app.get("/api/health")
def health_check():
    return {
        "success": True,
        "status": "healthy",
        "application": "NyayVaani"
    }


app.include_router(orders_router)
app.include_router(cases_router)

from app.routes.tts import router as tts_router
app.include_router(tts_router)
