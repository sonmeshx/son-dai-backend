# TileCreate

Model for creating a new tile

## Example Usage

```typescript
import { TileCreate } from "@meshxdata/dai/models";

let value: TileCreate = {
  name: "<value>",
  productName: "<value>",
  organizationId: 546564,
  ownerId: 848639,
};
```

## Fields

| Field                                                                | Type                                                                 | Required                                                             | Description                                                          |
| -------------------------------------------------------------------- | -------------------------------------------------------------------- | -------------------------------------------------------------------- | -------------------------------------------------------------------- |
| `name`                                                               | *string*                                                             | :heavy_check_mark:                                                   | N/A                                                                  |
| `description`                                                        | *string*                                                             | :heavy_minus_sign:                                                   | N/A                                                                  |
| `config`                                                             | [models.TileCreateConfig](../models/tilecreateconfig.md)             | :heavy_minus_sign:                                                   | N/A                                                                  |
| `productName`                                                        | *string*                                                             | :heavy_check_mark:                                                   | N/A                                                                  |
| `tileMetadata`                                                       | [models.TileCreateTileMetadata](../models/tilecreatetilemetadata.md) | :heavy_minus_sign:                                                   | N/A                                                                  |
| `tags`                                                               | *string*[]                                                           | :heavy_minus_sign:                                                   | N/A                                                                  |
| `organizationId`                                                     | *number*                                                             | :heavy_check_mark:                                                   | N/A                                                                  |
| `ownerId`                                                            | *number*                                                             | :heavy_check_mark:                                                   | N/A                                                                  |