from app.municipios import MUNICIPIOS
from deepface import DeepFace
import logging
from fastapi import APIRouter, UploadFile, File, HTTPException
import pytesseract
import easyocr
from PIL import Image
import os
import shutil
import re
import cv2
import numpy as np
from sqlmodel import Session, select
from app.db import engine
from app.models import usuarios
import base64
from datetime import datetime, timedelta
from pydantic import BaseModel

router = APIRouter(tags=["ocr"])

# Almacenamiento temporal de datos del OCR
ocr_data_cache = {}

import os
UPLOAD_DIR = os.getenv("UPLOAD_DIR", "temp_uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)
id_photo_path = os.path.join(UPLOAD_DIR, "id_photo.jpg")
id_face_path = os.path.join(UPLOAD_DIR, "id_face_extracted.jpg")
front_photo_path = os.path.join(UPLOAD_DIR, "front_frame.jpg")
front_face_path = os.path.join(UPLOAD_DIR, "front_face_extracted.jpg")
logger = logging.getLogger(__name__)

# EasyOCR con lazy loading
_easyocr_reader = None

def get_easyocr():
    """Inicializa EasyOCR solo cuando se necesita"""
    global _easyocr_reader
    if _easyocr_reader is None:
        logger.info("Inicializando EasyOCR...")
        _easyocr_reader = easyocr.Reader(['es', 'en'], gpu=False)
    return _easyocr_reader


def preprocess_id_for_ocr(image_path):
    """Preprocesamiento optimizado con filtro de canal rojo para IDs hondureñas"""
    img = cv2.imread(image_path)
    
    # FILTRO DE CONTRASTE: Usar exclusivamente el canal rojo (cv2.split(img)[2])
    # Esto elimina el ruido amarillo del fondo del carnet y mejora la claridad del texto
    b, g, r = cv2.split(img)
    gray = r  # Canal rojo proporciona mejor contraste para IDs hondureñas
    
    logger.info(f"Filtro de canal rojo aplicado - Shape: {gray.shape}")
    
    # Redimensionar para mejorar precisión (Tesseract funciona mejor con imágenes grandes)
    height, width = gray.shape
    if width < 2000:
        scale = 2000 / width
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        logger.info(f"Imagen redimensionada - Escala: {scale:.2f}x")
    
    # Aplicar desenfoque gaussiano para reducir ruido
    denoised = cv2.GaussianBlur(gray, (3, 3), 0)
    
    # Umbral adaptativo para mejorar contraste
    thresh = cv2.adaptiveThreshold(
        denoised, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 11, 2
    )
    
    # Dilatación y erosión para mejorar caracteres
    kernel = np.ones((1, 1), np.uint8)
    processed = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel)
    
    logger.info(f"Preprocesamiento completado - Salida: {processed.shape}")
    return processed


def extract_text_from_id(image_path):
    """Extracción simple de texto OCR usando pytesseract"""
    try:
        image = Image.open(image_path)
        text = pytesseract.image_to_string(image, lang="spa")
        logger.info(f"OCR completado - Texto: {len(text)} caracteres")
        return text
    except Exception as e:
        logger.error(f"Error en OCR: {str(e)}")
        raise


def extract_id_fields_with_easyocr(image_path):
    """Extrae nombre, apellido y lugar de nacimiento usando EasyOCR para mejor precisión"""
    try:
        reader = get_easyocr()
        results = reader.readtext(image_path)
        
        name = None
        lastname = None
        born_place = None
        
        for i, (bbox, text, conf) in enumerate(results):
            text_upper = text.upper()
            
            # Buscar etiqueta NOMBRE / FORENAME
            if "NOMBRE" in text_upper and ("FORENAME" in text_upper or "FOREMAME" in text_upper):
                # El siguiente resultado debería ser el nombre
                if i + 1 < len(results):
                    name = results[i + 1][1]
                    logger.info(f"Nombre extraído con EasyOCR: {name}")
            
            # Buscar etiqueta APELLIDO / SURNAME
            if "APELLIDO" in text_upper and ("SURNAME" in text_upper or "SURMAME" in text_upper):
                # El siguiente resultado debería ser el apellido
                if i + 1 < len(results):
                    lastname = results[i + 1][1]
                    logger.info(f"Apellido extraído con EasyOCR: {lastname}")
            
            # Buscar etiqueta LUGAR DE NACIMIENTO / PLACE OF BIRTH
            if ("LUGAR" in text_upper and "NACIMIENTO" in text_upper) or "PLACE" in text_upper and "BIRTH" in text_upper:
                # El siguiente resultado debería ser el lugar de nacimiento
                if i + 1 < len(results):
                    born_place = results[i + 1][1]
                    logger.info(f"Lugar de nacimiento extraído con EasyOCR: {born_place}")
        
        # Limpiar espacios en blanco extra
        if name:
            name = name.strip()
        if lastname:
            lastname = lastname.strip()
        if born_place:
            born_place = born_place.strip()
        
        return name, lastname, born_place
    except Exception as e:
        logger.error(f"Error en extracción de campos con EasyOCR: {str(e)}")
        return None, None, None


