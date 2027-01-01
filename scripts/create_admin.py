"""Create the built-in roles and the first administrator.

Usage: python -m scripts.create_admin --email admin@example.com
The password is read from ADMIN_PASSWORD, or prompted for.
"""

import argparse
import getpass
import os

from pydantic import SecretStr

from app.container import Container
from app.core.config import get_settings
from app.core.event_loop import run_async
from app.core.permissions import ADMIN_ROLE
from app.schemas.user import UserCreate
from app.services.user_service import UserService


async def main(email: str, name: str, password: str) -> None:
    container = Container(get_settings())
    try:
        async with container.unit_of_work() as uow:
            service = UserService(uow)
            await service.ensure_default_roles()
            if await service.users.get_by_email(email):
                await uow.commit()
                print(f"{email} already exists; roles are up to date")
                return
            data = UserCreate(
                email=email, full_name=name, password=SecretStr(password), role=ADMIN_ROLE
            )
            await service.create(data, actor_id=None)
            print(f"Created administrator {email}")
    finally:
        await container.aclose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", default="Administrator")
    args = parser.parse_args()
    secret = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Password (12+ characters): ")
    run_async(main(args.email, args.name, secret))
