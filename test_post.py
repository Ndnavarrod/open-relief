import os
import requests

from dotenv import load_dotenv


load_dotenv()


SHEET_API_URL = os.getenv(
    "SHEET_API_URL"
)

API_TOKEN = os.getenv(
    "OPEN_RELIEF_API_TOKEN"
)


def main():

    if not SHEET_API_URL:
        raise RuntimeError(
            "Falta SHEET_API_URL en .env"
        )

    if not API_TOKEN:
        raise RuntimeError(
            "Falta OPEN_RELIEF_API_TOKEN en .env"
        )

    payload = {
        "tipo": "OFFER",

        "message_id":
            "TEST-OFFER-001",

        "fecha_recepcion":
            "2026-08-13T00:00:00-05:00",

        "quien_registra":
            "Prueba Open Relief",

        "departamento":
            "Bogotá D.C.",

        "municipio":
            "Bogotá",

        "direccion":
            None,

        "organizacion":
            "Universidad Nacional de Colombia - SEPRO",

        "contacto_nombre":
            "Persona de prueba",

        "contacto_email":
            "prueba@example.com",

        "contacto_telefono":
            "3000000000",

        "recurso":
            "Personal de enfermería",

        "descripcion":
            "Registro de prueba para validar escritura desde Python.",

        "disponibilidad_geografica":
            "Chocó",

        "condiciones_entrega":
            None,

        "disponibilidad":
            None,

        "observaciones":
            "PRUEBA AUTOMÁTICA - eliminar después"
    }

    print()
    print("==============================")
    print("OPEN RELIEF - TEST POST")
    print("==============================")
    print()

    response = requests.post(
        SHEET_API_URL,
        params={
            "token": API_TOKEN
        },
        json=payload,
        timeout=30,
    )

    print(
        "HTTP:",
        response.status_code
    )

    print(
        "Content-Type:",
        response.headers.get(
            "content-type"
        )
    )

    print()
    print(
        "Respuesta:"
    )

    print(
        response.text
    )

    response.raise_for_status()

    result = response.json()

    if result.get("ok") is not True:
        raise RuntimeError(
            f"POST rechazado: {result}"
        )

    print()
    print("✅ Registro enviado correctamente")

    if result.get("duplicate"):
        print(
            "ℹ️ Ya existía y no se duplicó."
        )


if __name__ == "__main__":
    main()