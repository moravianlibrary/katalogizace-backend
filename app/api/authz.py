from typing import Optional

from fastapi import Depends, HTTPException, Request, status

from app.api.auth_operations import get_current_user
from app.schemas.user.user import UserInfo
from app.services.user_service import UserService
from app.services.book_service import BookService
import logging

from app.domain.enums.user import UserPermission, UserRole

logger = logging.getLogger(__name__)


class RoleGuard:
    """Guard to check if the user has the required (admin, user) role."""

    def __init__(self, required_role: UserRole):
        self.required_role = required_role
        self.role_mapping = {
            UserRole.USER: 1,
            UserRole.ADMIN: 2,
        }

    def __call__(self, user: UserInfo = Depends(get_current_user)):
        required_level = self.role_mapping.get(self.required_role, 0)
        user_max_level = max(
            (self.role_mapping.get(r, 0) for r in user.roles), default=0
        )

        if user_max_level >= required_level:
            return user

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Insufficient role privileges",
        )


def require_role(required_role: UserRole):
    """Dependency to check if user has the required role.
    Args:
        required_role (UserRole): The required role (e.g., Role.ADMIN).

    Returns:
        A dependency that raises HTTPException if the user lacks the required role.
    """
    guard = RoleGuard(required_role)

    async def dep(
        user: UserInfo = Depends(get_current_user),
    ) -> UserInfo:
        return guard(user=user)

    return dep


def _default_batch_id_provider(request: Request) -> Optional[int]:
    raw = request.path_params.get("batch_id")
    if raw is None:
        raw = request.query_params.get("batch_id")
    if raw is None:
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


async def batch_id_from_book_id(
    book_id: int,
    book_service: BookService = Depends(BookService),
) -> int:
    batch_id = await book_service.get_batch_id_for_book(book_id)
    if batch_id is None:
        raise HTTPException(status_code=404, detail=f"Book {book_id} not found")
    return batch_id


def require_batch_permissions(
    required_permissions: list[UserPermission],
    batch_id_provider,
):
    async def dep(
        batch_id: int = Depends(batch_id_provider),
        user: UserInfo = Depends(get_current_user),
        user_service: UserService = Depends(UserService),
    ) -> UserInfo:
        if UserRole.ADMIN in user.roles:
            return user

        for permission in required_permissions:
            allowed = await user_service.has_batch_permission(
                user_id=user.id,
                batch_id=batch_id,
                permission=permission,
            )
            if not allowed:
                raise HTTPException(status_code=403, detail="Operation not permitted")
        return user

    return dep


# class BatchPermissionChecker:
#     def __init__(
#         self,
#         required_permissions: list[UserPermission],
#         batch_id_provider: Callable[
#             [Request], Optional[int]
#         ] = _default_batch_id_provider,
#     ):
#         self.required_permissions = required_permissions
#         self.batch_id_provider = batch_id_provider
#
#     async def __call__(
#         self,
#         request: Request,
#         user: UserInfo = Depends(get_current_user),
#         user_service: UserService = Depends(UserService),
#     ) -> UserInfo:
#         # Admin bypass
#         if UserRole.ADMIN in user.roles:
#             return user
#
#         batch_id = self.batch_id_provider(request)
#         if batch_id is None:
#             raise HTTPException(
#                 status_code=status.HTTP_400_BAD_REQUEST,
#                 detail="Missing or invalid batch_id for permission check",
#             )
#
#         for permission in self.required_permissions:
#             allowed = await user_service.has_batch_permission(
#                 user_id=user.id,
#                 batch_id=batch_id,
#                 permission=permission,
#             )
#             if not allowed:
#                 raise HTTPException(
#                     status_code=status.HTTP_403_FORBIDDEN,
#                     detail="Operation not permitted",
#                 )
#
#         return user
