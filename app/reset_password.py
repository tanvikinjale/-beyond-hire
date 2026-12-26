"""Set a new password from the command line, for an HR Admin who forgot theirs:  python -m app.reset_password"""
import getpass

from . import auth


def main():
    email = input("Email: ").strip()
    u = auth.get_user_by_email(email)
    if not u:
        raise SystemExit("There is no account with that email")
    auth.set_password(u["id"], getpass.getpass("New password (min 8 chars): "))
    print(f"Password changed for {u['email']}. They were signed out everywhere.")


if __name__ == "__main__":
    main()
