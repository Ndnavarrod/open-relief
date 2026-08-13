import sqlite3


DB_PATH = "relief.db"


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS messages (
                message_id TEXT PRIMARY KEY,

                thread_id TEXT,

                sender_name TEXT,
                sender_email TEXT,

                subject TEXT,
                body TEXT,

                received_at TEXT,

                source TEXT DEFAULT 'EMAIL',

                classification TEXT,

                processing_status TEXT,

                error TEXT,

                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            );


            CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,

                message_id TEXT NOT NULL,

                report_type TEXT NOT NULL,

                description TEXT,

                resource TEXT,

                quantity REAL,

                unit TEXT,

                location TEXT,

                organization TEXT,

                contact_name TEXT,
                contact_email TEXT,
                contact_phone TEXT,

                availability TEXT,

                urgency TEXT,

                created_at TEXT DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY(message_id)
                    REFERENCES messages(message_id)
            );
            """
        )


def already_processed(message_id: str) -> bool:
    with connect() as conn:
        row = conn.execute(
            """
            SELECT 1
            FROM messages
            WHERE message_id = ?
            """,
            (message_id,),
        ).fetchone()

        return row is not None


def save_ignored_message(
    message: dict,
    classification: str,
):
    with connect() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO messages (
                message_id,
                thread_id,
                sender_name,
                sender_email,
                subject,
                body,
                received_at,
                source,
                classification,
                processing_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                message["id"],
                message.get("thread_id"),
                message.get("sender_name"),
                message.get("sender_email"),
                message.get("subject"),
                message.get("body"),
                message.get("received_at"),
                "EMAIL",
                classification,
                "IGNORED",
            ),
        )


def save_report(
    message: dict,
    report: dict,
):
    with connect() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO messages (
                message_id,
                thread_id,
                sender_name,
                sender_email,
                subject,
                body,
                received_at,
                source,
                classification,
                processing_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                message["id"],
                message.get("thread_id"),
                message.get("sender_name"),
                message.get("sender_email"),
                message.get("subject"),
                message.get("body"),
                message.get("received_at"),
                "EMAIL",
                report["tipo"],
                "PROCESSED",
            ),
        )

        conn.execute(
            """
            INSERT INTO reports (
                message_id,
                report_type,
                description,
                resource,
                quantity,
                unit,
                location,
                organization,
                contact_name,
                contact_email,
                contact_phone,
                availability,
                urgency
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                message["id"],
                report["tipo"],
                report.get("descripcion"),
                report.get("recurso"),
                report.get("cantidad"),
                report.get("unidad"),
                report.get("ubicacion"),
                report.get("organizacion"),
                report.get("contacto_nombre"),
                report.get("contacto_email"),
                report.get("contacto_telefono"),
                report.get("disponibilidad"),
                report.get("urgencia"),
            ),
        )


def save_error(
    message: dict,
    error,
):
    with connect() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO messages (
                message_id,
                thread_id,
                sender_name,
                sender_email,
                subject,
                body,
                received_at,
                source,
                classification,
                processing_status,
                error
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                message["id"],
                message.get("thread_id"),
                message.get("sender_name"),
                message.get("sender_email"),
                message.get("subject"),
                message.get("body"),
                message.get("received_at"),
                "EMAIL",
                "ERROR",
                "ERROR",
                str(error),
            ),
        )


def get_summary():
    with connect() as conn:
        return conn.execute(
            """
            SELECT
                classification,
                COUNT(*) AS total
            FROM messages
            GROUP BY classification
            ORDER BY classification
            """
        ).fetchall()


def get_reports():
    with connect() as conn:
        return conn.execute(
            """
            SELECT
                reports.*,

                messages.sender_name,
                messages.sender_email,
                messages.subject,
                messages.received_at

            FROM reports

            JOIN messages
                ON reports.message_id =
                   messages.message_id

            ORDER BY reports.id DESC
            """
        ).fetchall()