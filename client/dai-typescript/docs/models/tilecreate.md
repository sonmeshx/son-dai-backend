# TileCreate

Model for creating a new tile

## Example Usage

```typescript
import { TileCreate } from "@meshxdata/dai/models";

let value: TileCreate = {
  name: "<value>",
  description:
    "monthly omelet recommendation huzzah gosh yahoo whoever until hollow",
  productName: "<value>",
  organizationId: 921507,
  ownerId: 156391,
};
```

## Fields

| Field                 | Type                  | Required              | Description           |
| --------------------- | --------------------- | --------------------- | --------------------- |
| `name`                | *string*              | :heavy_check_mark:    | N/A                   |
| `description`         | *string*              | :heavy_check_mark:    | N/A                   |
| `config`              | Record<string, *any*> | :heavy_minus_sign:    | N/A                   |
| `productName`         | *string*              | :heavy_check_mark:    | N/A                   |
| `tileMetadata`        | Record<string, *any*> | :heavy_minus_sign:    | N/A                   |
| `tags`                | *string*[]            | :heavy_minus_sign:    | N/A                   |
| `organizationId`      | *number*              | :heavy_check_mark:    | N/A                   |
| `ownerId`             | *number*              | :heavy_check_mark:    | N/A                   |