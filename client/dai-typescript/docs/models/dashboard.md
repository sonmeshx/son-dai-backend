# Dashboard

Dashboard model for database operations

## Example Usage

```typescript
import { Dashboard } from "@meshxdata/dai/models";

let value: Dashboard = {
  name: "<value>",
  id: 520292,
  ownerId: 635401,
  organizationId: 185511,
  tileCount: 723967,
};
```

## Fields

| Field                                                    | Type                                                     | Required                                                 | Description                                              |
| -------------------------------------------------------- | -------------------------------------------------------- | -------------------------------------------------------- | -------------------------------------------------------- |
| `name`                                                   | *string*                                                 | :heavy_check_mark:                                       | Dashboard name is required                               |
| `description`                                            | *string*                                                 | :heavy_minus_sign:                                       | Dashboard description                                    |
| `isDraft`                                                | *boolean*                                                | :heavy_minus_sign:                                       | N/A                                                      |
| `isPublic`                                               | *boolean*                                                | :heavy_minus_sign:                                       | N/A                                                      |
| `imageUrl`                                               | *string*                                                 | :heavy_minus_sign:                                       | N/A                                                      |
| `thumbnailUrl`                                           | *string*                                                 | :heavy_minus_sign:                                       | N/A                                                      |
| `color`                                                  | *string*                                                 | :heavy_minus_sign:                                       | N/A                                                      |
| `tags`                                                   | *string*[]                                               | :heavy_minus_sign:                                       | N/A                                                      |
| `meta`                                                   | [models.DashboardMeta](../models/dashboardmeta.md)       | :heavy_minus_sign:                                       | N/A                                                      |
| `createdAt`                                              | *string*                                                 | :heavy_minus_sign:                                       | N/A                                                      |
| `id`                                                     | *number*                                                 | :heavy_check_mark:                                       | N/A                                                      |
| `ownerId`                                                | *number*                                                 | :heavy_check_mark:                                       | N/A                                                      |
| `organizationId`                                         | *number*                                                 | :heavy_check_mark:                                       | N/A                                                      |
| `tileCount`                                              | *number*                                                 | :heavy_check_mark:                                       | Computed field for the number of tiles in this dashboard |