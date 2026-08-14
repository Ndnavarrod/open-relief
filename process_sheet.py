import os
import re
import json
import time
import sqlite3
import hashlib
import requests

from dotenv import load_dotenv


# ============================================================
# ENV
# ============================================================

load_dotenv()

SHEET_API_URL = os.getenv("SHEET_API_URL")
API_TOKEN = os.getenv("OPEN_RELIEF_API_TOKEN")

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
# HTTP RETRIES
# ============================================================

HTTP_MAX_ATTEMPTS = int(
    os.getenv(
        "HTTP_MAX_ATTEMPTS",
        "5",
    )
)

HTTP_RETRY_DELAYS = [
    2,
    5,
    10,
    20,
]


def request_with_retry(
    method,
    url,
    *,
    timeout=30,
    **kwargs,
):
    """
    Ejecuta una petición HTTP con reintentos para fallas transitorias
    de red/DNS, timeouts y respuestas 429/5xx.

    Esto es especialmente útil cuando Open Relief se ejecuta mediante
    el Programador de tareas y Windows presenta una falla DNS temporal.
    """

    last_error = None

    for attempt in range(
        1,
        HTTP_MAX_ATTEMPTS + 1,
    ):

        try:

            response = requests.request(
                method=method,
                url=url,
                timeout=timeout,
                **kwargs,
            )

            # Reintentar errores temporales del servidor o rate limiting.
            if (
                response.status_code == 429
                or
                500 <= response.status_code <= 599
            ):

                response.raise_for_status()

            return response

        except requests.RequestException as error:

            last_error = error

            if attempt >= HTTP_MAX_ATTEMPTS:
                break

            delay_index = min(
                attempt - 1,
                len(HTTP_RETRY_DELAYS) - 1,
            )

            delay = HTTP_RETRY_DELAYS[
                delay_index
            ]

            print(
                f"HTTP temporalmente no disponible "
                f"(intento {attempt}/{HTTP_MAX_ATTEMPTS}): "
                f"{error}"
            )

            print(
                f"Reintentando en {delay}s..."
            )

            time.sleep(delay)

    raise RuntimeError(
        "No fue posible completar la petición HTTP "
        f"después de {HTTP_MAX_ATTEMPTS} intentos. "
        f"Último error: {last_error}"
    ) from last_error


# ============================================================
# DATABASE
# ============================================================

def connect_db():

    conn = sqlite3.connect(DB_PATH)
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
                processed_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )


def already_processed(message_id):

    with connect_db() as conn:

        row = conn.execute(
            """
            SELECT 1
            FROM processed_messages
            WHERE message_id = ?
            """,
            (message_id,),
        ).fetchone()

        return row is not None


