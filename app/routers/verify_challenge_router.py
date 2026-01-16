import os
import shutil
import numpy as np
import face_recognition
import time
from fastapi import APIRouter, UploadFile, File, HTTPException

router = APIRouter()
UPLOAD_DIR = "temp_uploads"

# Diccionario para guardar sesiones de usuario con contadores
user_sessions = {}
MIN_TIME_BETWEEN_CHALLENGES = 2  # segundos mínimos entre retos
MAX_TIME_BETWEEN_CHALLENGES = 30  # segundos máximos entre retos
MAX_ATTEMPTS_PER_CHALLENGE = 3  # máximo 3 intentos por reto
MAX_SEQUENCE_ATTEMPTS = 3  # máximo 3 secuencias completas
BASE_COOLDOWN = 2  # tiempo base de cooldown en segundos

@router.post("/verify-challenge")
async def verify_challenge(challenge: str = None, session_id: str = "default", file: UploadFile = File(...)):
    current_time = time.time()
    session = get_or_create_session(session_id)
    
    # Verificar si la sesión está bloqueada por demasiados fallos
    if session['sequence_count'] >= MAX_SEQUENCE_ATTEMPTS:
        raise HTTPException(status_code=429, detail="Demasiados intentos fallidos. Espera antes de reintentar.")
    
    # Validación de tiempo entre retos
    if session['last_timestamp'] > 0:
        time_diff = current_time - session['last_timestamp']
        
        # Calcular cooldown basado en intentos previos del reto actual
        attempts = session['challenge_attempts'].get(challenge, 0)
        required_cooldown = BASE_COOLDOWN * (attempts + 1)
        
        if time_diff < required_cooldown:
            raise HTTPException(status_code=429, detail=f"Espera {int(required_cooldown - time_diff)} segundos antes del siguiente intento")
        elif time_diff > MAX_TIME_BETWEEN_CHALLENGES:
            # Reset de secuencia por timeout
            session['challenge_attempts'] = {}
            session['completed_challenges'] = []
            session['sequence_count'] += 1
    
    # Verificar límite de intentos para este reto específico
    attempts = session['challenge_attempts'].get(challenge, 0)
    if attempts >= MAX_ATTEMPTS_PER_CHALLENGE:
        # Reset de secuencia por demasiados fallos en un reto
        session['challenge_attempts'] = {}
        session['completed_challenges'] = []
        session['sequence_count'] += 1
        raise HTTPException(status_code=400, detail="Demasiados intentos fallidos en este reto. Reiniciando secuencia.")
    
    temp_path = os.path.join(UPLOAD_DIR, f"challenge_{challenge}.jpg")
    with open(temp_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    try:
        image = face_recognition.load_image_file(temp_path)
        face_landmarks = face_recognition.face_landmarks(image)
        if not face_landmarks:
            raise HTTPException(status_code=400, detail="No se detectó rostro")
        result = False
        if challenge == "sonreir":
            mouth = face_landmarks[0].get("top_lip", []) + face_landmarks[0].get("bottom_lip", [])
            if mouth:
                left = mouth[0]
                right = mouth[6]
                dist = np.linalg.norm(np.array(left) - np.array(right))
                result = dist > 60
        else:
            left_eye = np.mean(face_landmarks[0]["left_eye"], axis=0)
            right_eye = np.mean(face_landmarks[0]["right_eye"], axis=0)
            nose_tip = np.mean(face_landmarks[0]["nose_tip"], axis=0)
            dx = right_eye[0] - left_eye[0]
            dy = right_eye[1] - left_eye[1]
            if challenge == "girar_derecha":
                result = dx > 20
            elif challenge == "girar_izquierda":
                result = dx < -20
            elif challenge == "girar_arriba":
                result = nose_tip[1] < left_eye[1] and nose_tip[1] < right_eye[1]
            elif challenge == "girar_abajo":
                result = nose_tip[1] > left_eye[1] and nose_tip[1] > right_eye[1]
            elif challenge == "frente":
                # Frente: ojos alineados y nariz centrada
                result = abs(dx) < 10 and abs(dy) < 5
        # Incrementar contador de intentos para este reto
        session['challenge_attempts'][challenge] = attempts + 1
        
        # Si es el reto de 'frente' y fue exitoso, guardar para comparación facial
        if challenge == "frente" and result:
            front_frame_path = os.path.join(UPLOAD_DIR, "front_frame.jpg")
            shutil.copy2(temp_path, front_frame_path)
        
        os.remove(temp_path)
        
        # Actualizar timestamp de la sesión
        session['last_timestamp'] = current_time
        
        if result:
            # Agregar a completados si no está ya
            if challenge not in session['completed_challenges']:
                session['completed_challenges'].append(challenge)
            # Resetear contador de intentos para este reto
            session['challenge_attempts'][challenge] = 0
            return {"success": True, "message": f"Reto '{challenge}' cumplido"}
        else:
            return {"success": False, "message": f"Reto '{challenge}' no cumplido. Intentos restantes: {MAX_ATTEMPTS_PER_CHALLENGE - session['challenge_attempts'][challenge]}"}
    except Exception as e:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise HTTPException(status_code=500, detail=f"Error verificando reto: {str(e)}")

@router.post("/reset-session")
def reset_session(session_id: str = "default"):
    """Reinicia la sesión de un usuario, limpiando todos los contadores"""
    if session_id in user_sessions:
        del user_sessions[session_id]
    return {"success": True, "message": "Sesión reiniciada"}
