from fastapi import APIRouter, UploadFile, File, HTTPException
import pytesseract
from PIL import Image
import os
import shutil

router = APIRouter()

UPLOAD_DIR = "temp_uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)
id_photo_path = os.path.join(UPLOAD_DIR, "id_photo.jpg")


@router.post("/upload-id")
async def upload_id(file: UploadFile = File(...)):
    temp_path = os.path.join(UPLOAD_DIR, file.filename)
    try:
        with open(temp_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        try:
            image = Image.open(temp_path)
        except Exception:
            os.remove(temp_path)
            raise HTTPException(status_code=400, detail="El archivo subido no es una imagen válida")
        try:
            text = pytesseract.image_to_string(image, lang="spa")
        except Exception:
            os.remove(temp_path)
            raise HTTPException(status_code=500, detail="Error al procesar OCR en la imagen")
        # Guardar la imagen completa de la ID para referencia facial
        image.save(id_photo_path)
        os.remove(temp_path)
        return {"ocr_text": text, "face_saved": True}
    except HTTPException as e:
        raise e
    except Exception as e:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise HTTPException(status_code=500, detail=f"Error inesperado: {str(e)}")
