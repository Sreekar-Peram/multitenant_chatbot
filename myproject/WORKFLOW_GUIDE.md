# Multi-Tenant Authentication Workflow Guide

## Role System

### Roles Overview
1. **admin** - System administrator (you)
   - Can access all tenants
   - Can approve registered users
   - Full system access

2. **registered_user** - Initial registration in public schema
   - Created when someone registers on the platform
   - `is_approved=False` initially
   - Awaits admin approval

3. **registered_buyer** - Approved user who can create tenants
   - Granted after admin approval
   - Can create multiple tenants
   - Becomes `tenant_admin` for each tenant they create

4. **tenant_admin** - Administrator of a specific tenant
   - Automatically granted when creating a tenant
   - Can manage users in their tenant(s)
   - Has `administered_tenants` M2M relationship

5. **registered_tenant_user** - Regular user within a tenant
   - Registers using tenant's registration key
   - Can interact with chatbot
   - Tenant-specific access only

## Workflow Steps

### 1. Public Schema User Registration → registered_user

**Endpoint:** `POST /authentication/register/`

```json
{
  "username": "john_doe",
  "email": "john@example.com",
  "password": "securepass123",
  "password_confirm": "securepass123",
  "first_name": "John",
  "last_name": "Doe"
}
```

**Result:**
- User created in `public` schema
- Role: `registered_user`
- `is_approved=False`
- `tenant` = public schema

---

### 2. Admin Approves User → registered_buyer

**Endpoint:** `POST /authentication/users/{user_id}/approve/`

**Headers:** `Authorization: Bearer <admin_token>`

**Result:**
- `is_approved=True`
- Role added: `registered_buyer`
- User can now create tenants

---

### 3. Registered Buyer Creates Tenant

**Endpoint:** `POST /authentication/tenants/create/`

**Headers:** `Authorization: Bearer <buyer_token>`

```json
{
  "name": "Acme Corporation",
  "schema_name": "acme_corp",
  "domain": "acme.localhost"
}
```

**Result:**
- New tenant (Client) created with schema `acme_corp`
- Domain created and linked to tenant
- `registration_key` auto-generated for tenant
- User roles: `[registered_buyer, tenant_admin]`
- User added to `administered_tenants`

---

### 4. Tenant User Registration → registered_tenant_user

**Endpoint:** `POST /authentication/register/tenant/`

```json
{
  "username": "jane_smith",
  "email": "jane@acme.com",
  "password": "password123",
  "password_confirm": "password123",
  "first_name": "Jane",
  "last_name": "Smith",
  "tenant_schema": "acme_corp",
  "registration_key": "xyz123abc..."
}
```

**Result:**
- User created in specified tenant
- Role: `registered_tenant_user`
- `tenant` = acme_corp
- Can access chatbot for that tenant

---

## Login

**Endpoint:** `POST /authentication/login/`

```json
{
  "email": "john@example.com",
  "password": "securepass123",
  "tenant_schema": "public"
}
```

For tenant users:
```json
{
  "email": "jane@acme.com",
  "password": "password123",
  "tenant_schema": "acme_corp"
}
```

**Response includes:**
- `access` token
- `refresh` token
- User info with roles
- Tenant info

---

## JWT Token Claims

Access tokens include:
```json
{
  "user_id": 1,
  "username": "john_doe",
  "email": "john@example.com",
  "roles": ["registered_buyer", "tenant_admin"],
  "is_admin": false,
  "is_approved": true,
  "tenant_id": 2,
  "tenant_name": "Acme Corporation",
  "schema_name": "acme_corp",
  "administered_tenants": ["acme_corp", "other_tenant"]
}
```

---

## API Endpoints Summary

| Endpoint | Method | Auth | Description |
|----------|--------|------|-------------|
| `/authentication/register/` | POST | No | Register in public schema |
| `/authentication/register/tenant/` | POST | No | Register in tenant with key |
| `/authentication/login/` | POST | No | Login (tenant-aware) |
| `/authentication/users/{id}/approve/` | POST | Admin | Approve user as buyer |
| `/authentication/tenants/create/` | POST | Buyer | Create new tenant |
| `/authentication/me/` | GET | Yes | Get current user info |
| `/authentication/permissions/` | GET | Yes | Check user permissions |

---

## Permission Checks

Use these permission classes in views:
- `IsAdmin` - Only system admin
- `IsRegisteredBuyer` - Approved buyers
- `IsTenantAdmin` - Tenant administrators
- `IsRegisteredTenantUser` - Tenant users

---

## Database Schema Notes

**TenantUser model:**
- `roles` - ManyToMany (user can have multiple roles)
- `tenant` - ForeignKey (user's home tenant, nullable for buyers in public)
- `is_approved` - Boolean (for buyer approval)
- `administered_tenants` - ManyToMany (tenants user administers)

**Client model:**
- `registration_key` - CharField (for tenant user registration)
- Use `regenerate_registration_key()` to create new key

**Role model:**
- Choices: admin, registered_user, registered_buyer, tenant_admin, registered_tenant_user
