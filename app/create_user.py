"""Create a user from the command line:  python -m app.create_user"""
import getpass

from . import auth


def main():
    print("Create a Beyond Hire user")
    name = input("Name: ").strip()
    email = input("Email: ").strip()
    answer = input("Role [HR Admin/HR/Interviewer] (HR Admin): ").strip() or auth.ADMIN
    role = {r.lower(): r for r in auth.ROLES}.get(answer.lower())
    if not role:
        raise SystemExit("Role must be HR Admin, HR or Interviewer")
    pw = getpass.getpass("Password (min 8 chars): ")
    u = auth.create_user(name, email, role, pw, must_change=False)
    print(f"Created {u['role']} user {u['email']}")


if __name__ == "__main__":
    main()
