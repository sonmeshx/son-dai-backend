# MetricValueUpdate

Model for updating task with metric values

## Example Usage

```typescript
import { MetricValueUpdate } from "@meshxdata/dai/models";

let value: MetricValueUpdate = {
  metricValue: {},
  status: "PENDING",
};
```

## Fields

| Field                                        | Type                                         | Required                                     | Description                                  |
| -------------------------------------------- | -------------------------------------------- | -------------------------------------------- | -------------------------------------------- |
| `metricValue`                                | Record<string, *any*>                        | :heavy_check_mark:                           | The metric value data                        |
| `status`                                     | [models.TaskStatus](../models/taskstatus.md) | :heavy_check_mark:                           | Status of a data query task                  |
| `errorMessage`                               | *string*                                     | :heavy_minus_sign:                           | Error message if task failed                 |