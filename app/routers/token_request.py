from fastapi import APIRouter, Depends, status, Request, Body
from sqlmodel import Session, select
from datetime import datetime, timedelta
import random
import string
from app.db import engine
from app.models import usuarios, login_tokens
import smtplib
import os
from email.mime.text import MIMEText
from pydantic import BaseModel
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["token"])

# Dependencia para obtener sesión

def get_session():
    with Session(engine) as session:
        yield session

def generate_token():
    """Genera un token aleatorio de 6 dígitos numéricos"""
    return ''.join(random.choices(string.digits, k=6))

def send_token_email(email: str, token: str) -> bool:
    smtp_server = os.getenv("SMTP_SERVER", "smtp.office365.com")
    smtp_port = int(os.getenv("SMTP_PORT", 587))
    sender_email = os.getenv("EMAIL_USER", "")
    sender_password = os.getenv("EMAIL_PASSWORD", "")
    
    if not sender_email or not sender_password:
        logger.error("Credenciales SMTP no configuradas")
        return False
    
    logger.info(f"Intentando enviar email a {email} con servidor {smtp_server}:{smtp_port}")
    logger.info(f"Usuario SMTP: {sender_email}")
    
    try:
        message = MIMEText(f"Tu token de acceso es: {token}\nEste código es válido por 5 minutos.")
        message["Subject"] = "Token de acceso"
        message["From"] = sender_email
        message["To"] = email
        
        logger.info(f"Conectando a {smtp_server}:{smtp_port}...")
        with smtplib.SMTP(smtp_server, smtp_port, timeout=30) as server:
            server.set_debuglevel(0)
            server.starttls()
            logger.info("STARTTLS completado")
            server.login(sender_email, sender_password)
            logger.info("Login exitoso con Office365")
            server.sendmail(sender_email, email, message.as_string())
            logger.info(f"Email enviado exitosamente a {email}")
        return True
    except smtplib.SMTPAuthenticationError as e:
        logger.error(f"Error de autenticación SMTP para {email}: {str(e)}")
        return False
    except smtplib.SMTPException as e:
        logger.error(f"Error SMTP para {email}: {str(e)}")
        return False
    except Exception as e:
        logger.error(f"Error enviando correo a {email}: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())
        return False

class TokenRequestBody(BaseModel):
    correoElectronico: str

@router.post("/login/request-token", status_code=status.HTTP_200_OK)
async def request_token(
    body: TokenRequestBody = Body(...),
    request: Request = None,
    session: Session = Depends(get_session)
):
    try:
        email = body.correoElectronico
        
        if not email:
            return {"mensaje": "Si el correo está registrado, se ha enviado un token de acceso."}
        
        # 1. Buscar usuario por correo en tabla usuarios
        statement = select(usuarios).where(usuarios.correo == email)
        usuario = session.exec(statement).first()
        
        if usuario:
            # 2. Generar token aleatorio de 6 caracteres alfanuméricos
            token = generate_token()
            fecha_expiracion = datetime.utcnow() + timedelta(minutes=5)
            
            # Obtener IP del cliente
            ip_solicitud = None
            if request:
                ip_solicitud = request.client.host if request.client else None
            
            # 3. Guardar en tabla login_tokens (ajustado a modelo actualizado)
            user_agent = request.headers.get("user-agent", "desconocido") if request else "desconocido"
            user_agent = user_agent[:255]  # Limitar a 255 caracteres
            ip_final = ip_solicitud if ip_solicitud else "desconocido"
            import hashlib
            token_hash = hashlib.sha256(token.encode()).hexdigest()
            login_token = login_tokens(
                usuario_id=usuario.id,
                token=token_hash,
                fecha_creacion=datetime.utcnow(),
                fecha_expiracion=fecha_expiracion,
                usado=False,
                ip_solicitud=ip_final,
                user_agent=user_agent
            )
            session.add(login_token)
            session.commit()
            
            # 4. Enviar correo con el token
            send_token_email(email, token)
            logger.info(f"Token generado para: {email}")
        else:
            logger.info(f"Solicitud de token para correo no registrado: {email}")
        
        # 5. Responder siempre 200 OK (por seguridad)
        return {"mensaje": "Si el correo está registrado, se ha enviado un token de acceso."}
    
    except Exception as e:
        session.rollback()
        logger.error(f"Error en request_token: {str(e)}")
        # Responder siempre 200 OK incluso si hay error
        return {"mensaje": "Si el correo está registrado, se ha enviado un token de acceso."}