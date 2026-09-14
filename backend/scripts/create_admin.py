"""Run from backend: python -m scripts.create_admin. No public registration."""

import asyncio
import getpass

from app.auth.security import password_hash
from app.config import Settings
from app.database import connect
from app.utils.documents import utcnow
from pydantic import EmailStr, TypeAdapter
from pymongo.errors import DuplicateKeyError, PyMongoError


async def main():
    name = input("Admin name: ").strip()
    email = str(TypeAdapter(EmailStr).validate_python(input("Admin email: ").strip())).lower()
    password = getpass.getpass("Password (12–256 characters): ")
    if not name or not 12 <= len(password) <= 256:
        raise ValueError("Name required; password must be 12–256 characters")
    if password != getpass.getpass("Confirm password: "):
        raise ValueError("Passwords do not match")
    client, db = await connect(Settings())
    try:
        now = utcnow()
        await db.users.insert_one(
            {
                "name": name,
                "email": email,
                "password_hash": password_hash.hash(password),
                "role": "admin",
                "created_at": now,
                "updated_at": now,
            }
        )
        print("Admin created. You can now log in.")
    except DuplicateKeyError:
        print("This email already exists. No account was modified.")
    finally:
        await client.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (ValueError, PyMongoError) as exc:
        raise SystemExit(
            f"Admin creation failed: {type(exc).__name__}. Check input and MongoDB."
        ) from None
