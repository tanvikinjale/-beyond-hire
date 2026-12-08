"""Create a user from the command line:  python -m app.create_user"""
import getpass

from . import auth


def main():
    print("Create a Beyond Hire user")
    name = input("Name: ").strip()
    email = input("Email: ").strip()
    role = (input("Role [HR/Interviewer] (HR): ").strip() or "HR").title()
    role = "HR" if role.upper() == "HR" else "Interviewer"
    pw = getpass.getpass("Password (min 8 chars): ")
    u = auth.create_user(name, email, role, pw, must_change=False)
    print(f"Created {u['role']} user {u['email']}")


if __name__ == "__main__":
    main()
