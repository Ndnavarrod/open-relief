import json
import time
import requests


OLLAMA_URL = (
    "http://localhost:11434/api/generate"
)

MODEL = "qwen3:1.7b"


def main():

    text = input(
        "Reporte: "
    ).strip()


    response = requests.post(

        OLLAMA_URL,

        json={
            "model":
                MODEL,

            "prompt":
                f"""
Clasifica como NEED, OFFER, INQUIRY u OTHER.

OFFER si alguien tiene algo disponible.

NEED si alguien necesita algo.

INQUIRY si pregunta cómo ayudar o dónde llevar algo.

OTHER si no está relacionado.

No inventes información.

Texto:

{text}

Devuelve JSON con:

tipo
descripcion
""",

            "stream":
                False,

            "think":
                False,

            "format":
                "json",

            "keep_alive":
                "30m",

            "options": {
                "temperature":
                    0,

                "num_predict":
                    100,
            },
        },

        timeout=300,
    )


    response.raise_for_status()


    result = (
        response.json()
    )


    print()
    print(
        json.dumps(
            json.loads(
                result[
                    "response"
                ]
            ),
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()