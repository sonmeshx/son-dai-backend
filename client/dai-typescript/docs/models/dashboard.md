# Dashboard

Dashboard model for database operations

## Example Usage

```typescript
import { Dashboard } from "@meshxdata/dai/models";

let value: Dashboard = {
  id: 520292,
  name: "<value>",
  description:
    "misappropriate hepatitis phooey given unwilling apud instead nectarine",
  ownerId: 621935,
  organizationId: 370491,
};
```

## Fields

| Field                                              | Type                                               | Required                                           | Description                                        |
| -------------------------------------------------- | -------------------------------------------------- | -------------------------------------------------- | -------------------------------------------------- |
| `id`                                               | *number*                                           | :heavy_check_mark:                                 | Dashboard ID                                       |
| `name`                                             | *string*                                           | :heavy_check_mark:                                 | Dashboard name is required                         |
| `description`                                      | *string*                                           | :heavy_check_mark:                                 | Dashboard description                              |
| `isDraft`                                          | *boolean*                                          | :heavy_minus_sign:                                 | N/A                                                |
| `isPublic`                                         | *boolean*                                          | :heavy_minus_sign:                                 | N/A                                                |
| `imageUrl`                                         | *string*                                           | :heavy_minus_sign:                                 | N/A                                                |
| `thumbnailUrl`                                     | *string*                                           | :heavy_minus_sign:                                 | N/A                                                |
| `color`                                            | *string*                                           | :heavy_minus_sign:                                 | N/A                                                |
| `tags`                                             | *string*[]                                         | :heavy_minus_sign:                                 | N/A                                                |
| `meta`                                             | [models.DashboardMeta](../models/dashboardmeta.md) | :heavy_minus_sign:                                 | N/A                                                |
| `createdAt`                                        | *string*                                           | :heavy_minus_sign:                                 | N/A                                                |
| `updatedAt`                                        | *string*                                           | :heavy_minus_sign:                                 | N/A                                                |
| `ownerId`                                          | *number*                                           | :heavy_check_mark:                                 | N/A                                                |
| `organizationId`                                   | *number*                                           | :heavy_check_mark:                                 | N/A                                                |