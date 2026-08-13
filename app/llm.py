import json
import os

import requests


OLLAMA_URL = os.getenv(
    "OLLAMA_URL",
    "http://localhost:11434/api/generate",
)

MODEL = os.getenv(
    "OLLAMA_MODEL",
    "qwen3:1.7b",
)


# ============================================================
# PROMPT
# ============================================================

SYSTEM_PROMPT = """
Eres un sistema de extracción de información para
coordinación humanitaria.

Debes clasificar cada correo EXACTAMENTE como:

OFFER
NEED
INQUIRY
OTHER


============================================================
OFFER
============================================================

Cuando alguien tiene o puede aportar:

- personal
- recursos físicos
- dinero
- transporte
- alojamiento
- servicios
- profesionales
- voluntarios

Ejemplos:

"Tenemos 10 enfermeros disponibles"
=> OFFER

"Podemos enviar 100 cobijas"
=> OFFER

"Contamos con 5 médicos"
=> OFFER

"Tenemos 20 millones disponibles"
=> OFFER


============================================================
NEED
============================================================

Cuando alguien necesita, requiere o solicita ayuda.

Ejemplos:

"Necesitamos 10 enfermeros"
=> NEED

"Se requieren 100 cobijas"
=> NEED

"Necesitan agua potable"
=> NEED


============================================================
INQUIRY
============================================================

Pregunta relacionada con la emergencia
que todavía NO constituye una oferta
ni una necesidad concreta.

Ejemplos:

"¿Dónde puedo llevar medicamentos?"
=> INQUIRY

"¿Cómo puedo ayudar?"
=> INQUIRY

"¿A qué centro puedo llevar cobijas?"
=> INQUIRY


============================================================
OTHER
============================================================

Correos no relacionados con coordinación
de ayuda humanitaria.

Ejemplos:

"¿A qué hora es la reunión de mañana?"
=> OTHER

"Adjunto informe mensual"
=> OTHER


============================================================
EXTRACCIÓN
============================================================

Extrae:

tipo
descripcion
recurso
cantidad
unidad
ubicacion
organizacion
contacto_nombre
contacto_email
contacto_telefono
disponibilidad
urgencia


============================================================
REGLAS
============================================================

NO inventes información.

Si el dato no aparece explícitamente:
null

La palabra "disponible" por sí sola
NO significa inmediatamente.

disponibilidad debe contener únicamente
una referencia temporal explícita:

"hoy"
"mañana"
"desde mañana"
"durante tres días"

urgencia debe ser SIEMPRE null.

La urgencia será calculada posteriormente
por reglas determinísticas.

Devuelve únicamente JSON válido.
"""


# ============================================================
# SCHEMA
# ============================================================

JSON_SCHEMA = {

    "type": "object",

    "properties": {

        "tipo": {
            "type": "string",
            "enum": [
                "OFFER",
                "NEED",
                "INQUIRY",
                "OTHER",
            ],
        },


        "descripcion": {
            "type": [
                "string",
                "null",
            ],
        },


        "recurso": {
            "type": [
                "string",
                "null",
            ],
        },


        "cantidad": {
            "type": [
                "number",
                "null",
            ],
        },


        "unidad": {
            "type": [
                "string",
                "null",
            ],
        },


        "ubicacion": {
            "type": [
                "string",
                "null",
            ],
        },


        "organizacion": {
            "type": [
                "string",
                "null",
            ],
        },


        "contacto_nombre": {
            "type": [
                "string",
                "null",
            ],
        },


        "contacto_email": {
            "type": [
                "string",
                "null",
            ],
        },


        "contacto_telefono": {
            "type": [
                "string",
                "null",
            ],
        },


        "disponibilidad": {
            "type": [
                "string",
                "null",
            ],
        },


        "urgencia": {
            "type": [
                "string",
                "null",
            ],
        },
    },


    "required": [
        "tipo",
        "descripcion",
        "recurso",
        "cantidad",
        "unidad",
        "ubicacion",
        "organizacion",
        "contacto_nombre",
        "contacto_email",
        "contacto_telefono",
        "disponibilidad",
        "urgencia",
    ],


    "additionalProperties":
        False,
}


