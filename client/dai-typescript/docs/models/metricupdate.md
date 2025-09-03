# MetricUpdate

Model for updating a metric - all fields optional

## Example Usage

```typescript
import { MetricUpdate } from "@meshxdata/dai/models";

let value: MetricUpdate = {};
```

## Fields

| Field                                                          | Type                                                           | Required                                                       | Description                                                    |
| -------------------------------------------------------------- | -------------------------------------------------------------- | -------------------------------------------------------------- | -------------------------------------------------------------- |
| `name`                                                         | *string*                                                       | :heavy_minus_sign:                                             | Metric name                                                    |
| `type`                                                         | [models.MetricType](../models/metrictype.md)                   | :heavy_minus_sign:                                             | N/A                                                            |
| `source`                                                       | [models.MetricSource](../models/metricsource.md)               | :heavy_minus_sign:                                             | Source of metric                                               |
| `changeDirection`                                              | [models.ChangeDirection](../models/changedirection.md)         | :heavy_minus_sign:                                             | N/A                                                            |
| `targetValue`                                                  | *number*                                                       | :heavy_minus_sign:                                             | N/A                                                            |
| `refreshInterval`                                              | *number*                                                       | :heavy_minus_sign:                                             | Refresh interval must be positive                              |
| `paramsPrediction`                                             | [models.PredictionParams](../models/predictionparams.md)       | :heavy_minus_sign:                                             | N/A                                                            |
| `paramsTarget`                                                 | [models.TargetParams](../models/targetparams.md)               | :heavy_minus_sign:                                             | N/A                                                            |
| `paramsMovingAverage`                                          | [models.MovingAverageParams](../models/movingaverageparams.md) | :heavy_minus_sign:                                             | N/A                                                            |
| `paramsCustom`                                                 | [models.CustomParams](../models/customparams.md)               | :heavy_minus_sign:                                             | N/A                                                            |
| `aggregation`                                                  | *string*                                                       | :heavy_minus_sign:                                             | N/A                                                            |
| `dateColumn`                                                   | *string*                                                       | :heavy_minus_sign:                                             | N/A                                                            |
| `filters`                                                      | Record<string, *string*>                                       | :heavy_minus_sign:                                             | N/A                                                            |
| `tableName`                                                    | *string*                                                       | :heavy_minus_sign:                                             | N/A                                                            |
| `timeResolution`                                               | *string*                                                       | :heavy_minus_sign:                                             | N/A                                                            |
| `unit`                                                         | *string*                                                       | :heavy_minus_sign:                                             | N/A                                                            |
| `catalog`                                                      | *string*                                                       | :heavy_minus_sign:                                             | N/A                                                            |
| `dbSchema`                                                     | *string*                                                       | :heavy_minus_sign:                                             | N/A                                                            |
| `valueColumn`                                                  | *string*                                                       | :heavy_minus_sign:                                             | N/A                                                            |
| `qualityTableSuffix`                                           | *string*                                                       | :heavy_minus_sign:                                             | N/A                                                            |
| `secondaryDimension`                                           | *string*                                                       | :heavy_minus_sign:                                             | N/A                                                            |
| `derivedValues`                                                | *string*[]                                                     | :heavy_minus_sign:                                             | N/A                                                            |
| `format`                                                       | *number*                                                       | :heavy_minus_sign:                                             | N/A                                                            |