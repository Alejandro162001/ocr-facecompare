import random
from fastapi import APIRouter

router = APIRouter()

CHALLENGE_SEQUENCE = [
    "frente",
    "girar_izquierda",
    "girar_derecha",
    "girar_arriba",
    "girar_abajo"
]

@router.get("/get-challenge-sequence")
def get_challenge_sequence():
    # Puedes randomizar el orden de los movimientos, pero 'frente' siempre primero
    sequence = CHALLENGE_SEQUENCE.copy()
    random.shuffle(sequence[1:])  # solo mezcla después de 'frente'
    return {"sequence": sequence}
