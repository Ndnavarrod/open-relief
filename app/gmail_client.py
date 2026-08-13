import base64
import re

from email.utils import (
    parseaddr,
    parsedate_to_datetime,
)

from pathlib import Path

from google.auth.transport.requests import (
    Request,
)

from google.oauth2.credentials import (
    Credentials,
)

from google_auth_oauthlib.flow import (
    InstalledAppFlow,
)

from googleapiclient.discovery import (
    build,
)


SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly"
]


TOKEN_FILE = Path(
    "token.json"
)

CREDENTIALS_FILE = Path(
    "credentials.json"
)


# ============================================================
# AUTH
# ============================================================

def get_service():

    credentials = None

    if TOKEN_FILE.exists():

        credentials = (
            Credentials
            .from_authorized_user_file(
                str(TOKEN_FILE),
                SCOPES,
            )
        )


    if (
        not credentials
        or not credentials.valid
    ):

        if (
            credentials
            and credentials.expired
            and credentials.refresh_token
        ):

            credentials.refresh(
                Request()
            )

        else:

            if not CREDENTIALS_FILE.exists():

                raise FileNotFoundError(
                    "No existe credentials.json"
                )

            flow = (
                InstalledAppFlow
                .from_client_secrets_file(
                    str(CREDENTIALS_FILE),
                    SCOPES,
                )
            )

            credentials = (
                flow.run_local_server(
                    port=0
                )
            )


        TOKEN_FILE.write_text(
            credentials.to_json(),
            encoding="utf-8",
        )


    return build(
        "gmail",
        "v1",
        credentials=credentials,
    )


# ============================================================
# HEADERS
# ============================================================

def get_header(
    headers,
    name,
):

    for header in headers:

        if (
            header
            .get(
                "name",
                "",
            )
            .lower()
            ==
            name.lower()
        ):

            return header.get(
                "value",
                "",
            )

    return ""


# ============================================================
# BASE64
# ============================================================

def decode_body(
    data,
):

    if not data:
        return ""

    padding = (
        "="
        *
        (-len(data) % 4)
    )

    raw = (
        base64
        .urlsafe_b64decode(
            data + padding
        )
    )

    return raw.decode(
        "utf-8",
        errors="replace",
    )


# ============================================================
# LIMPIEZA HTML SIMPLE
# ============================================================

def strip_html(
    html,
):

    if not html:
        return ""

    text = re.sub(
        r"<br\s*/?>",
        "\n",
        html,
        flags=re.IGNORECASE,
    )

    text = re.sub(
        r"</p>",
        "\n",
        text,
        flags=re.IGNORECASE,
    )

    text = re.sub(
        r"<[^>]+>",
        " ",
        text,
    )

    text = (
        text
        .replace(
            "&nbsp;",
            " ",
        )
        .replace(
            "&amp;",
            "&",
        )
        .replace(
            "&lt;",
            "<",
        )
        .replace(
            "&gt;",
            ">",
        )
    )

    return text.strip()


# ============================================================
# BODY
# ============================================================

def extract_body(
    part,
):

    mime_type = (
        part.get(
            "mimeType",
            "",
        )
    )

    body = (
        part.get(
            "body",
            {},
        )
    )


    # -----------------------------------------
    # TEXTO PLANO
    # -----------------------------------------

    if mime_type == "text/plain":

        text = decode_body(
            body.get(
                "data"
            )
        )

        if text.strip():
            return text.strip()


    # -----------------------------------------
    # MULTIPART
    # -----------------------------------------

    parts = (
        part.get(
            "parts",
            []
        )
        or []
    )

    # primero intentamos text/plain

    for child in parts:

        if (
            child.get(
                "mimeType"
            )
            == "text/plain"
        ):

            text = extract_body(
                child
            )

            if text.strip():
                return text.strip()


    # después recorremos recursivamente

    for child in parts:

        text = extract_body(
            child
        )

        if text.strip():
            return text.strip()


    # -----------------------------------------
    # HTML FALLBACK
    # -----------------------------------------

    if mime_type == "text/html":

        html = decode_body(
            body.get(
                "data"
            )
        )

        return strip_html(
            html
        )


    return ""


# ============================================================
# SEARCH
# ============================================================

def search_messages(
    service,
    query: str,
    max_results: int = 500,
):

    messages = []

    page_token = None


    while True:

        remaining = (
            max_results
            -
            len(messages)
        )

        if remaining <= 0:
            break


        page_size = min(
            remaining,
            500,
        )


        request = (
            service
            .users()
            .messages()
            .list(
                userId="me",
                q=query,
                maxResults=page_size,
                pageToken=page_token,
            )
        )


        response = (
            request.execute()
        )


        messages.extend(
            response.get(
                "messages",
                [],
            )
        )


        page_token = (
            response.get(
                "nextPageToken"
            )
        )


        if not page_token:
            break


    return messages[
        :max_results
    ]


# ============================================================
# MESSAGE
# ============================================================

def get_message(
    service,
    message_id: str,
):

    response = (
        service
        .users()
        .messages()
        .get(
            userId="me",
            id=message_id,
            format="full",
        )
        .execute()
    )


    payload = response.get(
        "payload",
        {},
    )


    headers = payload.get(
        "headers",
        [],
    )


    from_value = get_header(
        headers,
        "From",
    )


    sender_name, sender_email = (
        parseaddr(
            from_value
        )
    )


    date_value = get_header(
        headers,
        "Date",
    )


    received_at = date_value


    if date_value:

        try:

            received_at = (
                parsedate_to_datetime(
                    date_value
                )
                .isoformat()
            )

        except Exception:

            pass


    body = extract_body(
        payload
    )


    return {
        "id":
            response["id"],

        "thread_id":
            response.get(
                "threadId"
            ),

        "sender_name":
            sender_name,

        "sender_email":
            sender_email,

        "subject":
            get_header(
                headers,
                "Subject",
            ),

        "received_at":
            received_at,

        "body":
            body,
    }