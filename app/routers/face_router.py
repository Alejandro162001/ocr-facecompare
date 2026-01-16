from fastapi import APIRouter, HTTPException
import os
import logging
from deepface import DeepFace

router = APIRouter()

UPLOAD_DIR = "temp_uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)
id_photo_path = os.path.join(UPLOAD_DIR, "id_photo.jpg")

logger = logging.getLogger(__name__)


@router.post("/compare-face-front")
async def compare_face_front():
    """
    Compara la foto de ID previamente subida con el frame de 'frente' guardado automáticamente tras los retos de vida.
    """
    if not os.path.exists(id_photo_path):
        raise HTTPException(status_code=400, detail="Primero sube una imagen de ID")
    
    front_photo_path = os.path.join(UPLOAD_DIR, "front_frame.jpg")
    if not os.path.exists(front_photo_path):
        raise HTTPException(status_code=400, detail="Frame frontal no encontrado. Completa primero los retos de vida.")
    
    try:
        # Verificar que ambos archivos sean accesibles
        if not os.access(id_photo_path, os.R_OK):
            raise HTTPException(status_code=500, detail="No se puede leer la imagen de ID")
        if not os.access(front_photo_path, os.R_OK):
            raise HTTPException(status_code=500, detail="No se puede leer el frame frontal")
            
        result = DeepFace.verify(
            img1_path=id_photo_path, 
            img2_path=front_photo_path, 
            model_name='ArcFace', 
            enforce_detection=True
        )
        
        porcentaje = round((1 - result['distance']) * 100, 2)
        es_misma_persona = bool(result['verified'])
        message = "Es la misma persona" if es_misma_persona else "No es la misma persona"
        
        # Limpiar frame frontal después de usar
        try:
            if os.path.exists(front_photo_path):
                os.remove(front_photo_path)
        except OSError as cleanup_error:
            logger.warning(f"No se pudo eliminar frame frontal: {cleanup_error}")
            
        return {
            "similarity_percent": porcentaje,
            "is_same_person": es_misma_persona,
            "message": message
        }
        
    except Exception as e:
        logger.error(f"Error en comparación facial: {str(e)}")
        # Limpiar frame frontal en caso de error
        try:
            if os.path.exists(front_photo_path):
                os.remove(front_photo_path)
        except OSError:
            pass  # Ignorar errores de limpieza
        raise HTTPException(status_code=500, detail=f"Error en reconocimiento facial: {str(e)}")


