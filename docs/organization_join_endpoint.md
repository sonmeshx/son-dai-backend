# Join Organization Endpoint

## Overview

The join organization endpoint allows authenticated users to join an existing organization as a member.

## Endpoint Details

- **URL**: `POST /api/v1/organizations/{organization_id}/join`
- **Method**: `POST`
- **Authentication**: Required (Bearer token)
- **Content-Type**: `application/json`

## Path Parameters

- `organization_id` (integer, required): The ID of the organization to join

## Request Headers

- `Authorization`: Bearer token for authentication

## Request Body

No request body is required for this endpoint.

## Response

### Success Response (200 OK)

```json
{
  "message": "Successfully joined organization 'Organization Name'",
  "organization_id": 1,
  "user_id": 123,
  "role": "member",
  "joined_at": "2024-01-01T00:00:00Z"
}
```

### Error Responses

#### 404 Not Found
```json
{
  "detail": "Organization not found"
}
```
Occurs when the specified organization ID doesn't exist.

#### 400 Bad Request
```json
{
  "detail": "User is already a member of this organization"
}
```
Occurs when the user is already a member of the specified organization.

#### 500 Internal Server Error
```json
{
  "detail": "Failed to join organization: [error details]"
}
```
Occurs when there's a server-side error during the join process.

## Usage Examples

### cURL Example

```bash
curl -X POST "http://localhost:8000/api/v1/organizations/1/join" \
  -H "Authorization: Bearer YOUR_JWT_TOKEN" \
  -H "Content-Type: application/json"
```

### Python Example

```python
import requests

url = "http://localhost:8000/api/v1/organizations/1/join"
headers = {
    "Authorization": "Bearer YOUR_JWT_TOKEN",
    "Content-Type": "application/json"
}

response = requests.post(url, headers=headers)

if response.status_code == 200:
    data = response.json()
    print(f"Successfully joined organization: {data['message']}")
else:
    print(f"Error: {response.json()['detail']}")
```

### JavaScript/TypeScript Example

```typescript
const joinOrganization = async (organizationId: number, token: string) => {
  try {
    const response = await fetch(
      `http://localhost:8000/api/v1/organizations/${organizationId}/join`,
      {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json'
        }
      }
    );

    if (response.ok) {
      const data = await response.json();
      console.log('Successfully joined organization:', data.message);
      return data;
    } else {
      const error = await response.json();
      throw new Error(error.detail);
    }
  } catch (error) {
    console.error('Failed to join organization:', error);
    throw error;
  }
};
```

## Business Logic

1. **Authentication Check**: The endpoint requires a valid JWT token
2. **Organization Validation**: Verifies that the specified organization exists
3. **Membership Check**: Ensures the user is not already a member
4. **Role Assignment**: Assigns the user the default "member" role
5. **Database Update**: Creates a new user-organization relationship record

## Security Considerations

- **Authentication Required**: Only authenticated users can join organizations
- **Role Assignment**: Users are assigned the "member" role by default
- **Duplicate Prevention**: Users cannot join the same organization multiple times
- **Input Validation**: Organization ID is validated before processing

## Related Endpoints

- `POST /api/v1/organizations/` - Create a new organization
- `GET /api/v1/organizations/` - List user's organizations
- `GET /api/v1/me/organizations` - Get current user's organizations with roles

## Notes

- The endpoint automatically assigns the "member" role to new organization members
- Users cannot change their role through this endpoint (use role management endpoints instead)
- The `joined_at` timestamp is automatically set when the relationship is created
- This endpoint is idempotent - calling it multiple times with the same parameters will not create duplicate memberships
