# MetricCreate

Model for creating a new metric

## Example Usage

```typescript
import { MetricCreate } from "@meshxdata/dai/models";

let value: MetricCreate = {
  name: "<value>",
  type: "<value>",
  refreshInterval: 335465,
  ownerId: 418456,
};
```

## Fields

| Field                               | Type                                | Required                            | Description                         |
| ----------------------------------- | ----------------------------------- | ----------------------------------- | ----------------------------------- |
| `name`                              | *string*                            | :heavy_check_mark:                  | N/A                                 |
| `type`                              | *string*                            | :heavy_check_mark:                  | N/A                                 |
| `source`                            | *string*                            | :heavy_minus_sign:                  | Source of metric data               |
| `refreshInterval`                   | *number*                            | :heavy_check_mark:                  | N/A                                 |
| `sqlQueryTemplate`                  | *string*                            | :heavy_minus_sign:                  | N/A                                 |
| `parameters`                        | Record<string, *any*>               | :heavy_minus_sign:                  | N/A                                 |
| `ownerId`                           | *number*                            | :heavy_check_mark:                  | Owner ID must be a positive integer |