from fastapi import Depends
from app.core.dependencies import get_db
from app.models.user import User
from sqlalchemy import select, delete, and_
from sqlalchemy.dialects.postgresql import insert
from app.models.batch import Batch
from app.models.user import Permission, BatchUserPermission
from app.exceptions import UserNotFoundError
from app.schemas.user.user import (
    BatchPermissionUpdate,
    BatchPermissionRequest,
    UserBatchPermissions,
    UserBatchPermissionsItem,
    UserPermissionsQueryRow,
)
from app.domain.enums.user import UserPermission


class BatchMembershipRepository:
    def __init__(self, db=Depends(get_db)):
        self.db = db

    async def bulk_add_membership(
        self, batch: Batch, permission_requests: list[BatchPermissionRequest]
    ) -> int:
        user_ids = {req.user_id for req in permission_requests}
        if not user_ids:
            return 0
        # check user_ids exist

        result = await self.db.execute(select(User).where(User.id.in_(user_ids)))
        found_users = result.scalars().all()
        found_ids = {user.id for user in found_users}

        missing_ids = user_ids - found_ids

        if missing_ids:
            raise UserNotFoundError(next(iter(missing_ids)))

        permission_names = [
            perm.value for req in permission_requests for perm in req.permissions
        ]
        result = await self.db.execute(
            select(Permission).where(Permission.name.in_(permission_names))
        )
        db_permissions = list(result.scalars().all())
        perm_name_to_id_map = {db_perm.name: db_perm.id for db_perm in db_permissions}

        rows_to_insert = []
        seen = set()
        for req in permission_requests:
            for perm in req.permissions:
                dedupe_key = (req.user_id, perm.value)
                if dedupe_key in seen:
                    continue
                seen.add(dedupe_key)
                new_row = {
                    "user_id": req.user_id,
                    "batch_id": batch.id,
                    "permission_id": perm_name_to_id_map[perm.value],
                }
                rows_to_insert.append(new_row)
        inserted_count = 0
        if rows_to_insert:
            statement = (
                insert(BatchUserPermission)
                .values(rows_to_insert)
                .on_conflict_do_nothing(
                    index_elements=[
                        BatchUserPermission.batch_id,
                        BatchUserPermission.user_id,
                        BatchUserPermission.permission_id,
                    ]
                )
            )
            result = await self.db.execute(statement)
            inserted_count = result.rowcount or 0
        await self.db.commit()
        return inserted_count

    async def set_user_batch_permissions(
        self,
        user_id: int,
        batch_id: int,
        permissions: list[UserPermission],
        auto_commit: bool = True,
    ) -> bool:
        user = await self.db.get(User, user_id)
        batch = await self.db.get(Batch, batch_id)

        if not user or not batch:
            return False

        await self.db.execute(
            delete(BatchUserPermission).where(
                and_(
                    BatchUserPermission.user_id == user_id,
                    BatchUserPermission.batch_id == batch_id,
                )
            )
        )

        if permissions:
            permission_names = [perm.value for perm in permissions]
            result = await self.db.execute(
                select(Permission).where(Permission.name.in_(permission_names))
            )
            db_permissions = list(result.scalars().all())

            links = [
                BatchUserPermission(
                    user_id=user_id, batch_id=batch_id, permission_id=perm.id
                )
                for perm in db_permissions
            ]
            for link in links:
                self.db.add(link)

        if auto_commit:
            await self.db.commit()
        return True

    async def replace_user_batch_permissions(
        self, user_id: int, batch_permissions: list[BatchPermissionUpdate]
    ) -> bool:
        user = await self.db.get(User, user_id)
        if not user:
            return False

        batch_ids = {item.batch_id for item in batch_permissions}
        if batch_ids:
            result = await self.db.execute(select(Batch.id).where(Batch.id.in_(batch_ids)))
            found_batch_ids = set(result.scalars().all())
            if batch_ids != found_batch_ids:
                return False

        permission_names = {
            permission.value
            for item in batch_permissions
            for permission in item.permissions
        }
        permission_name_to_id: dict[str, int] = {}
        if permission_names:
            result = await self.db.execute(
                select(Permission.id, Permission.name).where(
                    Permission.name.in_(permission_names)
                )
            )
            permission_name_to_id = {name: permission_id for permission_id, name in result.all()}

        await self.db.execute(
            delete(BatchUserPermission).where(BatchUserPermission.user_id == user_id)
        )

        links_to_insert = []
        seen = set()
        for item in batch_permissions:
            for permission in item.permissions:
                dedupe_key = (item.batch_id, permission.value)
                if dedupe_key in seen:
                    continue
                seen.add(dedupe_key)
                links_to_insert.append(
                    BatchUserPermission(
                        user_id=user_id,
                        batch_id=item.batch_id,
                        permission_id=permission_name_to_id[permission.value],
                    )
                )

        for link in links_to_insert:
            self.db.add(link)

        await self.db.commit()
        return True

    async def bulk_update_membership(
        self, batch: Batch, permission_requests: list[BatchPermissionRequest]
    ) -> int:
        user_ids = {req.user_id for req in permission_requests}
        if not user_ids:
            return 0

        result = await self.db.execute(select(User.id).where(User.id.in_(user_ids)))
        found_ids = set(result.scalars().all())
        missing_ids = user_ids - found_ids
        if missing_ids:
            raise UserNotFoundError(next(iter(missing_ids)))

        permission_names = {
            perm.value for req in permission_requests for perm in req.permissions
        }
        perm_name_to_id_map: dict[str, int] = {}
        if permission_names:
            result = await self.db.execute(
                select(Permission.id, Permission.name).where(
                    Permission.name.in_(permission_names)
                )
            )
            perm_name_to_id_map = {name: perm_id for perm_id, name in result.all()}

        await self.db.execute(
            delete(BatchUserPermission).where(
                and_(
                    BatchUserPermission.batch_id == batch.id,
                    BatchUserPermission.user_id.in_(user_ids),
                )
            )
        )

        rows_to_insert = []
        seen = set()
        for req in permission_requests:
            for perm in req.permissions:
                dedupe_key = (req.user_id, perm.value)
                if dedupe_key in seen:
                    continue
                seen.add(dedupe_key)
                rows_to_insert.append(
                    {
                        "user_id": req.user_id,
                        "batch_id": batch.id,
                        "permission_id": perm_name_to_id_map[perm.value],
                    }
                )

        inserted_count = 0
        if rows_to_insert:
            statement = (
                insert(BatchUserPermission)
                .values(rows_to_insert)
                .on_conflict_do_nothing(
                    index_elements=[
                        BatchUserPermission.batch_id,
                        BatchUserPermission.user_id,
                        BatchUserPermission.permission_id,
                    ]
                )
            )
            result = await self.db.execute(statement)
            inserted_count = result.rowcount or 0

        await self.db.commit()
        return inserted_count

    async def bulk_delete_membership(self, batch: Batch, user_ids: list[int]) -> int:
        user_id_set = set(user_ids)
        if not user_id_set:
            return 0

        result = await self.db.execute(select(User.id).where(User.id.in_(user_id_set)))
        found_ids = set(result.scalars().all())
        missing_ids = user_id_set - found_ids
        if missing_ids:
            raise UserNotFoundError(next(iter(missing_ids)))

        result = await self.db.execute(
            delete(BatchUserPermission).where(
                and_(
                    BatchUserPermission.batch_id == batch.id,
                    BatchUserPermission.user_id.in_(user_id_set),
                )
            )
        )
        await self.db.commit()
        return result.rowcount or 0


    async def get_users_with_permissions(
        self, batch_id: int | None = None
    ) -> list[UserPermissionsQueryRow]:
        query = (
            select(
                User.id.label("user_id"),
                User.full_name,
                User.email,
                User.role,
                Batch.id.label("batch_id"),
                Batch.name.label("batch_name"),
                Batch.description,
                Permission.name.label("permission"),
            )
            .select_from(User)
            .outerjoin(BatchUserPermission, BatchUserPermission.user_id == User.id)
            .outerjoin(Batch, Batch.id == BatchUserPermission.batch_id)
            .outerjoin(Permission, Permission.id == BatchUserPermission.permission_id)
            .order_by(User.id, Batch.id)
        )
        if batch_id is not None:
            query = query.where(Batch.id == batch_id)
        result = await self.db.execute(query)
        return [
            UserPermissionsQueryRow.model_validate(row)
            for row in result.mappings().all()
        ]

    async def get_user_batch_permissions_grouped(
        self, user_id: int
    ) -> dict[int, UserBatchPermissionsItem]:
        result = await self.db.execute(
            select(BatchUserPermission, Batch, Permission)
            .join(Batch, Batch.id == BatchUserPermission.batch_id)
            .join(Permission, Permission.id == BatchUserPermission.permission_id)
            .where(BatchUserPermission.user_id == user_id)
            .order_by(Batch.id)
        )
        rows = result.all()

        grouped: dict[int, dict] = {}
        for _, batch, permission in rows:
            if batch.id not in grouped:
                grouped[batch.id] = {
                    "batch_id": batch.id,
                    "batch_name": batch.name,
                    "description": batch.description,
                    "permissions": [],
                }
            grouped[batch.id]["permissions"].append(permission.name)

        return {
            item["batch_id"]: UserBatchPermissionsItem(
                batch_id=item["batch_id"],
                batch_name=item["batch_name"],
                description=item["description"],
                permissions=item["permissions"],
            )
            for item in grouped.values()
        }

    async def get_user_batches_permissions(
        self, user_id: int, batch_ids: list[int]
    ) -> dict[int, list[UserPermission]]:
        result = await self.db.execute(
            select(BatchUserPermission, Permission)
            .join(Permission, Permission.id == BatchUserPermission.permission_id)
            .where(
                and_(
                    BatchUserPermission.user_id == user_id,
                    BatchUserPermission.batch_id.in_(batch_ids),
                )
            )
        )
        rows = result.all()
        grouped = {}
        for batch_user_perm, permission in rows:
            if batch_user_perm.batch_id not in grouped:
                grouped[batch_user_perm.batch_id] = []
            grouped[batch_user_perm.batch_id].append(UserPermission(permission.name))
        return grouped

    async def has_user_batch_permission(
        self, user_id: int, batch_id: int, required: UserPermission
    ) -> bool:
        result = await self.db.execute(
            select(BatchUserPermission)
            .join(Permission, Permission.id == BatchUserPermission.permission_id)
            .where(
                and_(
                    BatchUserPermission.user_id == user_id,
                    BatchUserPermission.batch_id == batch_id,
                    Permission.name == required.value,
                )
            )
            .limit(1)
        )
        return result.scalars().first() is not None

    async def get_batch_permissions(self, batch: Batch) -> list[UserBatchPermissions]:
        result = await self.db.execute(
            select(BatchUserPermission, Permission, User)
            .join(Permission, Permission.id == BatchUserPermission.permission_id)
            .join(User, User.id == BatchUserPermission.user_id)
            .where(BatchUserPermission.batch_id == batch.id)
        )
        rows = result.all()
        grouped_per_user: dict[int, dict] = {}
        for batch_user_perm, permission, user in rows:
            if grouped_per_user.get(batch_user_perm.user_id, None) is None:
                grouped_per_user[batch_user_perm.user_id] = {
                    "id": user.id,
                    "email": user.email,
                    "full_name": user.full_name or "",
                    "role": user.role,
                    "permissions": [],
                }
            grouped_per_user[batch_user_perm.user_id]["permissions"].append(
                UserPermission(permission.name)
            )
        batch_members = [
            UserBatchPermissions(
                id=user_data["id"],
                email=user_data["email"],
                full_name=user_data["full_name"],
                role=user_data["role"],
                permissions=user_data["permissions"],
            )
            for user_data in grouped_per_user.values()
        ]
        return batch_members
