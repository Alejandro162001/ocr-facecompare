from sqlmodel import SQLModel, create_engine
import os

# URL de conexión a Postgres con esquema bienes_unificados
database_url = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@db:5432/bienes_unificados")
engine = create_engine(database_url, echo=True)

# Función para inicializar las tablas

def init_db():
    SQLModel.metadata.create_all(engine)
