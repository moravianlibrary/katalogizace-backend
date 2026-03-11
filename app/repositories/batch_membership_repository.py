from fastapi import Depends
from app.core.dependencies import get_db
from app.models.user import User
from sqlalchemy import select, delete, and_
from sqlalchemy.dialects.postgresql import insert
from app.models.batch import Batch
from app.models.user import Role, Permission, BatchUserPermission
from app.exceptions import UserNotFoundError
from app.schemas.user.user import (
    BatchPermissionRequest,
    UserPermission,
    UserBatchPermissionsItem,
)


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
        self, user_id: int, batch_id: int, permissions: list[UserPermission]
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

        await self.db.commit()
        return True

    async def get_user_batch_permissions_grouped(
        self, user_id: int
    ) -> list[UserBatchPermissionsItem]:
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
                    "permissions": [],
                }
            grouped[batch.id]["permissions"].append(permission.name)

        return [
            UserBatchPermissionsItem(
                batch_id=item["batch_id"],
                batch_name=item["batch_name"],
                permissions=item["permissions"],
            )
            for item in grouped.values()
        ]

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
