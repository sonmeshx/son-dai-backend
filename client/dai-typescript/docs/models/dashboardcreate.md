# DashboardCreate

Model for creating a new dashboard (API input)

## Example Usage

```typescript
import { DashboardCreate } from "@meshxdata/dai/models";

let value: DashboardCreate = {
  name: "<value>",
  ownerId: 624830,
  organizationId: 10058,
};
```

## Fields

| Field                                                          | Type                                                           | Required                                                       | Description                                                    |
| -------------------------------------------------------------- | -------------------------------------------------------------- | -------------------------------------------------------------- | -------------------------------------------------------------- |
| `name`                                                         | *string*                                                       | :heavy_check_mark:                                             | Dashboard name is required                                     |
| `description`                                                  | *string*                                                       | :heavy_minus_sign:                                             | N/A                                                            |
| `isDraft`                                                      | *boolean*                                                      | :heavy_minus_sign:                                             | N/A                                                            |
| `isPublic`                                                     | *boolean*                                                      | :heavy_minus_sign:                                             | N/A                                                            |
| `imageUrl`                                                     | *string*                                                       | :heavy_minus_sign:                                             | N/A                                                            |
| `thumbnailUrl`                                                 | *string*                                                       | :heavy_minus_sign:                                             | N/A                                                            |
| `color`                                                        | *string*                                                       | :heavy_minus_sign:                                             | N/A                                                            |
| `tags`                                                         | *string*[]                                                     | :heavy_minus_sign:                                             | N/A                                                            |
| `meta`                                                         | [models.DashboardCreateMeta](../models/dashboardcreatemeta.md) | :heavy_minus_sign:                                             | N/A                                                            |
| `ownerId`                                                      | *number*                                                       | :heavy_check_mark:                                             | Owner ID must be a positive integer                            |
| `organizationId`                                               | *number*                                                       | :heavy_check_mark:                                             | Organization ID is mandatory and must be a positive integer    |