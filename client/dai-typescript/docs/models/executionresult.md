# ExecutionResult

## Example Usage

```typescript
import { ExecutionResult } from "@meshxdata/dai/models";

let value: ExecutionResult = {
  resultType: "<value>",
  success: false,
};
```

## Fields

| Field                            | Type                             | Required                         | Description                      |
| -------------------------------- | -------------------------------- | -------------------------------- | -------------------------------- |
| `resultType`                     | *string*                         | :heavy_check_mark:               | N/A                              |
| `success`                        | *boolean*                        | :heavy_check_mark:               | N/A                              |
| `error`                          | *string*                         | :heavy_minus_sign:               | N/A                              |
| `retrySuggested`                 | *boolean*                        | :heavy_minus_sign:               | N/A                              |
| `connectionError`                | *boolean*                        | :heavy_minus_sign:               | N/A                              |
| `value`                          | *any*                            | :heavy_minus_sign:               | N/A                              |
| `rows`                           | [models.Row](../models/row.md)[] | :heavy_minus_sign:               | N/A                              |
| `rowCount`                       | *number*                         | :heavy_minus_sign:               | N/A                              |
| `title`                          | *string*                         | :heavy_minus_sign:               | N/A                              |