import os
import re
import json
import time
import sqlite3
import requests

from dotenv import load_dotenv


# ============================================================
# ENV
# ============================================================

load_dotenv()


SHEET_API_URL = os.getenv(
    "SHEET_API_URL"
)

API_TOKEN = os.getenv(
    "OPEN_RELIEF_API_TOKEN"
)

OLLAMA_URL = os.getenv(
    "OLLAMA_URL",
    "http://localhost:11434/api/generate",
)

OLLAMA_MODEL = os.getenv(
    "OLLAMA_MODEL",
    "qwen3:1.7b",
)

DB_PATH = os.getenv(
    "DB_PATH",
    "relief.db",
)

MAX_TEST_MESSAGES = int(
    os.getenv(
        "MAX_TEST_MESSAGES",
        "5",
    )
)


# ============================================================
# DATABASE
# ============================================================

def connect_db():

    conn = sqlite3.connect(
        DB_PATH
    )

    conn.row_factory = sqlite3.Row

    return conn


def init_db():

    with connect_db() as conn:

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS processed_messages (

                message_id TEXT PRIMARY KEY,

                classification TEXT,

                result_json TEXT,

                publish_status TEXT,

                processed_at TEXT
                    DEFAULT CURRENT_TIMESTAMP
            )
            """
        )


def already_processed(
    message_id,
):

    with connect_db() as conn:

        row = conn.execute(
            """
            SELECT 1
            FROM processed_messages
            WHERE message_id = ?
            """,
            (
                message_id,
            ),
        ).fetchone()

        return row is not None


def save_result(
    message_id,
    classification,
    result,
    publish_status="LOCAL",
):

    with connect_db() as conn:

        conn.execute(
            """
            INSERT INTO processed_messages (
                message_id,
                classification,
                result_json,
                publish_status
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                message_id,
                classification,
                json.dumps(
                    result,
                    ensure_ascii=False,
                ),
                publish_status,
            ),
        )


# ============================================================
# API GET - LEER INBOX
# ============================================================

def get_messages():

    if not SHEET_API_URL:

        raise RuntimeError(
            "Falta SHEET_API_URL en .env"
        )

    if not API_TOKEN:

        raise RuntimeError(
            "Falta OPEN_RELIEF_API_TOKEN en .env"
        )


    response = requests.get(
        SHEET_API_URL,
        params={
            "token": API_TOKEN
        },
        timeout=30,
    )


    response.raise_for_status()


    data = response.json()


    if isinstance(
        data,
        dict
    ):

        if data.get(
            "ok"
        ) is False:

            raise RuntimeError(
                f"Error API: {data}"
            )


    return data


# ============================================================
# API POST - CONSOLIDADO
# ============================================================

def publish_to_consolidated(
    message,
    result,
):

    payload = {

        "tipo":
            result.get(
                "tipo"
            ),

        "message_id":
            message.get(
                "message_id"
            ),

        "fecha_recepcion":
            message.get(
                "fecha"
            ),

        "quien_registra":
            result.get(
                "contacto_nombre"
            )
            or message.get(
                "remitente"
            )
            or "",

        "departamento":
            result.get(
                "departamento"
            ),

        "municipio":
            result.get(
                "municipio"
            ),

        "direccion":
            result.get(
                "direccion"
            ),

        "organizacion":
            result.get(
                "organizacion"
            ),

        "contacto_nombre":
            result.get(
                "contacto_nombre"
            ),

        "contacto_email":
            result.get(
                "contacto_email"
            ),

        "contacto_telefono":
            result.get(
                "contacto_telefono"
            ),

        "recurso":
            result.get(
                "recurso"
            ),

        "descripcion":
            result.get(
                "descripcion"
            ),

        "urgencia":
            result.get(
                "urgencia"
            ),

        "disponibilidad":
            result.get(
                "disponibilidad"
            ),

        "disponibilidad_geografica":
            result.get(
                "ubicacion"
            ),

        "condiciones_entrega":
            result.get(
                "condiciones_entrega"
            ),

        "observaciones":
            (
                "Registro generado automáticamente "
                "por Open Relief a partir de correo."
            ),
    }


    response = requests.post(
        SHEET_API_URL,
        params={
            "token": API_TOKEN
        },
        json=payload,
        timeout=30,
    )


    response.raise_for_status()


    data = response.json()


    if data.get(
        "ok"
    ) is not True:

        raise RuntimeError(
            f"Error publicando consolidado: {data}"
        )


    return data


# ============================================================
# FILTRO AUTOMÁTICOS
# ============================================================

