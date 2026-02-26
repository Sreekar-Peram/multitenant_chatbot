# Authentication API: Payload vs Response Guide

Base path: `/authentication/`

## 1) Login (tenant-aware JWT)
- Method/Path: `POST /authentication/login/`
- Auth: none
- Purpose: Issue access/refresh for a user bound to a tenant schema.
- Request JSON:
```json
{
  "email": "user@example.com",
  "password": "hunter2pass",
  "tenant_schema": "tenant_abc"
}
```
- Success (200) JSON:
```json
{
  "refresh": "<jwt>",
  "access": "<jwt>",
  "user": {
    "id": 7,
    "username": "john",
    "email": "user@example.com",
    "roles": ["registered_tenant_user"],
    "is_admin": false,
    "is_approved": true
  },
  "tenant": {
    "id": 3,
    "name": "Acme Corp",
    "schema_name": "tenant_abc"
  }
}
```
- Common errors: 400 with `"tenant_schema": "Invalid tenant"` or `"detail": "Invalid credentials"`.

## 2) Refresh access token
- Method/Path: `POST /authentication/token/refresh/`
- Auth: none
- Request JSON:
```json
{ "refresh": "<refresh-jwt>" }
```
- Success (200) JSON:
```json
{ "access": "<new-access-jwt>" }
```
- Errors: 401/400 if refresh token is missing/blacklisted/expired.

## 3) Logout (blacklist refresh)
- Method/Path: `POST /authentication/logout/`
- Auth: Bearer access
- Request JSON:
```json
{ "refresh": "<refresh-jwt>" }
```
- Success (205) JSON:
```json
{ "message": "Successfully logged out" }
```
- Errors: 400 if `refresh` missing or invalid.

## 4) Register (public schema)
- Method/Path: `POST /authentication/register/`
- Auth: none
- Purpose: Create user in public tenant with `registered_user` role; returns tokens; requires admin approval to elevate.
- Request JSON:
```json
{
  "username": "newuser",
  "email": "new@example.com",
  "password": "hunter2pass",
  "password_confirm": "hunter2pass",
  "first_name": "New",
  "last_name": "User"
}
```
- Success (201) JSON:
```json
{
  "message": "User registered successfully. Awaiting admin approval.",
  "user": {
    "id": 12,
    "username": "newuser",
    "email": "new@example.com",
    "first_name": "New",
    "last_name": "User",
    "roles": ["registered_user"],
    "roles_display": ["Registered User"],
    "tenant": <public-tenant-id>,
    "tenant_name": "Public",
    "is_approved": false,
    "is_active": true,
    "created_at": "2025-05-01T10:00:00Z",
    "administered_tenants_list": []
  },
  "tokens": {
    "access": "<jwt>",
    "refresh": "<jwt>"
  }
}
```
- Errors: 400 with validation details (e.g., passwords mismatch).

## 5) Current user
- Method/Path: `GET /authentication/me/`
- Auth: Bearer access
- Success (200) JSON:
```json
{
  "user": {
    "id": 7,
    "username": "john",
    "email": "user@example.com",
    "first_name": "John",
    "last_name": "Doe",
    "roles": ["registered_tenant_user"],
    "roles_display": ["Registered Tenant User"],
    "tenant": 3,
    "tenant_name": "Acme Corp",
    "is_approved": true,
    "is_active": true,
    "created_at": "2025-05-01T10:00:00Z",
    "administered_tenants_list": []
  },
  "jwt_claims": {
    "user_id": 7,
    "username": "john",
    "roles": ["registered_tenant_user"],
    "is_admin": false,
    "is_approved": true,
    "tenant_id": 3,
    "tenant_name": "Acme Corp",
    "schema_name": "tenant_abc"
  }
}
```

## 6) Permissions snapshot
- Method/Path: `GET /authentication/permissions/`
- Auth: Bearer access
- Success (200) JSON:
```json
{
  "user": "john",
  "roles": ["registered_tenant_user"],
  "permissions": {
    "can_create_tenant": false,
    "can_manage_tenant_users": false,
    "can_approve_users": false,
    "can_upload_documents": true,
    "can_chat": true,
    "can_view_all_tenants": false
  }
}
```

## 7) Approve user (admin-only)
- Method/Path: `POST /authentication/users/<user_id>/approve/`
- Auth: Bearer access (admin role required)
- Success (200) JSON:
```json
{
  "message": "User newuser approved as registered_buyer",
  "user": {
    "id": 12,
    "username": "newuser",
    "email": "new@example.com",
    "first_name": "New",
    "last_name": "User",
    "roles": ["registered_buyer"],
    "roles_display": ["Registered Buyer"],
    "tenant": <public-tenant-id>,
    "tenant_name": "Public",
    "is_approved": true,
    "is_active": true,
    "created_at": "2025-05-01T10:00:00Z",
    "administered_tenants_list": []
  }
}
```
- Errors:
  - 404 if user missing
  - 400 if already approved or caller lacks admin role

## Headers & tokens
- Authenticated endpoints require `Authorization: Bearer <access-token>`.
- Refresh tokens carry tenant and role claims; access tokens inherit them.

## Role signals in tokens
Access/refresh tokens include: `user_id`, `username`, `email`, `first_name`, `last_name`, `roles`, `is_admin`, `is_approved`, tenant identifiers (`tenant_id`, `tenant_name`, `schema_name`), and `administered_tenants` list for admin users.
