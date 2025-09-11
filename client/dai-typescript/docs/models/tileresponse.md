# TileResponse

Model for tile responses - includes all fields from Tile but as a
response model.

## Example Usage

```typescript
import { TileResponse } from "@meshxdata/dai/models";

let value: TileResponse = {
  id: 360391,
  name: "<value>",
  description: "midst ugh joyously",
  type: "REFERENCE_METRICS",
  config: {
    "key": "<value>",
    "key1": "<value>",
  },
  productName: "<value>",
  productUrn: "<value>",
  tileMetadata: {
    "key": "<value>",
    "key1": "<value>",
    "key2": "<value>",
  },
  tags: [
    "<value 1>",
    "<value 2>",
  ],
  organizationId: 474946,
  ownerId: 603968,
};
```

## Fields

| Field                                    | Type                                     | Required                                 | Description                              |
| ---------------------------------------- | ---------------------------------------- | ---------------------------------------- | ---------------------------------------- |
| `id`                                     | *number*                                 | :heavy_check_mark:                       | N/A                                      |
| `name`                                   | *string*                                 | :heavy_check_mark:                       | N/A                                      |
| `description`                            | *string*                                 | :heavy_check_mark:                       | N/A                                      |
| `type`                                   | [models.TileType](../models/tiletype.md) | :heavy_check_mark:                       | Enum for tile types                      |
| `config`                                 | Record<string, *any*>                    | :heavy_check_mark:                       | N/A                                      |
| `productName`                            | *string*                                 | :heavy_check_mark:                       | N/A                                      |
| `productUrn`                             | *string*                                 | :heavy_check_mark:                       | N/A                                      |
| `tileMetadata`                           | Record<string, *any*>                    | :heavy_check_mark:                       | N/A                                      |
| `tags`                                   | *string*[]                               | :heavy_check_mark:                       | N/A                                      |
| `organizationId`                         | *number*                                 | :heavy_check_mark:                       | N/A                                      |
| `ownerId`                                | *number*                                 | :heavy_check_mark:                       | N/A                                      |