def is_automatic_email(
    sender,
    subject,
):

    sender = (
        sender
        or ""
    ).lower()

    subject = (
        subject
        or ""
    ).lower()


    automatic_senders = [
        "no-reply",
        "noreply",
        "mailer-daemon",
        "postmaster",
        "donotreply",
        "do-not-reply",
    ]


    automatic_subjects = [
        "alerta de seguridad",
        "delivery status notification",
        "undeliverable",
        "mail delivery failed",
        "delivery failure",
        "failure notice",
        "automatic reply",
        "automatic response",
        "respuesta automática",
        "respuesta automatica",
        "out of office",
        "fuera de la oficina",
    ]


    if any(
        item in sender
        for item in automatic_senders
    ):

        return True


    if any(
        item in subject
        for item in automatic_subjects
    ):

        return True


    return False


# ============================================================
# FILTRO PROMOCIONES
# ============================================================

def is_promotional_email(
    sender,
    subject,
    body,
):

    sender = (
        sender
        or ""
    ).lower()

    subject = (
        subject
        or ""
    ).lower()

    body = (
        body
        or ""
    ).lower()


    promotional_senders = [
        "computrabajo",
        "linkedin",
        "indeed",
        "newsletter",
        "marketing",
    ]


    promotional_subjects = [
        "postula ahora",
        "¡postula ahora!",
        "ofertas de empleo",
        "oferta laboral",
        "vacantes",
        "newsletter",
        "promoción",
        "promocion",
        "descuento",
    ]


    if any(
        value in sender
        for value in promotional_senders
    ):

        return True


    if any(
        value in subject
        for value in promotional_subjects
    ):

        return True


    return False


# ============================================================
# JSON SCHEMA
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

        "departamento": {
            "type": [
                "string",
                "null",
            ],
        },

        "municipio": {
            "type": [
                "string",
                "null",
            ],
        },

        "direccion": {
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

        "condiciones_entrega": {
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
        "departamento",
        "municipio",
        "direccion",
        "organizacion",
        "contacto_nombre",
        "contacto_email",
        "contacto_telefono",
        "disponibilidad",
        "condiciones_entrega",
        "urgencia",
    ],

    "additionalProperties":
        False,
}


# ============================================================
# PROMPT
# ============================================================

SYSTEM_PROMPT = """
Eres un sistema de clasificación y extracción
de información para coordinación humanitaria.

Clasifica el correo EXACTAMENTE como:

OFFER
NEED
INQUIRY
OTHER


OFFER:
alguien ofrece recursos, profesionales,
personal, transporte, dinero, bienes o servicios.

NEED:
alguien solicita, requiere o necesita
recursos, profesionales o asistencia.

INQUIRY:
consulta relacionada con ayuda humanitaria,
pero sin solicitud u oferta concreta.

OTHER:
correo no relacionado.


Extrae:

tipo
descripcion
recurso
cantidad
unidad
ubicacion
departamento
municipio
direccion
organizacion
contacto_nombre
contacto_email
contacto_telefono
disponibilidad
condiciones_entrega
urgencia


REGLAS:

NO inventes información.

Si un dato no aparece:
null

No inventes cantidad.

No interpretes plural como cantidad 1.

No confundas institución con ubicación.

No inventes disponibilidad.

Disponibilidad sólo si hay una referencia
temporal explícita.

urgencia debe ser null.
Se calculará posteriormente mediante reglas.

Devuelve únicamente JSON válido.
"""


# ============================================================
# OLLAMA
# ============================================================

def classify_message(
    message,
):

    prompt = f"""
{SYSTEM_PROMPT}

REMITENTE:

{message.get("remitente", "")}


ASUNTO:

{message.get("asunto", "")}


CUERPO:

{(message.get("cuerpo") or "")[:15000]}


Devuelve únicamente JSON.
"""


    response = requests.post(

        OLLAMA_URL,

        json={
            "model":
                OLLAMA_MODEL,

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
                    240,

                "num_ctx":
                    4096,
            },
        },

        timeout=300,
    )


    response.raise_for_status()


    data = response.json()


    return json.loads(
        data["response"]
    )


# ============================================================
# CORRECCIÓN CANTIDAD
# ============================================================

def correct_quantity(
    result,
    original_text,
):

    quantity = result.get(
        "cantidad"
    )


    if quantity == 1:

        numbers = re.findall(
            r"\b\d+(?:[.,]\d+)?\b",
            original_text,
        )

        if not numbers:

            result[
                "cantidad"
            ] = None


    return result


# ============================================================
# CORRECCIÓN UBICACIÓN
# ============================================================

