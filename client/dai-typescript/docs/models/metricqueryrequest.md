# MetricQueryRequest

Request for querying metric data

## Example Usage

```typescript
import { MetricQueryRequest } from "@meshxdata/dai/models";

let value: MetricQueryRequest = {
  metricId: 232269,
  params: {},
};
```

## Fields

| Field                                                      | Type                                                       | Required                                                   | Description                                                |
| ---------------------------------------------------------- | ---------------------------------------------------------- | ---------------------------------------------------------- | ---------------------------------------------------------- |
| `metricId`                                                 | *number*                                                   | :heavy_check_mark:                                         | ID of the metric to query                                  |
| `params`                                                   | [models.MetricQueryParams](../models/metricqueryparams.md) | :heavy_check_mark:                                         | Parameters for metric data queries                         |