def extract_face_with_retinaface(image_path, output_path, is_id_photo=False):
    """Extrae el rostro usando RetinaFace de DeepFace con fallback a otros detectores"""
    try:
        img = cv2.imread(image_path)
        if img is None:
            logger.error(f"No se pudo leer la imagen: {image_path}")
            return False
        
        # Si es foto de ID, recortar región izquierda donde suele estar la foto
        if is_id_photo:
            height, width = img.shape[:2]
            roi_width = int(width * 0.35)
            img = img[:, :roi_width]
        
        face_objs = None
        detector_used = None
        
        # Intentar con múltiples detectores en orden de mejor a peor
        detectors = ['retinaface', 'opencv', 'ssd', 'mtcnn']
        
        for detector in detectors:
            try:
                logger.info(f"Intentando extraer rostro con {detector}...")
                face_objs = DeepFace.extract_faces(
                    img_path=img if is_id_photo else image_path,
                    detector_backend=detector,
                    enforce_detection=False,
                    align=True
                )
                
                if face_objs and len(face_objs) > 0:
                    detector_used = detector
                    logger.info(f"Rostro detectado con {detector}")
                    break
            except Exception as e:
                logger.warning(f"Detector {detector} falló: {str(e)}")
                continue
        
        if face_objs and len(face_objs) > 0:
            # Tomar el rostro más grande
            largest_face = max(face_objs, key=lambda x: x['facial_area']['w'] * x['facial_area']['h'])
            face_img = largest_face['face']
            
            # Convertir de [0,1] a [0,255] si es necesario
            if face_img.max() <= 1.0:
                face_img = (face_img * 255).astype(np.uint8)
            
            # Convertir RGB a BGR para OpenCV
            face_img = cv2.cvtColor(face_img, cv2.COLOR_RGB2BGR)
            
            # Redimensionar a tamaño estándar
            face_img = cv2.resize(face_img, (224, 224), interpolation=cv2.INTER_LANCZOS4)
            
            # Convertir a blanco y negro
            face_img = cv2.cvtColor(face_img, cv2.COLOR_BGR2GRAY)
            
            # Mejorar contraste con CLAHE
            clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
            face_img = clahe.apply(face_img)
            
            # Reducir ruido manteniendo bordes
            face_img = cv2.bilateralFilter(face_img, 5, 50, 50)
            
            # Guardar
            cv2.imwrite(output_path, face_img)
            logger.info(f"Rostro extraído y procesado exitosamente con {detector_used}: {output_path}")
            return True
        else:
            logger.warning("No se detectó rostro con ningún detector")
            return False
            
    except Exception as e:
        logger.error(f"Error al extraer rostro: {str(e)}")
        return False


