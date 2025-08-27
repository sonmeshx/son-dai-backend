# DashboardResponse

## Example Usage

```typescript
import { DashboardResponse } from "@meshxdata/dai/models";

let value: DashboardResponse = {
  id: 318584,
  name: "<value>",
  description: "incidentally ceramic potable forgery",
  owner: {
    id: 791088,
    name: "<value>",
    email: "Horace.Pfannerstill@yahoo.com",
    username: "Jody.Kerluke",
  },
  tileCount: 999244,
};
```

## Fields

| Field                                                              | Type                                                               | Required                                                           | Description                                                        |
| ------------------------------------------------------------------ | ------------------------------------------------------------------ | ------------------------------------------------------------------ | ------------------------------------------------------------------ |
| `id`                                                               | *number*                                                           | :heavy_check_mark:                                                 | Dashboard ID                                                       |
| `name`                                                             | *string*                                                           | :heavy_check_mark:                                                 | Dashboard name is required                                         |
| `description`                                                      | *string*                                                           | :heavy_check_mark:                                                 | Dashboard description                                              |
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