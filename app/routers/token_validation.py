
from fastapi import APIRouter, Depends, status, Body, HTTPException
from sqlmodel import Session, select
from datetime import datetime, timedelta
from app.db import engine
from app.models import usuarios
import jwt
from pydantic import BaseModel
import os

# Cache en memoria para tokens OTP
otp_cache = {}

router = APIRouter(prefix="/api/auth", tags=["validacion"])

JWT_SECRET = os.getenv("JWT_SECRET", "supersecreto")
JWT_ALGORITHM = "HS256"
JWT_EXP_SECONDS = 3600

def get_session():
    with Session(engine) as session:
        yield session

class TokenValidationRequest(BaseModel):
    correoElectronico: str
    token: str

@router.post("/login/validate-token", status_code=status.HTTP_200_OK)
async def validate_token(
    body: TokenValidationRequest = Body(...),
    session: Session = Depends(get_session)
):
    email = body.correoElectronico
    otp_code = body.token
    # Buscar usuario por correo
    statement = select(usuarios).where(usuarios.correo == email)
    usuario = session.exec(statement).first()
    if not usuario:
        raise HTTPException(status_code=400, detail="Usuario no encontrado.")
    # Calcular el hash del token recibido
    import hashlib
    token_hash = hashlib.sha256(otp_code.encode()).hexdigest()
    # Buscar el token en la tabla login_tokens
    from app.models import login_tokens
    token_query = select(login_tokens).where(
        login_tokens.usuario_id == usuario.id,
        login_tokens.token == token_hash
    )
    token_entry = session.exec(token_query).first()
    if not token_entry:
        raise HTTPException(status_code=401, detail="Token inválido o no encontrado.")
    if token_entry.usado:
        raise HTTPException(status_code=401, detail="Token ya fue utilizado.")
    if token_entry.fecha_expiracion < datetime.utcnow():
        raise HTTPException(status_code=401, detail="Token expirado.")
    # Marcar como usado
    token_entry.usado = True
    session.add(token_entry)
    session.commit()
    # Generar JWT
    now = datetime.utcnow()
    payload = {
        "sub": usuario.id,
        "dni": usuario.id_number,
        "email": usuario.correo,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=JWT_EXP_SECONDS)).timestamp())
    }
    token_jwt = jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)
    # Estructura de salida
    return {
        "tokenJwt": token_jwt,
        "tipo": "Bearer",
        "expiraEn": JWT_EXP_SECONDS,
        "usuario": {
            "id": usuario.id,
            "dni": usuario.id_number,
            "nombre": usuario.nombres,
            "apellido": usuario.apellidos,
            "correoElectronico": usuario.correo
        }
    }