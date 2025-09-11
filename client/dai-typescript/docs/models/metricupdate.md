# MetricUpdate

Model for updating a metric - all fields optional

## Example Usage

```typescript
import { MetricUpdate } from "@meshxdata/dai/models";

let value: MetricUpdate = {};
```

## Fields

| Field                 | Type                  | Required              | Description           |
| --------------------- | --------------------- | --------------------- | --------------------- |
| `name`                | *string*              | :heavy_minus_sign:    | N/A                   |
| `type`                | *string*              | :heavy_minus_sign:    | N/A                   |
| `source`              | *string*              | :heavy_minus_sign:    | N/A                   |
| `refreshInterval`     | *number*              | :heavy_minus_sign:    | N/A                   |
| `sqlQueryTemplate`    | *string*              | :heavy_minus_sign:    | N/A                   |
| `parameters`          | Record<string, *any*> | :heavy_minus_sign:    | N/A                   |