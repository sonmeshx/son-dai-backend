# MetricValue

## Example Usage

```typescript
import { MetricValue } from "@meshxdata/dai/models";

let value: MetricValue = {
  metricName: "<value>",
};
```

## Fields

| Field                                                          | Type                                                           | Required                                                       | Description                                                    |
| -------------------------------------------------------------- | -------------------------------------------------------------- | -------------------------------------------------------------- | -------------------------------------------------------------- |
| `metricName`                                                   | *string*                                                       | :heavy_check_mark:                                             | Name of the reference metric (e.g., "Yesterday", "Target 90%") |
| `metricId`                                                     | *number*                                                       | :heavy_minus_sign:                                             | ID of the reference metric                                     |
| `value`                                                        | *number*                                                       | :heavy_minus_sign:                                             | The reference value                                            |