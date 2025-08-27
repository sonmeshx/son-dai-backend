# TileResponse

Model for tile responses - includes all fields from Tile but as a
response model.

## Example Usage

```typescript
import { TileResponse } from "@meshxdata/dai/models";

let value: TileResponse = {
  id: 360391,
  name: "<value>",
  config: {},
  productName: "<value>",
  tileMetadata: {},
  tags: [
    "<value 1>",
    "<value 2>",
    "<value 3>",
  ],
  organizationId: 85420,
  ownerId: 638538,
};
```

## Fields

| Field                                                                    | Type                                                                     | Required                                                                 | Description                                                              |
| ------------------------------------------------------------------------ | ------------------------------------------------------------------------ | ------------------------------------------------------------------------ | ------------------------------------------------------------------------ |
| `id`                                                                     | *number*                                                                 | :heavy_check_mark:                                                       | N/A                                                                      |
| `name`                                                                   | *string*                                                                 | :heavy_check_mark:                                                       | N/A                                                                      |
| `description`                                                            | *string*                                                                 | :heavy_minus_sign:                                                       | N/A                                                                      |
| `config`                                                                 | [models.TileResponseConfig](../models/tileresponseconfig.md)             | :heavy_check_mark:                                                       | N/A                                                                      |
| `productName`                                                            | *string*                                                                 | :heavy_check_mark:                                                       | N/A                                                                      |
| `tileMetadata`                                                           | [models.TileResponseTileMetadata](../models/tileresponsetilemetadata.md) | :heavy_check_mark:                                                       | N/A                                                                      |
| `tags`                                                                   | *string*[]                                                               | :heavy_check_mark:                                                       | N/A                                                                      |
| `organizationId`                                                         | *number*                                                                 | :heavy_check_mark:                                                       | N/A                                                                      |
| `ownerId`                                                                | *number*                                                                 | :heavy_check_mark:                                                       | N/A                                                                      |
| `createdAt`                                                              | *string*                                                                 | :heavy_minus_sign:                                                       | N/A                                                                      |
| `updatedAt`                                                              | *string*                                                                 | :heavy_minus_sign:                                                       | N/A                                                                      |