def correct_location(
    result,
):

    location = (
        result.get(
            "ubicacion"
        )
        or ""
    ).strip()


    organization = (
        result.get(
            "organizacion"
        )
        or ""
    ).strip()


    markers = [
        "universidad",
        "facultad",
        "sepro",
        "fundación",
        "fundacion",
        "grupo de investigación",
        "grupo de investigacion",
        "empresa",
        "instituto",
    ]


    if any(
        marker in location.lower()
        for marker in markers
    ):

        if not organization:

            result[
                "organizacion"
            ] = location


        result[
            "ubicacion"
        ] = None


    return result


# ============================================================
# NEED
# ============================================================

def correct_need(
    result,
    text,
):

    text = text.lower()


    patterns = [
        "solicitud de apoyo",
        "solicitud apoyo",
        "solicitud de apoyo técnico",
        "solicitud de apoyo tecnico",
        "solicitud de profesionales",
        "solicitud de personal",
        "se solicita apoyo",
        "solicitamos apoyo",
        "requerimos apoyo",
        "se requiere apoyo",
        "necesitamos apoyo",
        "se necesitan",
        "se requiere",
        "se requieren",
    ]


    if any(
        value in text
        for value in patterns
    ):

        result[
            "tipo"
        ] = "NEED"


    return result


# ============================================================
# OFFER
# ============================================================

def correct_offer(
    result,
    text,
):

    text = text.lower()


    patterns = [
        "tenemos disponible",
        "tenemos disponibles",
        "disponemos de",
        "podemos aportar",
        "podemos apoyar con",
        "podemos enviar",
        "contamos con",
        "ofrecemos",
        "ponemos a disposición",
        "ponemos a disposicion",
    ]


    if any(
        value in text
        for value in patterns
    ):

        result[
            "tipo"
        ] = "OFFER"


    return result


# ============================================================
# URGENCIA
# ============================================================

def correct_urgency(
    result,
    text,
):

    text = text.lower()


    critical = [
        "situación crítica",
        "situacion critica",
        "estado crítico",
        "estado critico",
        "riesgo vital",
        "riesgo de muerte",
        "prioridad crítica",
        "prioridad critica",
    ]


    high = [
        "urgente",
        "urgentemente",
        "alta prioridad",
        "prioridad alta",
    ]


    if any(
        value in text
        for value in critical
    ):

        result[
            "urgencia"
        ] = "CRITICA"


    elif any(
        value in text
        for value in high
    ):

        result[
            "urgencia"
        ] = "ALTA"


    else:

        result[
            "urgencia"
        ] = None


    return result


# ============================================================
# DISPONIBILIDAD
# ============================================================

def correct_availability(
    result,
    text,
):

    text = text.lower()


    patterns = [
        "hoy",
        "mañana",
        "manana",
        "desde mañana",
        "desde manana",
        "desde hoy",
        "esta tarde",
        "esta noche",
        "durante ",
        "a partir de ",
        "hasta el ",
        "disponible desde",
        "disponibles desde",
        "disponible hasta",
        "disponibles hasta",
    ]


    if not any(
        value in text
        for value in patterns
    ):

        result[
            "disponibilidad"
        ] = None


    return result


# ============================================================
# POSTPROCESS
# ============================================================

def postprocess_result(
    result,
    message,
):

    subject = (
        message.get(
            "asunto"
        )
        or ""
    )

    body = (
        message.get(
            "cuerpo"
        )
        or ""
    )

    text = (
        f"{subject}\n{body}"
    )


    result = correct_quantity(
        result,
        text,
    )


    result = correct_location(
        result
    )


    result = correct_need(
        result,
        text,
    )


    result = correct_offer(
        result,
        text,
    )


    result = correct_urgency(
        result,
        text,
    )


    result = correct_availability(
        result,
        text,
    )


    return result


# ============================================================
# MAIN
# ============================================================

