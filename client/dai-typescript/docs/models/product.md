# Product

## Example Usage

```typescript
import { Product } from "@meshxdata/dai/models";

let value: Product = {
  identifier: "<value>",
  urn: "<value>",
  name: "<value>",
  description: "forenenst huzzah oh excitable",
  label: "<value>",
  createdAt: new Date("2024-10-15T16:33:45.672Z"),
  state: {
    code: "<value>",
    reason: "<value>",
    healthy: true,
  },
  hostMeshIdentifier: "<value>",
};
```

## Fields

| Field                                                                                         | Type                                                                                          | Required                                                                                      | Description                                                                                   |
| --------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| `identifier`                                                                                  | *string*                                                                                      | :heavy_check_mark:                                                                            | N/A                                                                                           |
| `urn`                                                                                         | *string*                                                                                      | :heavy_check_mark:                                                                            | N/A                                                                                           |
| `name`                                                                                        | *string*                                                                                      | :heavy_check_mark:                                                                            | N/A                                                                                           |
| `description`                                                                                 | *string*                                                                                      | :heavy_check_mark:                                                                            | N/A                                                                                           |
| `label`                                                                                       | *string*                                                                                      | :heavy_check_mark:                                                                            | N/A                                                                                           |
| `createdAt`                                                                                   | [Date](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Date) | :heavy_check_mark:                                                                            | N/A                                                                                           |
| `state`                                                                                       | [models.BackendDataSchemaCommonEntityState](../models/backenddataschemacommonentitystate.md)  | :heavy_check_mark:                                                                            | Entity state.                                                                                 |
| `hostMeshIdentifier`                                                                          | *string*                                                                                      | :heavy_check_mark:                                                                            | N/A                                                                                           |
| `isSystem`                                                                                    | *boolean*                                                                                     | :heavy_minus_sign:                                                                            | N/A                                                                                           |
| `owner`                                                                                       | *models.OptionalNullableStr*                                                                  | :heavy_minus_sign:                                                                            | N/A                                                                                           |
| `table`                                                                                       | *models.OptionalNullableTable*                                                                | :heavy_minus_sign:                                                                            | N/A                                                                                           |