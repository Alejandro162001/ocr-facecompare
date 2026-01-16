
from fastapi import FastAPI


from app.routers.ocr_router import router as ocr_router
from app.routers.face_router import router as face_router
from app.routers.challenge_router import router as challenge_router
from app.routers.verify_challenge_router import router as verify_challenge_router

app = FastAPI()

@app.get("/")
def read_root():
    return {"message": "API de reconocimiento OCR y facial"}

app.include_router(ocr_router)
app.include_router(face_router)
app.include_router(challenge_router)
app.include_router(verify_challenge_router)
