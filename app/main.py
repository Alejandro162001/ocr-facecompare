
from fastapi import FastAPI

from app.routers.ocr_router import router as ocr_router
from app.routers.face_router import router as face_router

app = FastAPI()

@app.get("/")
def read_root():
    return {"message": "API de reconocimiento OCR y facial"}

app.include_router(ocr_router)
app.include_router(face_router)