# ============================================================
# URGENCIA DETERMINÍSTICA
# ============================================================

def correct_urgency(
    result: dict,
    original_text: str,
):

    text = (
        original_text
        .lower()
    )


    critical = [
        "situación crítica",
        "situacion critica",
        "riesgo vital",
        "riesgo de muerte",
        "prioridad crítica",
        "prioridad critica",
        "estado crítico",
        "estado critico",
    ]


    high = [
        "urgente",
        "urgentemente",
        "prioridad alta",
        "alta prioridad",
        "urgencia alta",
    ]


    medium = [
        "prioridad media",
        "urgencia media",
    ]


    low = [
        "prioridad baja",
        "urgencia baja",
        "puede esperar",
        "no es urgente",
    ]


    if any(
        value in text
        for value in critical
    ):

        result["urgencia"] = (
            "CRITICA"
        )


    elif any(
        value in text
        for value in high
    ):

        result["urgencia"] = (
            "ALTA"
        )


    elif any(
        value in text
        for value in medium
    ):

        result["urgencia"] = (
            "MEDIA"
        )


    elif any(
        value in text
        for value in low
    ):

        result["urgencia"] = (
            "BAJA"
        )


    else:

        result["urgencia"] = None


    return result


# ============================================================
# CLASIFICACIÓN DETERMINÍSTICA SIMPLE
# ============================================================

def correct_classification(
    result: dict,
    original_text: str,
):

    text = (
        original_text
        .lower()
    )


    offer_patterns = [
        "tenemos disponible",
        "tenemos disponibles",
        "disponemos de",
        "podemos aportar",
        "podemos apoyar con",
        "podemos enviar",
        "ofrecemos",
        "ponemos a disposición",
        "ponemos a disposicion",
        "contamos con",
    ]


    need_patterns = [
        "necesitamos",
        "necesitan",
        "se necesita",
        "se necesitan",
        "se requiere",
        "se requieren",
        "requerimos",
        "solicitamos",
        "hace falta",
        "hacen falta",
    ]


    offer_detected = any(
        pattern in text
        for pattern in offer_patterns
    )


    need_detected = any(
        pattern in text
        for pattern in need_patterns
    )


    if (
        offer_detected
        and not need_detected
    ):

        result["tipo"] = (
            "OFFER"
        )


    elif (
        need_detected
        and not offer_detected
    ):

        result["tipo"] = (
            "NEED"
        )


    return result


# ============================================================
# MAIN LLM
# ============================================================

def classify_email(
    subject: str,
    sender_name: str,
    sender_email: str,
    body: str,
):

    prompt = f"""
{SYSTEM_PROMPT}

============================================================
REMITENTE
============================================================

{sender_name} <{sender_email}>


============================================================
ASUNTO
============================================================

{subject}


============================================================
CUERPO
============================================================

{body[:16000]}


Devuelve únicamente JSON.
"""


    response = requests.post(

        OLLAMA_URL,

        json={
            "model":
                MODEL,

            "prompt":
                prompt,

            "stream":
                False,

            "think":
                False,

            "keep_alive":
                "30m",

            "format":
                JSON_SCHEMA,

            "options": {
                "temperature":
                    0,

                "num_predict":
                    200,

                "num_ctx":
                    4096,
            },
        },

        timeout=300,
    )


    response.raise_for_status()


    metadata = (
        response.json()
    )


    result = json.loads(
        metadata[
            "response"
        ]
    )


    original_text = (
        f"{subject}\n"
        f"{body}"
    )


    result = (
        correct_classification(
            result,
            original_text,
        )
    )


    result = (
        correct_urgency(
            result,
            original_text,
        )
    )


    # --------------------------------------------------------
    # REMITENTE COMO CONTACTO OPERACIONAL
    # --------------------------------------------------------

    if (
        not result.get(
            "contacto_email"
        )
        and sender_email
    ):

        result[
            "contacto_email"
        ] = sender_email


    if (
        not result.get(
            "contacto_nombre"
        )
        and sender_name
    ):

        result[
            "contacto_nombre"
        ] = sender_name


    return (
        result,
        metadata,
    )