# MetricResponse

Model for metric response with relationships

## Example Usage

```typescript
import { MetricResponse } from "@meshxdata/dai/models";

let value: MetricResponse = {
  name: "<value>",
  type: "<value>",
  refreshInterval: 90697,
  id: 657037,
  ownerId: 508440,
};
```

## Fields

| Field                 | Type                  | Required              | Description           |
| --------------------- | --------------------- | --------------------- | --------------------- |
| `name`                | *string*              | :heavy_check_mark:    | N/A                   |
| `type`                | *string*              | :heavy_check_mark:    | N/A                   |
| `source`              | *string*              | :heavy_minus_sign:    | Source of metric data |
| `refreshInterval`     | *number*              | :heavy_check_mark:    | N/A                   |
| `sqlQueryTemplate`    | *string*              | :heavy_minus_sign:    | N/A                   |
| `parameters`          | Record<string, *any*> | :heavy_minus_sign:    | N/A                   |
| `id`                  | *number*              | :heavy_check_mark:    | N/A                   |
| `ownerId`             | *number*              | :heavy_check_mark:    | N/A                   |