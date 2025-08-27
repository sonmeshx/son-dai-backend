# Dashboard

Dashboard model for database operations

## Example Usage

```typescript
import { Dashboard } from "@meshxdata/dai/models";

let value: Dashboard = {
  name: "<value>",
  description: "able repossess enfold oof nectarine fatally likewise",
  id: 390012,
  ownerId: 192761,
  organizationId: 363309,
};
```

## Fields

| Field                                              | Type                                               | Required                                           | Description                                        |
| -------------------------------------------------- | -------------------------------------------------- | -------------------------------------------------- | -------------------------------------------------- |
| `createdAt`                                        | *string*                                           | :heavy_minus_sign:                                 | N/A                                                |
| `updatedAt`                                        | *string*                                           | :heavy_minus_sign:                                 | N/A                                                |
| `name`                                             | *string*                                           | :heavy_check_mark:                                 | Dashboard name is required                         |
| `description`                                      | *string*                                           | :heavy_check_mark:                                 | Dashboard description                              |
| `isDraft`                                          | *boolean*                                          | :heavy_minus_sign:                                 | N/A                                                |
| `isPublic`                                         | *boolean*                                          | :heavy_minus_sign:                                 | N/A                                                |
| `imageUrl`                                         | *string*                                           | :heavy_minus_sign:                                 | N/A                                                |
| `thumbnailUrl`                                     | *string*                                           | :heavy_minus_sign:                                 | N/A                                                |
| `color`                                            | *string*                                           | :heavy_minus_sign:                                 | N/A                                                |
| `tags`                                             | *string*[]                                         | :heavy_minus_sign:                                 | N/A                                                |
| `meta`                                             | [models.DashboardMeta](../models/dashboardmeta.md) | :heavy_minus_sign:                                 | N/A                                                |
| `id`                                               | *number*                                           | :heavy_check_mark:                                 | Dashboard ID                                       |
| `ownerId`                                          | *number*                                           | :heavy_check_mark:                                 | N/A                                                |
| `organizationId`                                   | *number*                                           | :heavy_check_mark:                                 | N/A                                                |