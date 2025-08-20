# PopulatedDashboardTile

Dashboard tile with populated data

## Example Usage

```typescript
import { PopulatedDashboardTile } from "@meshxdata/dai/models";

let value: PopulatedDashboardTile = {
  tileId: "<id>",
  data: {},
};
```

## Fields

| Field                                                                                | Type                                                                                 | Required                                                                             | Description                                                                          |
| ------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------ |
| `tileId`                                                                             | *string*                                                                             | :heavy_check_mark:                                                                   | N/A                                                                                  |
| `name`                                                                               | *string*                                                                             | :heavy_minus_sign:                                                                   | N/A                                                                                  |
| `productName`                                                                        | *string*                                                                             | :heavy_minus_sign:                                                                   | N/A                                                                                  |
| `unit`                                                                               | *string*                                                                             | :heavy_minus_sign:                                                                   | N/A                                                                                  |
| `data`                                                                               | [models.PopulatedTileData](../models/populatedtiledata.md)                           | :heavy_check_mark:                                                                   | Data populated for a tile when rendering                                             |
| `changeDirection`                                                                    | [models.ChangeDirection](../models/changedirection.md)                               | :heavy_minus_sign:                                                                   | Direction of change for metrics                                                      |
| `metadata`                                                                           | [models.PopulatedDashboardTileMetadata](../models/populateddashboardtilemetadata.md) | :heavy_minus_sign:                                                                   | N/A                                                                                  |