def save_result(
    message_id,
    classification,
    result,
    publish_status,
):

    with connect_db() as conn:

        conn.execute(
            """
            INSERT OR REPLACE INTO processed_messages (
                message_id,
                classification,
                result_json,
                publish_status,
                processed_at
            )
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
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
# API - GET INBOX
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

    response = request_with_retry(
        "GET",
        SHEET_API_URL,
        params={
            "token": API_TOKEN
        },
        timeout=30,
    )

    response.raise_for_status()

    data = response.json()

    if isinstance(data, dict):

        if data.get("ok") is False:
            raise RuntimeError(
                f"Error API: {data}"
            )

    if not isinstance(data, list):
        raise RuntimeError(
            "La API de Inbox no devolvió una lista."
        )

    return data


# ============================================================
# FILTROS PREVIOS
# ============================================================

def is_automatic_email(
    sender,
    subject,
):

    sender = (
        sender or ""
    ).lower()

    subject = (
        subject or ""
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
        value in sender
        for value in automatic_senders
    ):
        return True

    if any(
        value in subject
        for value in automatic_subjects
    ):
        return True

    return False


def is_promotional_email(
    sender,
    subject,
    body,
):

    sender = (
        sender or ""
    ).lower()

    subject = (
        subject or ""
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
# SCHEMA DE UN ITEM
# ============================================================

ITEM_SCHEMA = {

    "type": "object",

    "properties": {

        "tipo": {
            "type": "string",
            "enum": [
                "OFFER",
                "NEED",
                "INQUIRY",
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

    "additionalProperties": False,
}


# ============================================================
# SCHEMA PADRE
# ============================================================

JSON_SCHEMA = {

    "type": "object",

    "properties": {

        "items": {
            "type": "array",
            "items": ITEM_SCHEMA,
        },
    },

    "required": [
        "items"
    ],

    "additionalProperties": False,
}


# ============================================================
# PROMPT
# ============================================================

SYSTEM_PROMPT = """
Eres un sistema de extracción de información para
coordinación humanitaria.

IMPORTANTE:

UN CORREO PUEDE CONTENER CERO, UNA O VARIAS
NECESIDADES, OFERTAS Y CONSULTAS.

NO clasifiques el correo completo como una sola cosa.

Debes identificar cada elemento operativo independiente
y devolverlo dentro de "items".


============================================================
OFFER
============================================================

Un recurso, bien, servicio o capacidad que alguien
tiene disponible para ayudar.

Ejemplos:

"Tenemos 300 litros de agua disponibles."
=> un OFFER de agua.

"Podemos aportar 8 enfermeros."
=> un OFFER de enfermeros.


============================================================
NEED
============================================================

Un recurso, bien, servicio o capacidad que alguien
solicita o necesita.

Ejemplos:

"Necesitamos 40 mantas."
=> un NEED de mantas.

"Se requieren ingenieros estructurales."
=> un NEED de ingenieros estructurales.


============================================================
INQUIRY
============================================================

Una consulta relacionada con la coordinación humanitaria
que no constituye por sí misma una oferta o necesidad.

Ejemplo:

"¿Dónde podemos entregar las ayudas?"
=> un INQUIRY.


============================================================
MÚLTIPLES ITEMS
============================================================

Correo:

"Tenemos 300 litros de agua disponibles,
pero necesitamos 40 mantas y 15 colchonetas."

Debe generar TRES items:

1. OFFER
   recurso = agua
   cantidad = 300
   unidad = litros

2. NEED
   recurso = mantas
   cantidad = 40
   unidad = unidades

3. NEED
   recurso = colchonetas
   cantidad = 15
   unidad = unidades


Correo:

"Necesitamos 20 mantas en Quibdó y tenemos
50 kits de aseo disponibles en Tadó."

Debe generar:

NEED:
recurso = mantas
cantidad = 20
municipio = Quibdó

OFFER:
recurso = kits de aseo
cantidad = 50
municipio = Tadó


============================================================
SEPARACIÓN DE RECURSOS
============================================================

Si existen recursos diferentes, crea items diferentes.

Ejemplo:

"Necesitamos agua, mantas y alimentos."

NO crees:

recurso = "agua, mantas y alimentos"

Crea tres NEED independientes:

agua
mantas
alimentos


Si el mismo recurso aparece como una sola solicitud
con varias características, mantenlo como un solo item.


============================================================
CONTEXTO COMPARTIDO
============================================================

Puedes aplicar organización, contacto o ubicación a varios
items únicamente cuando el texto deje claro que ese dato
aplica a todos ellos.

Si diferentes items tienen ubicaciones distintas,
conserva la ubicación correspondiente en cada item.

NO inventes contexto.


============================================================
CORREOS REENVIADOS
============================================================

Si el correo contiene un mensaje reenviado, analiza también
el contenido del mensaje original.

El contacto operativo puede ser el remitente original
contenido en el correo reenviado.

No asumas que la persona que reenvió el mensaje es
necesariamente el contacto de la necesidad u oferta.


============================================================
CORREOS NO RELACIONADOS
============================================================

Si el correo no contiene:

- oferta humanitaria
- necesidad humanitaria
- consulta humanitaria

devuelve:

{
  "items": []
}


============================================================
REGLAS DE EXTRACCIÓN
============================================================

Nunca inventes información.

Si un dato no está explícitamente disponible:
null

No conviertas plural en cantidad 1.

Ejemplo:

"Tenemos enfermeros disponibles"

cantidad = null


No confundas una organización con una ubicación.

No inventes disponibilidad.

Disponibilidad sólo debe existir cuando haya una
referencia temporal explícita relacionada con ese item.

Ejemplos:

"hoy"
"desde mañana"
"hasta el viernes"
"durante tres días"


urgencia debe ser null.

La urgencia se valida posteriormente mediante reglas
determinísticas.

Devuelve únicamente JSON válido.
"""


# ============================================================
# OLLAMA
# ============================================================

def classify_message(message):

    prompt = f"""
{SYSTEM_PROMPT}


============================================================
REMITENTE DEL CORREO RECIBIDO
============================================================

{message.get("remitente", "")}


============================================================
ASUNTO
============================================================

{message.get("asunto", "")}


============================================================
CUERPO
============================================================

{(message.get("cuerpo") or "")[:15000]}


Devuelve únicamente JSON.
"""

    response = requests.post(
        OLLAMA_URL,
        json={
            "model": OLLAMA_MODEL,
            "prompt": prompt,
            "stream": False,
            "think": False,
            "keep_alive": "30m",
            "format": JSON_SCHEMA,
            "options": {
                "temperature": 0,
                "num_predict": 900,
                "num_ctx": 8192,
            },
        },
        timeout=300,
    )

    response.raise_for_status()

    data = response.json()

    parsed = json.loads(
        data["response"]
    )

    items = parsed.get(
        "items",
        [],
    )

    if not isinstance(
        items,
        list,
    ):
        raise RuntimeError(
            "Ollama devolvió 'items' con formato inválido."
        )

    return items


# ============================================================
# TEXTO ORIGINAL
# ============================================================

def get_original_text(message):

    return (
        f"{message.get('asunto') or ''}\n"
        f"{message.get('cuerpo') or ''}"
    )


# ============================================================
# CORRECCIONES
# ============================================================

def correct_quantity(
    item,
    original_text,
):

    quantity = item.get(
        "cantidad"
    )

    if quantity == 1:

        numbers = re.findall(
            r"\b\d+(?:[.,]\d+)?\b",
            original_text,
        )

        if not numbers:
            item["cantidad"] = None

    return item


def correct_location(item):

    location = (
        item.get(
            "ubicacion"
        )
        or ""
    ).strip()

    organization = (
        item.get(
            "organizacion"
        )
        or ""
    ).strip()

    organization_markers = [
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
        for marker in organization_markers
    ):

        if not organization:
            item[
                "organizacion"
            ] = location

        item[
            "ubicacion"
        ] = None

    return item


def correct_urgency(
    item,
    original_text,
):

    text = (
        original_text
        .lower()
    )

    critical_patterns = [
        "situación crítica",
        "situacion critica",
        "estado crítico",
        "estado critico",
        "riesgo vital",
        "riesgo de muerte",
        "prioridad crítica",
        "prioridad critica",
    ]

    high_patterns = [
        "urgente",
        "urgentemente",
        "alta prioridad",
        "prioridad alta",
    ]

    medium_patterns = [
        "prioridad media",
        "urgencia media",
    ]

    low_patterns = [
        "prioridad baja",
        "urgencia baja",
        "puede esperar",
        "no es urgente",
    ]

    if any(
        value in text
        for value in critical_patterns
    ):
        item["urgencia"] = "CRITICA"

    elif any(
        value in text
        for value in high_patterns
    ):
        item["urgencia"] = "ALTA"

    elif any(
        value in text
        for value in medium_patterns
    ):
        item["urgencia"] = "MEDIA"

    elif any(
        value in text
        for value in low_patterns
    ):
        item["urgencia"] = "BAJA"

    else:
        item["urgencia"] = None

    return item


def correct_availability(
    item,
    original_text,
):

    text = (
        original_text
        .lower()
    )

    patterns = [
        "hoy",
        "mañana",
        "manana",
        "desde mañana",
        "desde manana",
        "desde hoy",
        "esta tarde",
        "esta noche",
        "este fin de semana",
        "durante ",
        "a partir de ",
        "hasta el ",
        "hasta mañana",
        "hasta manana",
        "disponible hoy",
        "disponibles hoy",
        "disponible mañana",
        "disponibles mañana",
        "disponible manana",
        "disponibles manana",
        "disponible desde",
        "disponibles desde",
        "disponible hasta",
        "disponibles hasta",
    ]

    if not any(
        pattern in text
        for pattern in patterns
    ):
        item[
            "disponibilidad"
        ] = None

    return item


def postprocess_item(
    item,
    message,
):

    original_text = (
        get_original_text(
            message
        )
    )

    item = correct_quantity(
        item,
        original_text,
    )

    item = correct_location(
        item
    )

    item = correct_urgency(
        item,
        original_text,
    )

    item = correct_availability(
        item,
        original_text,
    )

    return item


# ============================================================
# ID ESTABLE DEL ITEM
# ============================================================

def normalize_id_value(value):

    if value is None:
        return ""

    return (
        str(value)
        .strip()
        .lower()
    )


def build_item_source_id(
    message_id,
    item,
):

    """
    No usamos únicamente #1, #2...

    Generamos un hash con el contenido operativo para que
    el identificador sea más estable si el modelo cambia
    el orden de los items en otra ejecución.
    """

    identity = "|".join([
        normalize_id_value(
            item.get("tipo")
        ),
        normalize_id_value(
            item.get("recurso")
        ),
        normalize_id_value(
            item.get("cantidad")
        ),
        normalize_id_value(
            item.get("unidad")
        ),
        normalize_id_value(
            item.get("municipio")
        ),
        normalize_id_value(
            item.get("ubicacion")
        ),
    ])

    digest = hashlib.sha256(
        identity.encode(
            "utf-8"
        )
    ).hexdigest()[:12]

    return (
        f"{message_id}#{digest}"
    )


# ============================================================
# PUBLICAR ITEM
# ============================================================

def publish_item(
    message,
    item,
):

    source_item_id = (
        build_item_source_id(
            message.get(
                "message_id"
            ),
            item,
        )
    )

    payload = {

        "tipo":
            item.get(
                "tipo"
            ),

        # ID único del registro operativo.
        "message_id":
            source_item_id,

        # Conservamos también el padre.
        "parent_message_id":
            message.get(
                "message_id"
            ),

        "fecha_recepcion":
            message.get(
                "fecha"
            ),

        "quien_registra":
            item.get(
                "contacto_nombre"
            )
            or message.get(
                "remitente"
            )
            or "",

        "departamento":
            item.get(
                "departamento"
            ),

        "municipio":
            item.get(
                "municipio"
            ),

        "direccion":
            item.get(
                "direccion"
            ),

        "organizacion":
            item.get(
                "organizacion"
            ),

        "contacto_nombre":
            item.get(
                "contacto_nombre"
            ),

        "contacto_email":
            item.get(
                "contacto_email"
            ),

        "contacto_telefono":
            item.get(
                "contacto_telefono"
            ),

        "recurso":
            item.get(
                "recurso"
            ),

        "cantidad":
            item.get(
                "cantidad"
            ),

        "unidad":
            item.get(
                "unidad"
            ),

        "descripcion":
            item.get(
                "descripcion"
            ),

        "urgencia":
            item.get(
                "urgencia"
            ),

        "disponibilidad":
            item.get(
                "disponibilidad"
            ),

        "disponibilidad_geografica":
            item.get(
                "ubicacion"
            ),

        "condiciones_entrega":
            item.get(
                "condiciones_entrega"
            ),

        "observaciones":
            (
                "Registro generado automáticamente "
                "por Open Relief a partir de correo."
            ),
    }

    response = request_with_retry(
        "POST",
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
            f"Error publicando item: {data}"
        )

    return (
        data,
        source_item_id,
    )


# ============================================================
# RESUMEN DE CLASIFICACIÓN DEL PADRE
# ============================================================

def parent_classification(items):

    types = {
        item.get("tipo")
        for item in items
    }

    if not items:
        return "OTHER"

    if (
        "OFFER" in types
        and
        "NEED" in types
    ):
        return "MIXED"

    if "NEED" in types:
        return "NEED"

    if "OFFER" in types:
        return "OFFER"

    if "INQUIRY" in types:
        return "INQUIRY"

    return "OTHER"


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

    parent_messages = 0
    mixed_messages = 0

    offers = 0
    needs = 0
    inquiries = 0
    others = 0

    automatic = 0
    promotional = 0

    published = 0
    duplicates = 0
    errors = 0


    # ========================================================
    # MENSAJES PADRE
    # ========================================================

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
        # AUTOMÁTICOS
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
                    "items": []
                },
                "NOT_REQUIRED",
            )

            automatic += 1

            print(
                "Resultado padre: AUTO_IGNORED"
            )

            continue


        # ====================================================
        # PROMOCIONES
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
                    "items": []
                },
                "NOT_REQUIRED",
            )

            promotional += 1

            print(
                "Resultado padre: PROMO_IGNORED"
            )

            continue


        # ====================================================
        # LLM
        # ====================================================

        try:

            start = time.time()

            items = classify_message(
                message
            )

            processed_items = []

            for item in items:

                item = postprocess_item(
                    item,
                    message,
                )

                processed_items.append(
                    item
                )

            items = processed_items

            duration = (
                time.time()
                -
                start
            )

            classification = (
                parent_classification(
                    items
                )
            )

            parent_messages += 1

            print(
                "Resultado padre:",
                classification
            )

            print(
                "Items encontrados:",
                len(items)
            )

            print(
                f"Tiempo LLM: "
                f"{duration:.2f}s"
            )


            # =================================================
            # SIN ITEMS
            # =================================================

            if not items:

                others += 1

                save_result(
                    message[
                        "message_id"
                    ],
                    "OTHER",
                    {
                        "items": []
                    },
                    "NOT_REQUIRED",
                )

                continue


            # =================================================
            # MOSTRAR ITEMS
            # =================================================

            for index, item in enumerate(
                items,
                start=1,
            ):

                print()
                print(
                    f"  Item {index}:"
                )

                print(
                    "  Tipo:",
                    item.get(
                        "tipo"
                    )
                )

                print(
                    "  Recurso:",
                    item.get(
                        "recurso"
                    )
                )

                print(
                    "  Cantidad:",
                    item.get(
                        "cantidad"
                    )
                )

                print(
                    "  Unidad:",
                    item.get(
                        "unidad"
                    )
                )

                print(
                    "  Municipio:",
                    item.get(
                        "municipio"
                    )
                )

                print(
                    "  Organización:",
                    item.get(
                        "organizacion"
                    )
                )


                # =============================================
                # OFFER / NEED → CONSOLIDADO
                # =============================================

                if item.get(
                    "tipo"
                ) in (
                    "OFFER",
                    "NEED",
                ):

                    publish_result, source_id = (
                        publish_item(
                            message,
                            item,
                        )
                    )

                    if publish_result.get(
                        "duplicate"
                    ):

                        duplicates += 1

                        print(
                            "  Consolidado: "
                            "YA EXISTÍA"
                        )

                    else:

                        published += 1

                        print(
                            "  Consolidado: "
                            "PUBLICADO ✅"
                        )

                    print(
                        "  ID Fuente:",
                        source_id
                    )

                    if item.get(
                        "tipo"
                    ) == "OFFER":

                        offers += 1

                    else:

                        needs += 1


                # =============================================
                # INQUIRY
                # =============================================

                elif item.get(
                    "tipo"
                ) == "INQUIRY":

                    inquiries += 1

                    print(
                        "  Consolidado: "
                        "NO REQUIERE PUBLICACIÓN"
                    )


            # =================================================
            # GUARDAR PADRE
            # =================================================

            if classification == "MIXED":
                mixed_messages += 1

            save_result(
                message[
                    "message_id"
                ],
                classification,
                {
                    "items":
                        items
                },
                "PUBLISHED",
            )


        except Exception as error:

            errors += 1

            print(
                "ERROR:",
                error
            )

            print(
                "El mensaje padre queda pendiente "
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
        f"Mensajes procesados:   {parent_messages}"
    )

    print(
        f"Mensajes mixtos:       {mixed_messages}"
    )

    print(
        f"Items OFFER:           {offers}"
    )

    print(
        f"Items NEED:            {needs}"
    )

    print(
        f"Items INQUIRY:         {inquiries}"
    )

    print(
        f"Mensajes sin items:    {others}"
    )

    print(
        f"Automáticos:           {automatic}"
    )

    print(
        f"Promociones:           {promotional}"
    )

    print(
        f"Publicados:            {published}"
    )

    print(
        f"Duplicados destino:    {duplicates}"
    )

    print(
        f"Errores:               {errors}"
    )

    print(
        "================================"
    )


if __name__ == "__main__":
    main()