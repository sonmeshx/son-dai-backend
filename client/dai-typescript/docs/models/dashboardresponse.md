# DashboardResponse

## Example Usage

```typescript
import { DashboardResponse } from "@meshxdata/dai/models";

let value: DashboardResponse = {
  id: 318584,
  name: "<value>",
  owner: {
    id: 821963,
    name: "<value>",
    email: "Deonte36@yahoo.com",
    username: "Grayce_Lakin",
  },
  tileCount: 180542,
};
```

## Fields

| Field                                                              | Type                                                               | Required                                                           | Description                                                        |
| ------------------------------------------------------------------ | ------------------------------------------------------------------ | ------------------------------------------------------------------ | ------------------------------------------------------------------ |
| `id`                                                               | *number*                                                           | :heavy_check_mark:                                                 | Dashboard ID                                                       |
| `name`                                                             | *string*                                                           | :heavy_check_mark:                                                 | Dashboard name is required                                         |
| `description`                                                      | *string*                                                           | :heavy_minus_sign:                                                 | Dashboard description                                              |
| `isDraft`                                                          | *boolean*                                                          | :heavy_minus_sign:                                                 | N/A                                                                |
| `isPublic`                                                         | *boolean*                                                          | :heavy_minus_sign:                                                 | N/A                                                                |
| `imageUrl`                                                         | *string*                                                           | :heavy_minus_sign:                                                 | N/A                                                                |
| `thumbnailUrl`                                                     | *string*                                                           | :heavy_minus_sign:                                                 | N/A                                                                |
| `color`                                                            | *string*                                                           | :heavy_minus_sign:                                                 | N/A                                                                |
| `tags`                                                             | *string*[]                                                         | :heavy_minus_sign:                                                 | N/A                                                                |
| `meta`                                                             | [models.DashboardResponseMeta](../models/dashboardresponsemeta.md) | :heavy_minus_sign:                                                 | N/A                                                                |
| `createdAt`                                                        | *string*                                                           | :heavy_minus_sign:                                                 | N/A                                                                |
| `updatedAt`                                                        | *string*                                                           | :heavy_minus_sign:                                                 | N/A                                                                |
| `owner`                                                            | [models.DashboardOwnerInfo](../models/dashboardownerinfo.md)       | :heavy_check_mark:                                                 | Owner information for dashboard response                           |
| `tiles`                                                            | [models.DashboardTile](../models/dashboardtile.md)[]               | :heavy_minus_sign:                                                 | List of tiles in this dashboard                                    |
| `tileCount`                                                        | *number*                                                           | :heavy_check_mark:                                                 | Computed field for the number of tiles in this dashboard           |