# MASTER INTEGRATION CONTRACT - LIFELINK AI

## Base
- API prefix: `/api/v1`
- Authentication: JWT Bearer
- Content type: `application/json`

## Roles
- `public_user`
- `emergency_operator`
- `ambulance_staff`
- `hospital_staff`

## POST `/api/v1/auth/register`
Request:
```json
{"name":"Janani","email":"janani@example.com","phone":"9876543210","password":"StrongPassword123"}
```

Success `201`:
```json
{"id":1,"name":"Janani","email":"janani@example.com","phone":"9876543210","role":"public_user"}
```

## POST `/api/v1/auth/login`
Request:
```json
{"email":"janani@example.com","password":"StrongPassword123"}
```

Success `200`:
```json
{"access_token":"JWT_TOKEN","token_type":"bearer","user":{"id":1,"name":"Janani","email":"janani@example.com","phone":"9876543210","role":"public_user"}}
```

## GET `/api/v1/auth/me`
Requires `Authorization: Bearer <JWT>`.

## POST `/api/v1/auth/logout`
Requires `Authorization: Bearer <JWT>`. Returns `{"message":"Logged out successfully"}`.
This is stateless: deleting the client token logs the client out. The server does not revoke already-issued JWTs.

## Errors
`{"detail":"Error description"}`

## Health
`GET /api/v1/health` returns `{"status":"healthy"}`
