<<<<<<< HEAD
# ocr-facecompare
ocr para trasncripcion de texto y face compare para validar si son la misma persona
=======
# API de reconocimiento OCR y facial

Este proyecto expone una API en FastAPI para:
- Extraer texto y foto de una imagen de ID usando OCR
- Comparar la foto de la ID con una foto subida por el usuario usando reconocimiento facial
- Devolver el porcentaje de similitud

## Uso

1. Construir el contenedor Docker:
   docker build -t ocr-facial-api .

2. Ejecutar el contenedor:
   docker run -p 8000:8000 ocr-facial-api

3. Acceder a la documentación interactiva en:
   http://localhost:8000/docs

## Requisitos
- Docker
- Python 3.10+

## Endpoints
- `POST /upload-id` para subir imagen de ID
- `POST /compare-face` para subir foto de usuario y comparar

## Créditos
- FastAPI
- Tesseract OCR
- face_recognition
>>>>>>> movimientos-deteccion
