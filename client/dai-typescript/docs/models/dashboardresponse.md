# DashboardResponse

Model for dashboard API responses

## Example Usage

```typescript
import { DashboardResponse } from "@meshxdata/dai/models";

let value: DashboardResponse = {
  name: "<value>",
  description: "segregate ouch satirize deflate tidy",
  id: 832400,
  ownerId: 487560,
  organizationId: 548524,
  createdAt: "1721482678984",
  owner: {
    id: 750162,
    name: "<value>",
    email: "Aidan99@gmail.com",
    username: "Brant_Ryan",
  },
  tileCount: 516789,
};
```

## Fields

| Field                                                              | Type                                                               | Required                                                           | Description                                                        |
| ------------------------------------------------------------------ | ------------------------------------------------------------------ | ------------------------------------------------------------------ | ------------------------------------------------------------------ |
| `name`                                                             | *string*                                                           | :heavy_check_mark:                                                 | Dashboard name is required                                         |
| `description`                                                      | *string*                                                           | :heavy_check_mark:                                                 | Dashboard description                                              |
| `isDraft`                                                          | *boolean*                                                          | :heavy_minus_sign:                                                 | N/A                                                                |
| `isPublic`                                                         | *boolean*                                                          | :heavy_minus_sign:                                                 | N/A                                                                |
| `imageUrl`                                                         | *string*                                                           | :heavy_minus_sign:                                                 | N/A                                                                |
| `thumbnailUrl`                                                     | *string*                                                           | :heavy_minus_sign:                                                 | N/A                                                                |
| `color`                                                            | *string*                                                           | :heavy_minus_sign:                                                 | N/A                                                                |
| `tags`                                                             | *string*[]                                                         | :heavy_minus_sign:                                                 | N/A                                                                |
| `meta`                                                             | [models.DashboardResponseMeta](../models/dashboardresponsemeta.md) | :heavy_minus_sign:                                                 | N/A                                                                |
| `id`                                                               | *number*                                                           | :heavy_check_mark:                                                 | N/A                                                                |
| `ownerId`                                                          | *number*                                                           | :heavy_check_mark:                                                 | N/A                                                                |
| `organizationId`                                                   | *number*                                                           | :heavy_check_mark:                                                 | N/A                                                                |
| `createdAt`                                                        | *string*                                                           | :heavy_check_mark:                                                 | N/A                                                                |
| `updatedAt`                                                        | *string*                                                           | :heavy_minus_sign:                                                 | N/A                                                                |
| `tiles`                                                            | [models.DashboardTile](../models/dashboardtile.md)[]               | :heavy_minus_sign:                                                 | N/A                                                                |
| `owner`                                                            | [models.DashboardOwnerInfo](../models/dashboardownerinfo.md)       | :heavy_check_mark:                                                 | Owner information for dashboard response                           |
| `tileCount`                                                        | *number*                                                           | :heavy_check_mark:                                                 | Computed field for the number of tiles in this dashboard           |