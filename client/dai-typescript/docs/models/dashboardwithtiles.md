# DashboardWithTiles

Dashboard with embedded tile details

## Example Usage

```typescript
import { DashboardWithTiles } from "@meshxdata/dai/models";

let value: DashboardWithTiles = {
  id: "<id>",
  name: "<value>",
  tiles: [
    {
      name: "<value>",
      config: {},
      id: "5f85f36d6dfecacc68428a46",
    },
  ],
};
```

## Fields

| Field                                                                        | Type                                                                         | Required                                                                     | Description                                                                  |
| ---------------------------------------------------------------------------- | ---------------------------------------------------------------------------- | ---------------------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| `id`                                                                         | *string*                                                                     | :heavy_check_mark:                                                           | N/A                                                                          |
| `name`                                                                       | *string*                                                                     | :heavy_check_mark:                                                           | N/A                                                                          |
| `description`                                                                | *string*                                                                     | :heavy_minus_sign:                                                           | N/A                                                                          |
| `imageUrl`                                                                   | *string*                                                                     | :heavy_minus_sign:                                                           | N/A                                                                          |
| `tiles`                                                                      | [models.TileOutput](../models/tileoutput.md)[]                               | :heavy_minus_sign:                                                           | N/A                                                                          |
| `organizationId`                                                             | *string*                                                                     | :heavy_minus_sign:                                                           | N/A                                                                          |
| `metadata`                                                                   | [models.DashboardWithTilesMetadata](../models/dashboardwithtilesmetadata.md) | :heavy_minus_sign:                                                           | N/A                                                                          |