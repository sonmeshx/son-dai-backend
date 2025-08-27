# DashboardTile

Dashboard tile model for database operations

## Example Usage

```typescript
import { DashboardTile } from "@meshxdata/dai/models";

let value: DashboardTile = {
  title: "<value>",
  tileType: "<value>",
  positionX: 977847,
  positionY: 618323,
  dashboardId: 576054,
  tileId: 995127,
};
```

## Fields

| Field                                                          | Type                                                           | Required                                                       | Description                                                    |
| -------------------------------------------------------------- | -------------------------------------------------------------- | -------------------------------------------------------------- | -------------------------------------------------------------- |
| `createdAt`                                                    | *string*                                                       | :heavy_minus_sign:                                             | N/A                                                            |
| `updatedAt`                                                    | *string*                                                       | :heavy_minus_sign:                                             | N/A                                                            |
| `title`                                                        | *string*                                                       | :heavy_check_mark:                                             | N/A                                                            |
| `tileType`                                                     | *string*                                                       | :heavy_check_mark:                                             | N/A                                                            |
| `positionX`                                                    | *number*                                                       | :heavy_check_mark:                                             | N/A                                                            |
| `positionY`                                                    | *number*                                                       | :heavy_check_mark:                                             | N/A                                                            |
| `width`                                                        | *number*                                                       | :heavy_minus_sign:                                             | N/A                                                            |
| `height`                                                       | *number*                                                       | :heavy_minus_sign:                                             | N/A                                                            |
| `config`                                                       | [models.DashboardTileConfig](../models/dashboardtileconfig.md) | :heavy_minus_sign:                                             | N/A                                                            |
| `dashboardId`                                                  | *number*                                                       | :heavy_check_mark:                                             | N/A                                                            |
| `tileId`                                                       | *number*                                                       | :heavy_check_mark:                                             | N/A                                                            |