@router.post("/upload-id")
async def upload_id(file: UploadFile = File(...), front_photo: UploadFile = File(None)):
    temp_path = os.path.join(UPLOAD_DIR, file.filename)
    front_temp_path = None
    try:
        # Guardar la foto de la ID
        with open(temp_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        try:
            image = Image.open(temp_path)
        except Exception:
            os.remove(temp_path)
            raise HTTPException(status_code=400, detail="El archivo subido no es una imagen válida")
        try:
            # Usar OCR simple con pytesseract
            text = extract_text_from_id(temp_path)
            logger.info(f"Texto final extraído: {len(text)} caracteres")
        except Exception as e:
            logger.error(f"Error al procesar OCR: {str(e)}")
            os.remove(temp_path)
            raise HTTPException(status_code=500, detail="Error al procesar OCR en la imagen")
        # Guardar la imagen completa de la ID para referencia facial
        image.save(id_photo_path)
        os.remove(temp_path)

        # Si se subió una foto frontal, guardarla
        if front_photo is not None:
            front_temp_path = os.path.join(UPLOAD_DIR, front_photo.filename)
            with open(front_temp_path, "wb") as buffer:
                shutil.copyfileobj(front_photo.file, buffer)
            # Convertir la foto frontal a escala de grises usando OpenCV
            try:
                front_img_bgr = cv2.imread(front_temp_path)
                if front_img_bgr is not None:
                    # Convertir a escala de grises
                    front_img_gray = cv2.cvtColor(front_img_bgr, cv2.COLOR_BGR2GRAY)
                    # Guardar en escala de grises
                    cv2.imwrite(front_photo_path, front_img_gray)
                    logger.info(f"Foto frontal convertida a escala de grises: {front_photo_path}")
                else:
                    logger.error("No se pudo leer la foto frontal")
                    # Fallback: intentar con PIL
                    front_img = Image.open(front_temp_path).convert("L")
                    front_img.save(front_photo_path)
            except Exception as e:
                logger.error(f"Error al convertir foto frontal a escala de grises: {str(e)}")
                try:
                    # Fallback: intentar con PIL
                    front_img = Image.open(front_temp_path).convert("L")
                    front_img.save(front_photo_path)
                except:
                    shutil.copy(front_temp_path, front_photo_path)
            os.remove(front_temp_path)
        
        # Extraer información importante del OCR
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        
        # EXTRACCIÓN DE NOMBRE, APELLIDO Y LUGAR DE NACIMIENTO CON EASYOCR (mejor precisión)
        name, lastname, born_place = extract_id_fields_with_easyocr(id_photo_path)
        
        # Si no se encontró con EasyOCR, buscar en el texto pytesseract como fallback
        if not name:
            for i, line in enumerate(lines):
                line_upper = line.upper().replace("  ", " ")
                if "NOMBRE" in line_upper and ("FORENAME" in line_upper or "FOREMAME" in line_upper):
                    if i + 1 < len(lines):
                        name = lines[i + 1]
                    break
        
        if not lastname:
            for i, line in enumerate(lines):
                line_upper = line.upper().replace("  ", " ")
                if ("APELLIDO" in line_upper or "APELUDO" in line_upper) and ("SURNAME" in line_upper or "SURMAME" in line_upper):
                    if i + 1 < len(lines):
                        lastname = lines[i + 1]
                    break
        
        # Limpiar el apellido de caracteres especiales al inicio
        if lastname:
            lastname = re.sub(r'^[_\-\s]+', '', lastname).strip()
        
        # EXTRACCIÓN DE FECHA DE NACIMIENTO
        birthdate = None
        # Buscar la fecha de nacimiento después de "FECHA DE NACIMIENTO / DATE OF BIRTH"
        for i, line in enumerate(lines):
            line_upper = line.upper().replace("  ", " ")
            if ("FECHA" in line_upper or "FECHA" in line_upper) and ("NACIMIENTO" in line_upper or "NACIMALNTO" in line_upper):
                # La siguiente línea contiene la fecha de nacimiento
                if i + 1 < len(lines):
                    # Extraer solo la fecha (formato DD-MM-YYYY)
                    next_line = lines[i + 1]
                    # Buscar patrón de fecha DD-MM-YYYY o DD.MM.YYYY
                    fecha_match = re.search(r'\d{2}[-./]\d{2}[-./]\d{4}', next_line)
                    if fecha_match:
                        birthdate = fecha_match.group()
                break
        
        # Si no se encontró con la etiqueta, buscar directamente un patrón de fecha en todo el texto
        if not birthdate:
            for line in lines:
                fecha_match = re.search(r'\b\d{2}[-./]\d{2}[-./]\d{4}\b', line)
                if fecha_match:
                    birthdate = fecha_match.group()
                    break
        
        # Buscar la nacionalidad después de "NACIONALIDAD / NATIONALITY"
        nationality = None
        for i, line in enumerate(lines):
            line_upper = line.upper().replace("  ", " ")
            if "NACIONALIDAD" in line_upper or "NATIONALITY" in line_upper:
                # La siguiente línea contiene la nacionalidad
                if i + 1 < len(lines):
                    next_line = lines[i + 1]
                    # Extraer código de país (3 letras mayúsculas)
                    country_match = re.search(r'\b[A-Z]{3}\b', next_line)
                    if country_match:
                        nationality = country_match.group()
                        break
        
        # Si no encontró con etiqueta, buscar "HND" directamente en todo el texto
        if not nationality:
            for line in lines:
                if re.search(r'\bHND\b', line):
                    nationality = "HND"
                    logger.info(f"Nacionalidad encontrada sin etiqueta: HND")
                    break
        
        # Buscar el lugar de nacimiento después de "LUGAR DE NACIMIENTO / PLACE OF BIRTH"
        if not born_place:  # Si no se encontró con EasyOCR, buscar en el texto
            for i, line in enumerate(lines):
                line_upper = line.upper().replace("  ", " ")
                if "LUGAR" in line_upper and "NACIMIENTO" in line_upper:
                    # La siguiente línea contiene el lugar de nacimiento
                    if i + 1 < len(lines):
                        next_line = lines[i + 1]
                        # Extraer solo letras antes de cualquier número o símbolo extraño
                        lugar_match = re.search(r'^([A-ZÁÉÍÓÚÑa-záéíóúñ\s]+?)(?=\s*[\d\W]|$)', next_line)
                        if lugar_match:
                            born_place = lugar_match.group(1).strip()
                        else:
                            # Si no hay match, limpiar manualmente: tomar solo hasta el primer número
                            cleaned = re.split(r'\d', next_line)[0].strip()
                            born_place = cleaned if cleaned else next_line
                    break

        # Buscar el número de identificación después de la etiqueta correspondiente
        id_number = None
        for i, line in enumerate(lines):
            line_upper = line.upper().replace("  ", " ")
            if ("NUMERO" in line_upper or "NÚMERO" in line_upper) and ("IDENTIFICACION" in line_upper or "IDENTIFICACIÓN" in line_upper):
                # La siguiente línea contiene el número de identificación
                if i + 1 < len(lines):
                    next_line = lines[i + 1]
                    # Extraer todos los números (de cualquier longitud)
                    all_numbers = re.findall(r'\d+', next_line)
                    # El formato esperado es: fecha (3 grupos) + ID (3 grupos)
                    # Buscar grupos que podrían ser el ID (después de la fecha)
                    if len(all_numbers) >= 6:
                        # Tomar los últimos 3 grupos como ID
                        id_number = f"{all_numbers[-3]}-{all_numbers[-2]}-{all_numbers[-1]}"
                    elif len(all_numbers) >= 3:
                        # Si solo hay 3 grupos, asumirlos como el ID completo
                        id_number = "-".join(all_numbers[-3:])
                    break
        
        # Si no encontró con etiqueta, buscar patrón de ID directamente: XXXX XXXX XXXXX o similar
        if not id_number:
            for line in lines:
                # Buscar patrón: 4 dígitos + espacio + 4 dígitos + espacio + 5 dígitos
                id_match = re.search(r'\b(\d{4})\s*(\d{4})\s*(\d{5})\b', line)
                if id_match:
                    id_number = f"{id_match.group(1)}-{id_match.group(2)}-{id_match.group(3)}"
                    logger.info(f"ID encontrado sin etiqueta: {id_number}")
                    break
                # También buscar con guiones: XXXX-XXXX-XXXXX
                id_match2 = re.search(r'\b(\d{4})-(\d{4})-(\d{5})\b', line)
                if id_match2:
                    id_number = f"{id_match2.group(1)}-{id_match2.group(2)}-{id_match2.group(3)}"
                    logger.info(f"ID encontrado con guiones: {id_number}")
                    break

        # ciudad de nacimiento
        city_of_birth = None
        if id_number:
            code = id_number.split('-')[0]
            city_of_birth = MUNICIPIOS.get(code, "No detectado")
        

        # Si se subió una foto frontal, hacer comparación facial
        face_comparison = None
        if front_photo is not None:
            try:
                # Extraer rostros con RetinaFace
                logger.info("Extrayendo rostro de la ID con RetinaFace...")
                id_face_extracted = extract_face_with_retinaface(id_photo_path, id_face_path, is_id_photo=True)
                
                logger.info("Extrayendo rostro de la foto frontal con RetinaFace...")
                front_face_extracted = extract_face_with_retinaface(front_photo_path, front_face_path, is_id_photo=False)
                
                # Usar rostros extraídos si están disponibles, sino usar imágenes originales
                img1 = id_face_path if id_face_extracted else id_photo_path
                img2 = front_face_path if front_face_extracted else front_photo_path
                
                if not id_face_extracted:
                    logger.warning("Usando imagen completa de ID (no se extrajo rostro)")
                
                if not front_face_extracted:
                    logger.warning("Usando imagen completa frontal (no se extrajo rostro)")
                
                # Intentar con ArcFace primero, con fallback a Facenet512 si falla
                model_name = 'ArcFace'
                result = None
                
                try:
                    logger.info("Intentando comparación con ArcFace...")
                    result = DeepFace.verify(
                        img1_path=img1,
                        img2_path=img2,
                        model_name='ArcFace',
                        detector_backend='skip',
                        enforce_detection=False,
                        distance_metric='cosine'
                    )
                except Exception as arcface_error:
                    logger.warning(f"ArcFace falló: {str(arcface_error)}, intentando con Facenet512...")
                    try:
                        result = DeepFace.verify(
                            img1_path=img1,
                            img2_path=img2,
                            model_name='Facenet512',
                            detector_backend='skip',
                            enforce_detection=False,
                            distance_metric='cosine'
                        )
                        model_name = 'Facenet512'
                        logger.info("Usando Facenet512 como fallback")
                    except Exception as facenet_error:
                        logger.error(f"Facenet512 también falló: {str(facenet_error)}")
                        raise Exception(f"No se pudo completar la verificación. ArcFace error: {str(arcface_error)}")
                
                if result is None:
                    raise Exception("No se obtuvo resultado de verificación facial")
                
                # Calcular similitud mejorada
                distance = result['distance']
                threshold = result['threshold']
                is_verified = result['verified']
                
                logger.info(f"===== COMPARACIÓN FACIAL =====")
                logger.info(f"Modelo: {model_name}")
                logger.info(f"Distance: {distance:.4f}")
                logger.info(f"Threshold: {threshold:.4f}")
                logger.info(f"Verified: {is_verified}")
                logger.info(f"=============================")
                
                # Cálculo de similitud MÁS ESTRICTO
                # Solo considerar alta similitud si la distancia es significativamente menor al umbral
                if distance <= threshold * 0.75:  # 75% del umbral - muy similar
                    similarity = 85 + ((threshold * 0.75 - distance) / (threshold * 0.75)) * 15
                elif distance <= threshold:  # Entre 75% y 100% del umbral - similar
                    similarity = 70 + ((threshold - distance) / (threshold * 0.25)) * 15
                else:  # Mayor al umbral - no similar
                    max_distance = threshold * 1.5
                    similarity = max(0, ((max_distance - distance) / max_distance) * 70)
                
                logger.info(f"Similitud calculada: {similarity:.2f}%")
                
                # Decisión MÁS ESTRICTA: Requiere verificado Y similitud >= 80%
                es_misma_persona = is_verified and similarity >= 80
                
                face_comparison = {
                    "similarity_percent": round(similarity, 2),
                    "is_same_person": es_misma_persona,
                    "message": "Es la misma persona" if es_misma_persona else "No es la misma persona",
                    "model_used": model_name,
                    "distance": round(distance, 4),
                    "threshold": round(threshold, 4),
                    "verified": is_verified,
                    "retinaface_used": id_face_extracted and front_face_extracted
                }
                
                # Limpiar archivos temporales de rostros
                for temp_file in [id_face_path, front_face_path]:
                    if os.path.exists(temp_file):
                        try:
                            os.remove(temp_file)
                        except:
                            pass
                        
            except Exception as e:
                logger.error(f"Error en comparación facial: {str(e)}")
                face_comparison = {"error": f"Error en reconocimiento facial: {str(e)}"}

        # Convertir foto de ID y selfie a base64
        def image_to_base64(path):
            if path and os.path.exists(path):
                with open(path, "rb") as img_file:
                    return base64.b64encode(img_file.read()).decode("utf-8")
            return None

        foto_identidad_b64 = image_to_base64(id_photo_path)
        selfie_b64 = image_to_base64(front_photo_path)
        porcentaje_parecido = None
        if face_comparison and isinstance(face_comparison, dict):
            porcentaje_parecido = face_comparison.get("similarity_percent")

        response_data = {
            "nombres": name if name else "No detectado",
            "apellidos": lastname if lastname else "No detectado",
            "nacimiento": birthdate if birthdate else "No detectado",
            "nacionalidad": nationality if nationality else "No detectado",
            "pais_nacimiento": born_place if born_place else "No detectado",
            "id_number": id_number if id_number else "No detectado",
            "ciudad_nacimiento": city_of_birth if city_of_birth else "No detectado",
            "porcentaje_parecido": porcentaje_parecido,
            "face_comparison": face_comparison,
            "id_usuario": None  # Se asignará después de guardar/buscar en la tabla temporal
        }
        
        # Verificar si es la misma persona antes de guardar
        if face_comparison and isinstance(face_comparison, dict):
            if not face_comparison.get("is_same_person", False):
                raise HTTPException(
                    status_code=400, 
                    detail="La foto de la identificación no coincide con la selfie. Verificación facial fallida."
                )

        # Guardar en tabla temporal usuariotemp
        from app.db import engine
        from app.models import usuariotemp
        from sqlmodel import Session, select
        with Session(engine) as session:
            # Buscar si ya existe por id_number
            statement = select(usuariotemp).where(usuariotemp.id_number == response_data["id_number"])
            usuario_tmp = session.exec(statement).first()
            if not usuario_tmp:
                import random
                import string
                random_id = ''.join(random.choices(string.digits, k=20))
                usuario_tmp = usuariotemp(
                    id_usuario=random_id,
                    nombres=response_data["nombres"],
                    apellidos=response_data["apellidos"],
                    nacimiento=response_data["nacimiento"],
                    nacionalidad=response_data["nacionalidad"],
                    pais_nacimiento=response_data["pais_nacimiento"],
                    id_number=response_data["id_number"],
                    ciudad_nacimiento=response_data["ciudad_nacimiento"],
                    foto_identidad=foto_identidad_b64,
                    selfie=selfie_b64,
                    porcentaje_parecido=response_data["porcentaje_parecido"],
                    fecha_registro=datetime.utcnow(),
                    estado="pendiente",
                    datos_tarjeta_raw=text
                )
                session.add(usuario_tmp)
                session.commit()
            else:
                usuario_tmp.nombres = response_data["nombres"]
                usuario_tmp.apellidos = response_data["apellidos"]
                usuario_tmp.nacimiento = response_data["nacimiento"]
                usuario_tmp.nacionalidad = response_data["nacionalidad"]
                usuario_tmp.pais_nacimiento = response_data["pais_nacimiento"]
                usuario_tmp.ciudad_nacimiento = response_data["ciudad_nacimiento"]
                usuario_tmp.foto_identidad = foto_identidad_b64
                usuario_tmp.selfie = selfie_b64
                usuario_tmp.porcentaje_parecido = response_data["porcentaje_parecido"]
                usuario_tmp.fecha_registro = datetime.utcnow()
                usuario_tmp.estado = "pendiente"
                usuario_tmp.datos_tarjeta_raw = text
                session.add(usuario_tmp)
                session.commit()
            # Asignar el id_usuario al response
            response_data["id_usuario"] = usuario_tmp.id_usuario

        return response_data
    except HTTPException as e:
        raise e
    except Exception as e:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise HTTPException(status_code=500, detail=f"Error inesperado: {str(e)}")


