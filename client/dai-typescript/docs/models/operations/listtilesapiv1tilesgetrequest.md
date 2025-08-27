# ListTilesApiV1TilesGetRequest

## Example Usage

```typescript
import { ListTilesApiV1TilesGetRequest } from "@meshxdata/dai/models/operations";

let value: ListTilesApiV1TilesGetRequest = {
  organizationId: 223711,
};
```

## Fields

| Field               | Type                | Required            | Description         |
| ------------------- | ------------------- | ------------------- | ------------------- |
| `organizationId`    | *number*            | :heavy_check_mark:  | Organization ID     |
| `page`              | *number*            | :heavy_minus_sign:  | Page number         |
| `size`              | *number*            | :heavy_minus_sign:  | Page size           |
| `search`            | *string*            | :heavy_minus_sign:  | Search by tile name |