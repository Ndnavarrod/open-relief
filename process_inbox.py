import os
import time
import traceback

from datetime import (
    datetime,
    timedelta,
    timezone,
)

from dotenv import (
    load_dotenv,
)


# ============================================================
# LOAD ENV PRIMERO
# ============================================================

load_dotenv()


from app.db import (
    init_db,
    already_processed,
    save_ignored_message,
    save_report,
    save_error,
    get_summary,
)

from app.gmail_client import (
    get_service,
    search_messages,
    get_message,
)

from app.filters import (
    is_automatic_email,
)

from app.llm import (
    classify_email,
)


# ============================================================
# QUERY
# ============================================================

def build_gmail_query():

    lookback_hours = int(
        os.getenv(
            "LOOKBACK_HOURS",
            "3",
        )
    )


    since = (
        datetime.now(
            timezone.utc
        )
        -
        timedelta(
            hours=lookback_hours
        )
    )


    timestamp = int(
        since.timestamp()
    )


    # TODOS los correos de la ventana,
    # excepto spam y papelera.

    return (
        f"after:{timestamp} "
        f"-in:spam "
        f"-in:trash"
    )


# ============================================================
# MAIN
# ============================================================

def main():

    init_db()


    max_messages = int(
        os.getenv(
            "MAX_MESSAGES",
            "500",
        )
    )


    query = (
        build_gmail_query()
    )


    print()
    print(
        "========================================"
    )

    print(
        "OPEN RELIEF - GMAIL INGESTION"
    )

    print(
        "========================================"
    )

    print()


    print(
        f"Modelo: "
        f"{os.getenv('OLLAMA_MODEL')}"
    )


    print(
        f"Ventana: "
        f"{os.getenv('LOOKBACK_HOURS')} horas"
    )


    print(
        f"Query: {query}"
    )


    print()


    # ========================================================
    # GMAIL
    # ========================================================

    service = (
        get_service()
    )


    references = (
        search_messages(
            service,
            query=query,
            max_results=max_messages,
        )
    )


    found = len(
        references
    )


    new_count = 0

    processed = 0

    needs = 0

    offers = 0

    inquiries = 0

    others = 0

    auto_ignored = 0

    errors = 0


    # ========================================================
    # PROCESS
    # ========================================================

    for ref in references:

        message_id = (
            ref["id"]
        )


        if already_processed(
            message_id
        ):

            continue


        new_count += 1


        message = None


        try:

            message = (
                get_message(
                    service,
                    message_id,
                )
            )


            print()
            print(
                "----------------------------------------"
            )


            print(
                f"De: "
                f"{message['sender_name']} "
                f"<{message['sender_email']}>"
            )


            print(
                f"Asunto: "
                f"{message['subject']}"
            )


            # =================================================
            # FILTRO AUTOMÁTICO
            # =================================================

            if (
                is_automatic_email(
                    message[
                        "sender_email"
                    ],
                    message[
                        "subject"
                    ],
                )
            ):

                save_ignored_message(
                    message,
                    "AUTO_IGNORED",
                )


                auto_ignored += 1


                print(
                    "Resultado: "
                    "AUTO_IGNORED"
                )


                continue


            # =================================================
            # LLM
            # =================================================

            start = time.time()


            report, metadata = (
                classify_email(
                    subject=message[
                        "subject"
                    ],

                    sender_name=message[
                        "sender_name"
                    ],

                    sender_email=message[
                        "sender_email"
                    ],

                    body=message[
                        "body"
                    ],
                )
            )


            duration = (
                time.time()
                -
                start
            )


            save_report(
                message,
                report,
            )


            classification = (
                report[
                    "tipo"
                ]
            )


            processed += 1


            if classification == "NEED":

                needs += 1


            elif classification == "OFFER":

                offers += 1


            elif classification == "INQUIRY":

                inquiries += 1


            elif classification == "OTHER":

                others += 1


            print(
                f"Resultado: "
                f"{classification}"
            )


            print(
                f"Recurso: "
                f"{report.get('recurso')}"
            )


            print(
                f"Cantidad: "
                f"{report.get('cantidad')}"
            )


            print(
                f"Ubicación: "
                f"{report.get('ubicacion')}"
            )


            print(
                f"Organización: "
                f"{report.get('organizacion')}"
            )


            print(
                f"Contacto: "
                f"{report.get('contacto_nombre')} "
                f"<{report.get('contacto_email')}>"
            )


            print(
                f"Urgencia: "
                f"{report.get('urgencia')}"
            )


            print(
                f"Tiempo LLM: "
                f"{duration:.2f}s"
            )


        except Exception as error:

            errors += 1


            print()
            print(
                f"ERROR en "
                f"{message_id}:"
            )


            print(
                error
            )


            traceback.print_exc()


            if message:

                try:

                    save_error(
                        message,
                        error,
                    )

                except Exception:

                    pass


    # ========================================================
    # SUMMARY
    # ========================================================

    print()
    print(
        "========================================"
    )

    print(
        "RESUMEN DE EJECUCIÓN"
    )

    print(
        "========================================"
    )


    print(
        f"Correos encontrados:       "
        f"{found}"
    )


    print(
        f"Nuevos:                    "
        f"{new_count}"
    )


    print(
        f"Procesados con LLM:         "
        f"{processed}"
    )


    print(
        f"Necesidades:                "
        f"{needs}"
    )


    print(
        f"Ofertas:                    "
        f"{offers}"
    )


    print(
        f"Consultas:                  "
        f"{inquiries}"
    )


    print(
        f"Otros:                      "
        f"{others}"
    )


    print(
        f"Automáticos ignorados:      "
        f"{auto_ignored}"
    )


    print(
        f"Errores:                    "
        f"{errors}"
    )


    print()
    print(
        "Base: relief.db"
    )


    print(
        "========================================"
    )


    # ========================================================
    # HISTÓRICO SQLITE
    # ========================================================

    print()
    print(
        "HISTÓRICO:"
    )


    for row in get_summary():

        print(
            f"  "
            f"{row['classification']}: "
            f"{row['total']}"
        )


# ============================================================
# START
# ============================================================

if __name__ == "__main__":
    main()