"""Set a new password from the command line, for an HR Admin who forgot theirs:  python -m app.cli.reset_password"""
import getpass

from ..services import accounts
from ..services.errors import Refused


def main():
    email = input("Email: ").strip()
    u = accounts.get_user_by_email(email)
    if not u:
        raise SystemExit("There is no account with that email")
    try:
        accounts.set_password(u["id"], getpass.getpass("New password (min 8 chars): "))
    except Refused as e:
        raise SystemExit(str(e))
    print(f"Password changed for {u['email']}. They were signed out everywhere.")


if __name__ == "__main__":
    main()
