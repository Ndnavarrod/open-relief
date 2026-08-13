from app.gmail_auth import get_gmail_service


def main():

    print()
    print("==============================")
    print("OPEN RELIEF")
    print("==============================")
    print()
    print("Conectando con Google...")
    print()

    service = get_gmail_service()

    profile = (
        service.users()
        .getProfile(
            userId="me"
        )
        .execute()
    )

    print()
    print("✅ Gmail conectado correctamente")
    print()
    print(
        "Cuenta:",
        profile.get("emailAddress")
    )


if __name__ == "__main__":
    main()