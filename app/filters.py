# ============================================================
# OPEN RELIEF
# Filtros previos al procesamiento con LLM
# ============================================================


def is_automatic_email(
    sender: str | None,
    subject: str | None,
) -> bool:
    """
    Detecta correos automáticos obvios que no necesitan
    ser enviados al LLM.

    Ejemplos:
    - Postmaster
    - Mailer daemon
    - Rebotes
    - Respuestas automáticas
    - Out of office
    """

    sender = (sender or "").lower().strip()
    subject = (subject or "").lower().strip()

    # --------------------------------------------------------
    # REMITENTES AUTOMÁTICOS
    # --------------------------------------------------------

    automatic_senders = [
        "mailer-daemon",
        "mailer_daemon",
        "postmaster",
        "no-reply",
        "noreply",
        "donotreply",
        "do-not-reply",
    ]

    # --------------------------------------------------------
    # ASUNTOS AUTOMÁTICOS
    # --------------------------------------------------------

    automatic_subjects = [
        "delivery status notification",
        "undeliverable",
        "mail delivery failed",
        "delivery failure",
        "failure notice",
        "automatic reply",
        "automatic response",
        "respuesta automática",
        "respuesta automatica",
        "fuera de la oficina",
        "out of office",
    ]

    # --------------------------------------------------------
    # VALIDAR REMITENTE
    # --------------------------------------------------------

    if any(
        value in sender
        for value in automatic_senders
    ):
        return True

    # --------------------------------------------------------
    # VALIDAR ASUNTO
    # --------------------------------------------------------

    if any(
        value in subject
        for value in automatic_subjects
    ):
        return True

    return False