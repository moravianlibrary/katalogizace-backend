from app.models.schemas.user import Permission, User, Role

from fastapi import APIRouter, Depends, HTTPException, status
from typing import Annotated
import logging
from app.db.db_operations import DBUserService

from app.api.deps import get_db
from app.api.auth_operations import get_current_user

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/user-stats")
async def get_user_stats(
    current_user: Annotated[User, Depends(get_current_user)],
    db=Depends(get_db),
):
    """
    Retrieve user statistics. Only accessible by admin users.
    """
    if Role.ADMIN not in current_user.roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this resource.",
        )

    user_service = DBUserService(db)
    user_stats = await user_service.get_user_stats()
    return user_stats


@router.get("/users")
async def list_users(
    current_user: Annotated[User, Depends(get_current_user)],
    db=Depends(get_db),
):
    """
    List all users. Only accessible by admin users.
    """
    if Role.ADMIN not in current_user.roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this resource.",
        )

    user_service = DBUserService(db)
    users = await user_service.list_users()
    return users


@router.post("/users/{email}/role")
async def add_user_role(
    email: str,
    role: Role,
    current_user: Annotated[User, Depends(get_current_user)],
    db=Depends(get_db),
):
    """
    Update user roles. Only accessible by admin users.
    """
    if Role.ADMIN not in current_user.roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this resource.",
        )

    user_service = DBUserService(db)
    user = await user_service.get_user_by_email(email)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with email {email} not found.",
        )

    await user_service.add_user_role(email, role)
    logger.info(f"User {email} role {role} added by {current_user.email}")
    return {"result": f"User {email} role {role} added successfully"}


@router.delete("/users/{email}/role")
async def remove_user_role(
    email: str,
    role: Role,
    current_user: Annotated[User, Depends(get_current_user)],
    db=Depends(get_db),
):
    """
    Remove a role from a user. Only accessible by admin users.
    """
    if Role.ADMIN not in current_user.roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this resource.",
        )

    user_service = DBUserService(db)
    user = await user_service.get_user_by_email(email)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with email {email} not found.",
        )
    await user_service.remove_user_role(email, role)
    logger.info(f"User {email} role {role} removed by {current_user.email}")
    return {"result": f"User {email} role {role} removed successfully"}


@router.delete("/users/{email}/permission")
async def revoke_user_permission(
    email: str,
    permission: Permission,
    current_user: Annotated[User, Depends(get_current_user)],
    db=Depends(get_db),
):
    """
    Revoke a permission from a user. Only accessible by admin users.
    """
    if Role.ADMIN not in current_user.roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this resource.",
        )

    user_service = DBUserService(db)
    user = await user_service.get_user_by_email(email)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with email {email} not found.",
        )
    await user_service.revoke_permission(email, permission)
    logger.info(
        f"Revoked permission {permission} from user {email} by {current_user.email}"
    )
    return {"result": f"Permission {permission} revoked from user {email} successfully"}


@router.post("/users/{email}/permissions")
async def grant_user_permission(
    email: str,
    permission: Permission,
    current_user: Annotated[User, Depends(get_current_user)],
    db=Depends(get_db),
):
    """
    Grant a permission to a user. Only accessible by admin users.
    """
    if Role.ADMIN not in current_user.roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this resource.",
        )

    user_service = DBUserService(db)
    user = await user_service.get_user_by_email(email)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with email {email} not found.",
        )
    await user_service.grant_permission(email, permission)
    logger.info(
        f"Granted permission {permission} to user {email} by {current_user.email}"
    )
    return {"result": f"Permission {permission} granted to user {email} successfully"}


@router.delete("/users/{user_email}", status_code=status.HTTP_200_OK)
async def delete_user(
    user_email: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db=Depends(get_db),
):
    """
    Delete a user. Only accessible by admin users.
    """
    if Role.ADMIN not in current_user.roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this resource.",
        )

    user_service = DBUserService(db)
    user = await user_service.get_user_by_email(user_email)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with email {user_email} not found.",
        )

    await user_service.delete_user(user_email)
    logger.info(f"User {user.email} deleted by {current_user.email}")
    return {"result": f"User {user.email} deleted successfully"}
