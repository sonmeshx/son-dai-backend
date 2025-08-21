# OrganizationRole

Model for organization with role information

## Example Usage

```typescript
import { OrganizationRole } from "@meshxdata/dai/models";

let value: OrganizationRole = {
  organization: {
    id: 429125,
    name: "<value>",
    createdAt: new Date("2023-01-27T23:36:02.848Z"),
    updatedAt: new Date("2024-04-28T10:12:00.191Z"),
  },
  role: "<value>",
};
```

## Fields

| Field                                                            | Type                                                             | Required                                                         | Description                                                      |
| ---------------------------------------------------------------- | ---------------------------------------------------------------- | ---------------------------------------------------------------- | ---------------------------------------------------------------- |
| `organization`                                                   | [models.OrganizationResponse](../models/organizationresponse.md) | :heavy_check_mark:                                               | Model for organization API responses                             |
| `role`                                                           | *string*                                                         | :heavy_check_mark:                                               | N/A                                                              |