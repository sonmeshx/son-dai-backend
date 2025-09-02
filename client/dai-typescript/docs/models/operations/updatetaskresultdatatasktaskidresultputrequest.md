# UpdateTaskResultDataTaskTaskIdResultPutRequest

## Example Usage

```typescript
import { UpdateTaskResultDataTaskTaskIdResultPutRequest } from "@meshxdata/dai/models/operations";

let value: UpdateTaskResultDataTaskTaskIdResultPutRequest = {
  taskId: "<id>",
  metricValueUpdate: {
    metricValue: {
      "key": "<value>",
      "key1": "<value>",
    },
    status: "CANCELLED",
  },
};
```

## Fields

| Field                                                         | Type                                                          | Required                                                      | Description                                                   |
| ------------------------------------------------------------- | ------------------------------------------------------------- | ------------------------------------------------------------- | ------------------------------------------------------------- |
| `taskId`                                                      | *string*                                                      | :heavy_check_mark:                                            | N/A                                                           |
| `metricValueUpdate`                                           | [models.MetricValueUpdate](../../models/metricvalueupdate.md) | :heavy_check_mark:                                            | N/A                                                           |