import pytest
from fastapi.testclient import TestClient
from fastapi import FastAPI, Depends, HTTPException, status
from app.api.authz import RoleChecker, PermissionChecker
from app.models.schemas.user import Role, Permission, User

test_app = FastAPI()

def mock_get_current_user_admin():
    return User(
        email="admin@example.com",
        full_name="Admin User",
        roles=[Role.ADMIN],
        permissions=[Permission.READ, Permission.WRITE]
    )

def mock_get_current_user_regular():
    return User(
        email="user@example.com",
        full_name="Regular User",
        roles=[Role.USER],
        permissions=[Permission.READ]
    )

@test_app.get("/admin-only", dependencies=[Depends(RoleChecker([Role.ADMIN]))])
async def admin_only():
    return {"message": "Welcome, Admin"}

@test_app.get("/write-required", dependencies=[Depends(PermissionChecker([Permission.WRITE]))])
async def write_required():
    return {"message": "Permission granted"}

@test_app.get("/read-and-write", dependencies=[Depends(PermissionChecker([Permission.READ, Permission.WRITE]))])
async def read_and_write_required():
    return {"message": "Both permissions granted"}

client = TestClient(test_app)



from app.api.auth_operations import get_current_user

def test_role_checker_admin_access():
    test_app.dependency_overrides[get_current_user] = mock_get_current_user_admin
    response = client.get("/admin-only")
    assert response.status_code == 200
    assert response.json() == {"message": "Welcome, Admin"}
    test_app.dependency_overrides = {}

def test_role_checker_regular_forbidden():
    test_app.dependency_overrides[get_current_user] = mock_get_current_user_regular
    response = client.get("/admin-only")
    assert response.status_code == 403
    assert response.json() == {"detail": "Operation not permitted"}
    test_app.dependency_overrides = {}

def test_permission_checker_success():
    test_app.dependency_overrides[get_current_user] = mock_get_current_user_admin
    response = client.get("/write-required")
    assert response.status_code == 200
    test_app.dependency_overrides = {}

def test_permission_checker_forbidden():
    test_app.dependency_overrides[get_current_user] = mock_get_current_user_regular
    response = client.get("/write-required")
    assert response.status_code == 403
    test_app.dependency_overrides = {}

def test_multiple_permissions_success():
    test_app.dependency_overrides[get_current_user] = mock_get_current_user_admin
    response = client.get("/read-and-write")
    assert response.status_code == 200
    test_app.dependency_overrides = {}

def test_multiple_permissions_forbidden():
    test_app.dependency_overrides[get_current_user] = mock_get_current_user_regular
    response = client.get("/read-and-write")
    assert response.status_code == 403
    test_app.dependency_overrides = {}
