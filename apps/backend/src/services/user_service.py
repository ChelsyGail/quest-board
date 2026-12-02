from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime

from database.connection import create_database_engine
from models.users import AttendanceVisibility
from models.users import UserCreate
from models.users import UserRole
from models.users import UserUpdate
from pwdlib import PasswordHash
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from utilities.display_name import format_display_name
from utilities.settings import DatabaseSettings

logger = logging.getLogger(__name__)

USER_COLUMNS = """
    user_id, email, name, first_name, last_name, roles, attendance_visibility,
    created_at, updated_at
"""


class UserNotFoundError(Exception):
    pass


class DuplicateUserEmailError(Exception):
    pass


@dataclass(frozen=True)
class UserRecord:
    user_id: int
    email: str
    name: str
    first_name: str | None
    last_name: str | None
    roles: tuple[UserRole, ...]
    attendance_visibility: AttendanceVisibility
    created_at: datetime
    updated_at: datetime

    @property
    def display_name(self) -> str:
        return format_display_name(self.name, self.first_name, self.last_name)


@dataclass(frozen=True)
class UserCredentials:
    record: UserRecord
    password_hash: str


class UserService:
    def __init__(self, settings: DatabaseSettings):
        self.engine = create_database_engine(settings)
        self.password_hash = PasswordHash.recommended()

    def create_user(self, user: UserCreate) -> UserRecord:
        logger.info("Creating user", extra={"email": str(user.email)})
        password_hash = self.password_hash.hash(user.password)
        # roles = self._serialize_roles(user.roles)

        try:
            with self.engine.begin() as connection:
                result = connection.execute(
                    text("""
                        INSERT INTO users
                            (email, name, first_name, last_name, password_hash)
                        VALUES
                            (:email, :name, :first_name, :last_name, :password_hash)
                        """),
                    {
                        "email": str(user.email),
                        "name": user.name,
                        "first_name": user.first_name,
                        "last_name": user.last_name,
                        "password_hash": password_hash,
                        # "roles": roles,
                    },
                )
                user_id = result.lastrowid
                row = self._load_user(connection, user_id)
        except IntegrityError as error:
            logger.warning(
                "User email already exists", extra={"email": str(user.email)}
            )
            raise DuplicateUserEmailError from error
        except Exception:
            logger.exception("Failed to create user", extra={"email": str(user.email)})
            raise

        logger.info("Created user", extra={"user_id": user_id})
        return self._to_record(row)

    def update_user(self, user_id: int, update: UserUpdate) -> UserRecord:
        changes = update.model_dump(exclude_unset=True)
        if "email" in changes:
            changes["email"] = str(changes["email"])
        if "password" in changes:
            changes["password_hash"] = self.password_hash.hash(changes.pop("password"))
        if "attendance_visibility" in changes:
            changes["attendance_visibility"] = changes["attendance_visibility"].value
        # if "roles" in changes:
        #   changes["roles"] = self._serialize_roles(changes["roles"])

        assignments = [f"{field} = :{field}" for field in changes]
        assignments.append("updated_at = CURRENT_TIMESTAMP(6)")
        parameters = {**changes, "user_id": user_id}
        logger.info(
            "Updating user", extra={"user_id": user_id, "fields": sorted(changes)}
        )

        try:
            with self.engine.begin() as connection:
                result = connection.execute(
                    text(f"""
                        UPDATE users
                        SET {", ".join(assignments)}
                        WHERE user_id = :user_id AND deleted_at IS NULL
                        """),
                    parameters,
                )
                if result.rowcount == 0:
                    raise UserNotFoundError
                row = self._load_user(connection, user_id)
        except IntegrityError as error:
            logger.warning("Updated email already exists", extra={"user_id": user_id})
            raise DuplicateUserEmailError from error
        except UserNotFoundError:
            logger.info("User not found for update", extra={"user_id": user_id})
            raise
        except Exception:
            logger.exception("Failed to update user", extra={"user_id": user_id})
            raise

        logger.info("Updated user", extra={"user_id": user_id})
        return self._to_record(row)

    def get_user(self, user_id: int) -> UserRecord:
        with self.engine.connect() as connection:
            row = self._find_user(connection, user_id)
        if row is None:
            raise UserNotFoundError
        return self._to_record(row)

    def get_credentials_by_email(self, email: str) -> UserCredentials | None:
        with self.engine.connect() as connection:
            row = connection.execute(
                text(f"""
                    SELECT {USER_COLUMNS}, password_hash
                    FROM users
                    WHERE email = :email AND deleted_at IS NULL
                    """),
                {"email": email},
            ).one_or_none()
        if row is None:
            return None
        return UserCredentials(
            record=self._to_record(row), password_hash=row.password_hash
        )

    def verify_password(self, password: str, password_hash: str) -> bool:
        return self.password_hash.verify(password, password_hash)

    def ensure_user_with_roles(
        self,
        *,
        email: str,
        name: str,
        password: str,
        roles: str,
        first_name: str | None = None,
        last_name: str | None = None,
    ) -> UserRecord:
        """Create or update a user with an explicit role CSV and password hash.

        Intended for guarded local tooling (e.g. classroom presentation seed).
        Does not go through UserCreate password length rules — callers must
        only use this for explicitly allow-listed demo accounts.
        """
        password_hash = self.password_hash.hash(password)
        with self.engine.begin() as connection:
            existing = connection.execute(
                text("""
                    SELECT user_id FROM users
                    WHERE email = :email AND deleted_at IS NULL
                    """),
                {"email": email},
            ).one_or_none()
            if existing is None:
                result = connection.execute(
                    text("""
                        INSERT INTO users
                            (email, name, first_name, last_name, password_hash, roles)
                        VALUES
                            (:email, :name, :first_name, :last_name, :password_hash, :roles)
                        """),
                    {
                        "email": email,
                        "name": name,
                        "first_name": first_name,
                        "last_name": last_name,
                        "password_hash": password_hash,
                        "roles": roles,
                    },
                )
                user_id = result.lastrowid
            else:
                user_id = existing.user_id
                connection.execute(
                    text("""
                        UPDATE users
                        SET name = :name,
                            first_name = COALESCE(:first_name, first_name),
                            last_name = COALESCE(:last_name, last_name),
                            password_hash = :password_hash,
                            roles = :roles,
                            updated_at = CURRENT_TIMESTAMP(6)
                        WHERE user_id = :user_id AND deleted_at IS NULL
                        """),
                    {
                        "user_id": user_id,
                        "name": name,
                        "first_name": first_name,
                        "last_name": last_name,
                        "password_hash": password_hash,
                        "roles": roles,
                    },
                )
            row = self._load_user(connection, user_id)
        return self._to_record(row)

    @staticmethod
    def _find_user(connection, user_id: int):
        return connection.execute(
            text(f"""
                SELECT {USER_COLUMNS}
                FROM users
                WHERE user_id = :user_id AND deleted_at IS NULL
                """),
            {"user_id": user_id},
        ).one_or_none()

    @staticmethod
    def _load_user(connection, user_id: int):
        return connection.execute(
            text(f"""
                SELECT {USER_COLUMNS}
                FROM users
                WHERE user_id = :user_id AND deleted_at IS NULL
                """),
            {"user_id": user_id},
        ).one()

    @staticmethod
    def _serialize_roles(roles: set[UserRole]) -> str:
        return ",".join(sorted(role.value for role in roles))

    @staticmethod
    def _to_record(row) -> UserRecord:
        return UserRecord(
            user_id=row.user_id,
            email=row.email,
            name=row.name,
            first_name=row.first_name,
            last_name=row.last_name,
            roles=tuple(UserRole(role) for role in row.roles.split(",")),
            attendance_visibility=AttendanceVisibility(row.attendance_visibility),
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
