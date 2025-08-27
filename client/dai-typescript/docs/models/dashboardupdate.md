# DashboardUpdate

Model for updating dashboard information - all fields optional

## Example Usage

```typescript
import { DashboardUpdate } from "@meshxdata/dai/models";

let value: DashboardUpdate = {};
```

## Fields

| Field                                                          | Type                                                           | Required                                                       | Description                                                    |
| -------------------------------------------------------------- | -------------------------------------------------------------- | -------------------------------------------------------------- | -------------------------------------------------------------- |
| `name`                                                         | *string*                                                       | :heavy_minus_sign:                                             | Dashboard name                                                 |
| `description`                                                  | *string*                                                       | :heavy_minus_sign:                                             | N/A                                                            |
| `isDraft`                                                      | *boolean*                                                      | :heavy_minus_sign:                                             | N/A                                                            |
| `isPublic`                                                     | *boolean*                                                      | :heavy_minus_sign:                                             | N/A                                                            |
| `imageUrl`                                                     | *string*                                                       | :heavy_minus_sign:                                             | N/A                                                            |
| `thumbnailUrl`                                                 | *string*                                                       | :heavy_minus_sign:                                             | N/A                                                            |
| `color`                                                        | *string*                                                       | :heavy_minus_sign:                                             | N/A                                                            |
| `tags`                                                         | *string*[]                                                     | :heavy_minus_sign:                                             | N/A                                                            |
| `meta`                                                         | [models.DashboardUpdateMeta](../models/dashboardupdatemeta.md) | :heavy_minus_sign:                                             | N/A                                                            |