"""Create a user from the command line:  python -m app.cli.create_user"""
import getpass

from ..services import accounts
from ..services.errors import Refused


def main():
    print("Create a Beyond Hire user")
    name = input("Name: ").strip()
    email = input("Email: ").strip()
    answer = input("Role [HR Admin/HR/Interviewer] (HR Admin): ").strip() or accounts.ADMIN
    role = {r.lower(): r for r in accounts.ROLES}.get(answer.lower())
    if not role:
        raise SystemExit("Role must be HR Admin, HR or Interviewer")
    pw = getpass.getpass("Password (min 8 chars): ")
    try:
        u = accounts.create_user(name, email, role, pw, must_change=False)
    except Refused as e:
        raise SystemExit(str(e))
    print(f"Created {u['role']} user {u['email']}")


if __name__ == "__main__":
    main()
