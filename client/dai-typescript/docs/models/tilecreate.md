# TileCreate

Model for creating a new tile

## Example Usage

```typescript
import { TileCreate } from "@meshxdata/dai/models";

let value: TileCreate = {
  name: "<value>",
  description:
    "monthly omelet recommendation huzzah gosh yahoo whoever until hollow",
  type: "REFERENCE_METRICS",
  productName: "<value>",
  productUrn: "<value>",
  organizationId: 921507,
  ownerId: 156391,
};
```

## Fields

| Field                                    | Type                                     | Required                                 | Description                              |
| ---------------------------------------- | ---------------------------------------- | ---------------------------------------- | ---------------------------------------- |
| `name`                                   | *string*                                 | :heavy_check_mark:                       | N/A                                      |
| `description`                            | *string*                                 | :heavy_check_mark:                       | N/A                                      |
| `type`                                   | [models.TileType](../models/tiletype.md) | :heavy_check_mark:                       | Enum for tile types                      |
| `config`                                 | Record<string, *any*>                    | :heavy_minus_sign:                       | N/A                                      |
| `productName`                            | *string*                                 | :heavy_check_mark:                       | N/A                                      |
| `productUrn`                             | *string*                                 | :heavy_check_mark:                       | N/A                                      |
| `tileMetadata`                           | Record<string, *any*>                    | :heavy_minus_sign:                       | N/A                                      |
| `tags`                                   | *string*[]                               | :heavy_minus_sign:                       | N/A                                      |
| `organizationId`                         | *number*                                 | :heavy_check_mark:                       | N/A                                      |
| `ownerId`                                | *number*                                 | :heavy_check_mark:                       | N/A                                      |