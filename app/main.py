

import os
os.environ['KMP_DUPLICATE_LIB_OK']='True'

from fastapi import FastAPI
from app.db import init_db



from app.routers.ocr_router import router as ocr_router
from app.routers.token_request import router as token_request
from app.routers.token_validation import router as token_validation
from app.routers.user_update import router as user_update


app = FastAPI()

# Inicializar la base de datos al iniciar la app
@app.on_event("startup")
def on_startup():
    init_db()

@app.get("/")
def read_root():
    return {"message": "API de reconocimiento OCR y facial"}


app.include_router(ocr_router)
app.include_router(token_request)
app.include_router(token_validation)
app.include_router(user_update)

