from fastapi import APIRouter, UploadFile, File, HTTPException
import os
import shutil
from PIL import Image
from deepface import DeepFace

router = APIRouter()

UPLOAD_DIR = "temp_uploads"
id_photo_path = os.path.join(UPLOAD_DIR, "id_photo.jpg")


@router.post("/compare-face")
async def compare_face(file: UploadFile = File(...)):
    if not os.path.exists(id_photo_path):
        raise HTTPException(status_code=400, detail="Primero sube una imagen de ID")
    user_photo_path = os.path.join(UPLOAD_DIR, "user_photo.jpg")
    with open(user_photo_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    try:
        result = DeepFace.verify(img1_path=id_photo_path, img2_path=user_photo_path, model_name='ArcFace', enforce_detection=True)
        porcentaje = round((1 - result['distance']) * 100, 2)
        es_misma_persona = bool(result['verified'])
        message = "Es la misma persona" if es_misma_persona else "No es la misma persona"
    except Exception as e:
        os.remove(user_photo_path)
        raise HTTPException(status_code=500, detail=f"Error en reconocimiento facial: {str(e)}")
    os.remove(user_photo_path)
    return {
        "similarity_percent": porcentaje,
        "is_same_person": es_misma_persona,
        "message": message
    }