def main():

    init_db()


    print()
    print(
        "================================"
    )

    print(
        "OPEN RELIEF"
    )

    print(
        "================================"
    )


    messages = get_messages()


    messages = sorted(

        messages,

        key=lambda item:
            item.get(
                "fecha"
            )
            or "",

        reverse=True,
    )


    print()
    print(
        f"Mensajes disponibles: "
        f"{len(messages)}"
    )


    new_messages = [

        message

        for message in messages

        if not already_processed(
            message[
                "message_id"
            ]
        )
    ]


    print(
        f"Mensajes nuevos: "
        f"{len(new_messages)}"
    )


    if MAX_TEST_MESSAGES > 0:

        new_messages = (
            new_messages[
                :MAX_TEST_MESSAGES
            ]
        )


    print(
        f"Mensajes seleccionados: "
        f"{len(new_messages)}"
    )


    offers = 0
    needs = 0
    inquiries = 0
    others = 0
    automatic = 0
    promotional = 0
    published = 0
    duplicates = 0
    errors = 0


    for message in new_messages:


        print()
        print(
            "--------------------------------"
        )


        print(
            "De:",
            message.get(
                "remitente"
            )
        )


        print(
            "Asunto:",
            message.get(
                "asunto"
            )
        )


        # ====================================================
        # AUTOMÁTICO
        # ====================================================

        if is_automatic_email(
            message.get(
                "remitente"
            ),
            message.get(
                "asunto"
            ),
        ):

            save_result(
                message[
                    "message_id"
                ],
                "AUTO_IGNORED",
                {
                    "tipo":
                        "AUTO_IGNORED"
                },
                "NOT_REQUIRED",
            )


            automatic += 1


            print(
                "Resultado: AUTO_IGNORED"
            )


            continue


        # ====================================================
        # PROMOCIÓN
        # ====================================================

        if is_promotional_email(
            message.get(
                "remitente"
            ),
            message.get(
                "asunto"
            ),
            message.get(
                "cuerpo"
            ),
        ):

            save_result(
                message[
                    "message_id"
                ],
                "PROMO_IGNORED",
                {
                    "tipo":
                        "PROMO_IGNORED"
                },
                "NOT_REQUIRED",
            )


            promotional += 1


            print(
                "Resultado: PROMO_IGNORED"
            )


            continue


        # ====================================================
        # OLLAMA
        # ====================================================

        try:

            start = time.time()


            result = classify_message(
                message
            )


            result = postprocess_result(
                result,
                message,
            )


            duration = (
                time.time()
                -
                start
            )


            classification = (
                result[
                    "tipo"
                ]
            )


            print(
                "Resultado:",
                classification
            )


            print(
                "Recurso:",
                result.get(
                    "recurso"
                )
            )


            print(
                "Cantidad:",
                result.get(
                    "cantidad"
                )
            )


            print(
                "Municipio:",
                result.get(
                    "municipio"
                )
            )


            print(
                "Organización:",
                result.get(
                    "organizacion"
                )
            )


            print(
                f"Tiempo LLM: "
                f"{duration:.2f}s"
            )


            # =================================================
            # PUBLICAR OPERATIVOS
            # =================================================

            if classification in (
                "OFFER",
                "NEED",
            ):

                publish_result = (
                    publish_to_consolidated(
                        message,
                        result,
                    )
                )


                if publish_result.get(
                    "duplicate"
                ):

                    duplicates += 1


                    print(
                        "Consolidado: "
                        "YA EXISTÍA"
                    )


                else:

                    published += 1


                    print(
                        "Consolidado: "
                        "PUBLICADO ✅"
                    )


                # Sólo marcamos localmente después
                # de publicar correctamente.

                save_result(
                    message[
                        "message_id"
                    ],
                    classification,
                    result,
                    "PUBLISHED",
                )


                if classification == "OFFER":

                    offers += 1


                else:

                    needs += 1


            # =================================================
            # NO OPERATIVOS
            # =================================================

            elif classification == "INQUIRY":

                inquiries += 1


                save_result(
                    message[
                        "message_id"
                    ],
                    classification,
                    result,
                    "NOT_REQUIRED",
                )


            else:

                others += 1


                save_result(
                    message[
                        "message_id"
                    ],
                    classification,
                    result,
                    "NOT_REQUIRED",
                )


        except Exception as error:

            errors += 1


            print(
                "ERROR:",
                error
            )


            print(
                "Este correo queda pendiente "
                "para la siguiente ejecución."
            )


    # ========================================================
    # RESUMEN
    # ========================================================

    print()
    print(
        "================================"
    )

    print(
        "RESUMEN"
    )

    print(
        "================================"
    )


    print(
        f"Ofertas:              {offers}"
    )

    print(
        f"Necesidades:          {needs}"
    )

    print(
        f"Consultas:            {inquiries}"
    )

    print(
        f"Otros:                {others}"
    )

    print(
        f"Automáticos:          {automatic}"
    )

    print(
        f"Promociones:          {promotional}"
    )

    print(
        f"Publicados:           {published}"
    )

    print(
        f"Duplicados destino:   {duplicates}"
    )

    print(
        f"Errores:              {errors}"
    )


    print(
        "================================"
    )


if __name__ == "__main__":
    main()