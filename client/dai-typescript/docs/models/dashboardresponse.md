# DashboardResponse

## Example Usage

```typescript
import { DashboardResponse } from "@meshxdata/dai/models";

let value: DashboardResponse = {
  name: "<value>",
  owner: {
    id: 340881,
    name: "<value>",
    email: "Giovani75@hotmail.com",
    username: "Frank.Jacobi",
  },
};
```

## Fields

| Field                                                              | Type                                                               | Required                                                           | Description                                                        |
| ------------------------------------------------------------------ | ------------------------------------------------------------------ | ------------------------------------------------------------------ | ------------------------------------------------------------------ |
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
| `owner`                                                            | [models.DashboardOwnerInfo](../models/dashboardownerinfo.md)       | :heavy_check_mark:                                                 | Owner information for dashboard response                           |