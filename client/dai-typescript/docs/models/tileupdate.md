# TileUpdate

Model for updating a tile - all fields optional

## Example Usage

```typescript
import { TileUpdate } from "@meshxdata/dai/models";

let value: TileUpdate = {
  name: "<value>",
  description: null,
  type: "SIMPLE_METRIC",
  config: {},
  productName: "<value>",
  productUrn: "<value>",
  tileMetadata: {
    "key": "<value>",
  },
  tags: [
    "<value 1>",
    "<value 2>",
  ],
};
```

## Fields

| Field                                    | Type                                     | Required                                 | Description                              |
| ---------------------------------------- | ---------------------------------------- | ---------------------------------------- | ---------------------------------------- |
| `name`                                   | *string*                                 | :heavy_check_mark:                       | N/A                                      |
| `description`                            | *string*                                 | :heavy_check_mark:                       | N/A                                      |
| `type`                                   | [models.TileType](../models/tiletype.md) | :heavy_check_mark:                       | N/A                                      |
| `config`                                 | Record<string, *any*>                    | :heavy_check_mark:                       | N/A                                      |
| `productName`                            | *string*                                 | :heavy_check_mark:                       | N/A                                      |
| `productUrn`                             | *string*                                 | :heavy_check_mark:                       | N/A                                      |
| `tileMetadata`                           | Record<string, *any*>                    | :heavy_check_mark:                       | N/A                                      |
| `tags`                                   | *string*[]                               | :heavy_check_mark:                       | N/A                                      |