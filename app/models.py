
from sqlmodel import SQLModel, Field
from typing import Optional
from datetime import datetime
import random
import string

def generate_random_id():
    """Genera un ID aleatorio de 20 caracteres numéricos"""
    return ''.join(random.choices(string.digits, k=20))

# Tabla temporal para usuarios antes de confirmar correo/teléfono
class usuariotemp(SQLModel, table=True):
    id_usuario: Optional[str] = Field(default=None, primary_key=True, max_length=20)
    nombres: Optional[str] = Field(default=None, max_length=150)
    apellidos: Optional[str] = Field(default=None, max_length=150)
    id_number: Optional[str] = Field(default=None, max_length=20)
    nacimiento: Optional[str] = None
    nacionalidad: Optional[str] = Field(default=None, max_length=100)
    fecha_registro: Optional[datetime] = Field(default_factory=datetime.utcnow)
    estado: Optional[str] = Field(default="pendiente", max_length=20, description="Solo puede ser 'validado', 'pendiente' o 'denegado'")
    foto_identidad: Optional[str] = Field(default=None, description="Foto de la ID en base64")
    pais_nacimiento: Optional[str] = Field(default=None, max_length=200)
    selfie: Optional[str] = Field(default=None, description="Foto selfie en base64")
    porcentaje_parecido: Optional[float] = Field(default=None, description="Porcentaje de parecido facial")
    datos_tarjeta_raw: Optional[str] = Field(default=None, description="Todo el texto leído por OCR")
    ciudad_nacimiento: Optional[str] = Field(default=None, max_length=200)

class usuarios(SQLModel, table=True):
    id: Optional[str] = Field(default_factory=generate_random_id, primary_key=True)
    nombres: str
    apellidos: str
    nacimiento: Optional[str] = None
    nacionalidad: Optional[str] = None
    pais_nacimiento: Optional[str] = None
    id_number: Optional[str] = None
    ciudad_nacimiento: Optional[str] = None
    foto_identidad: Optional[str] = Field(default=None, description="Foto de la ID en base64")
    selfie: Optional[str] = Field(default=None, description="Foto selfie en base64")
    porcentaje_parecido: Optional[float] = Field(default=None, description="Porcentaje de parecido facial")
    datos_tarjeta_raw: Optional[str] = Field(default=None, description="Todo el texto leído por OCR")
    correo: Optional[str] = Field(default=None, unique=True)  # Único
    telefono: Optional[str] = Field(default=None, unique=True)  # Único
    fecha_registro: Optional[datetime] = Field(default_factory=datetime.utcnow)
    estado: Optional[str] = Field(default="aprobado")


class login_tokens(SQLModel, table=True):
    usuario_id: str = Field(foreign_key="usuarios.id", primary_key=True, description="ID del usuario (varchar)")
    token: str = Field(max_length=100, primary_key=True, description="Token de acceso (varchar 100)")
    fecha_creacion: datetime = Field(default_factory=datetime.utcnow, description="Fecha de creación del token")
    fecha_expiracion: datetime = Field(description="Fecha de expiración del token")
    usado: bool = Field(default=False, description="Indica si el token ya fue usado")
    ip_solicitud: str = Field(max_length=50, description="IP desde la que se solicitó el token")
    user_agent: str = Field(max_length=255, description="User-Agent del cliente que solicitó el token")


