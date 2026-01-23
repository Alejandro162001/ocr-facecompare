from fastapi import APIRouter, Depends, status, Body
from sqlmodel import Session, select
from datetime import datetime
import smtplib
import os
from email.mime.text import MIMEText
from pydantic import BaseModel
from app.db import engine
from app.models import usuarios, usuariotemp
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/user", tags=["user"])

def get_session():
    with Session(engine) as session:
        yield session

class UserUpdateBody(BaseModel):
    correoElectronico: str
    telefono: str
    id_usuario: str

def send_welcome_email(email: str) -> bool:
    """Envía correo de bienvenida al usuario"""
    smtp_server = os.getenv("SMTP_SERVER", "smtp.office365.com")
    smtp_port = int(os.getenv("SMTP_PORT", 587))
    sender_email = os.getenv("EMAIL_USER", "")
    sender_password = os.getenv("EMAIL_PASSWORD", "")
    
    if not sender_email or not sender_password:
        logger.error("Credenciales SMTP no configuradas")
        return False
    
    try:
        message = MIMEText("Bienvenido/a, tu registro ha sido validado exitosamente.")
        message["Subject"] = "Bienvenido/a"
        message["From"] = sender_email
        message["To"] = email
        
        with smtplib.SMTP(smtp_server, smtp_port, timeout=30) as server:
            server.set_debuglevel(0)
            server.starttls()
            server.login(sender_email, sender_password)
            server.sendmail(sender_email, email, message.as_string())
            logger.info(f"Correo de bienvenida enviado a {email}")
        return True
    except smtplib.SMTPAuthenticationError as e:
        logger.error(f"Error de autenticación SMTP: {str(e)}")
        return False
    except smtplib.SMTPException as e:
        logger.error(f"Error SMTP: {str(e)}")
        return False
    except Exception as e:
        logger.error(f"Error enviando correo de bienvenida: {str(e)}")
        return False

@router.post("/update", status_code=status.HTTP_200_OK)
async def update_user(
    body: UserUpdateBody = Body(...),
    session: Session = Depends(get_session)
):
    try:
        email = body.correoElectronico
        phone = body.telefono
        id_usuario = body.id_usuario
        
        if not email or not phone or not id_usuario:
            return {"mensaje": "Todos los campos son requeridos."}
        
        # 1. Buscar usuario en tabla temporal
        statement = select(usuariotemp).where(usuariotemp.id_usuario == id_usuario)
        usuario_tmp = session.exec(statement).first()
        
        if not usuario_tmp:
            return {"mensaje": "Usuario temporal no encontrado."}
        
        # 2. Verificar si ya existe en tabla definitiva
        statement_check = select(usuarios).where(usuarios.id == id_usuario)
        usuario_existente = session.exec(statement_check).first()
        
        if usuario_existente:
            return {"mensaje": "Usuario ya fue validado anteriormente."}
        
        # 3. Copiar registro y actualizar datos
        usuario = usuarios(
            id=usuario_tmp.id_usuario,
            nombres=usuario_tmp.nombres,
            apellidos=usuario_tmp.apellidos,
            nacimiento=usuario_tmp.nacimiento,
            nacionalidad=usuario_tmp.nacionalidad,
            pais_nacimiento=usuario_tmp.pais_nacimiento,
            id_number=usuario_tmp.id_number,
            ciudad_nacimiento=usuario_tmp.ciudad_nacimiento,
            foto_identidad=usuario_tmp.foto_identidad,
            selfie=usuario_tmp.selfie,
            porcentaje_parecido=usuario_tmp.porcentaje_parecido,
            datos_tarjeta_raw=usuario_tmp.datos_tarjeta_raw,
            correo=email,
            telefono=phone,
            fecha_registro=datetime.utcnow(),
            estado="Validado"
        )
        session.add(usuario)
        session.commit()
        
        # 4. Enviar correo de bienvenida
        email_sent = send_welcome_email(email)
        
        if not email_sent:
            logger.warning(f"Usuario registrado pero correo no enviado: {email}")
        
        logger.info(f"Usuario validado y movido a USERS: {email} - {id_usuario}")
        return {"mensaje": "Usuario validado y registrado exitosamente."}
    
    except Exception as e:
        session.rollback()
        logger.error(f"Error en update_user: {str(e)}")
        return {"error": f"Error procesando solicitud: {str(e)}"}
