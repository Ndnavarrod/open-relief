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

    print()
    print("==============================")
    print("OPEN RELIEF - TEST API")
    print("==============================")
    print()

    response = requests.get(
        SHEET_API_URL,
        params={
            "token": API_TOKEN
        },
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

    response.raise_for_status()

    data = response.json()

    if isinstance(data, dict):

        if data.get("ok") is False:
            raise RuntimeError(
                f"API error: {data}"
            )

    print()
    print(
        f"Mensajes recibidos: "
        f"{len(data)}"
    )

    for message in data[:3]:

        print()
        print("------------------------------")

        print(
            "Fecha:",
            message.get("fecha")
        )

        print(
            "De:",
            message.get("remitente")
        )

        print(
            "Asunto:",
            message.get("asunto")
        )


if __name__ == "__main__":
    main()