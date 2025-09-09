# MetricResponse

Model for metric response with relationships

## Example Usage

```typescript
import { MetricResponse } from "@meshxdata/dai/models";

let value: MetricResponse = {
  name: "<value>",
  type: "PREVIOUS_DAY",
  refreshInterval: 657037,
  id: 508440,
  ownerId: 376873,
};
```

## Fields

| Field                                                                  | Type                                                                   | Required                                                               | Description                                                            |
| ---------------------------------------------------------------------- | ---------------------------------------------------------------------- | ---------------------------------------------------------------------- | ---------------------------------------------------------------------- |
| `name`                                                                 | *string*                                                               | :heavy_check_mark:                                                     | N/A                                                                    |
| `type`                                                                 | [models.MetricType](../models/metrictype.md)                           | :heavy_check_mark:                                                     | N/A                                                                    |
| `source`                                                               | [models.MetricSource](../models/metricsource.md)                       | :heavy_minus_sign:                                                     | Source of metric                                                       |
| `refreshInterval`                                                      | *number*                                                               | :heavy_check_mark:                                                     | N/A                                                                    |
| `sqlQueryTemplate`                                                     | *string*                                                               | :heavy_minus_sign:                                                     | N/A                                                                    |
| `parameters`                                                           | Record<string, *any*>                                                  | :heavy_minus_sign:                                                     | N/A                                                                    |
| `changeDirection`                                                      | [models.ChangeDirection](../models/changedirection.md)                 | :heavy_minus_sign:                                                     | N/A                                                                    |
| `targetValue`                                                          | *number*                                                               | :heavy_minus_sign:                                                     | N/A                                                                    |
| `paramsPrediction`                                                     | [models.PredictionParams](../models/predictionparams.md)               | :heavy_minus_sign:                                                     | N/A                                                                    |
| `paramsTarget`                                                         | [models.TargetParams](../models/targetparams.md)                       | :heavy_minus_sign:                                                     | N/A                                                                    |
| `paramsMovingAverage`                                                  | [models.MovingAverageParams](../models/movingaverageparams.md)         | :heavy_minus_sign:                                                     | N/A                                                                    |
| `paramsCustom`                                                         | [models.CustomParams](../models/customparams.md)                       | :heavy_minus_sign:                                                     | N/A                                                                    |
| `predictionMetadata`                                                   | [models.PredictionMetadataTable](../models/predictionmetadatatable.md) | :heavy_minus_sign:                                                     | N/A                                                                    |
| `aggregation`                                                          | [models.Aggregation](../models/aggregation.md)                         | :heavy_minus_sign:                                                     | N/A                                                                    |
| `dateColumn`                                                           | *string*                                                               | :heavy_minus_sign:                                                     | N/A                                                                    |
| `filters`                                                              | Record<string, *string*>                                               | :heavy_minus_sign:                                                     | N/A                                                                    |
| `tableName`                                                            | *string*                                                               | :heavy_minus_sign:                                                     | N/A                                                                    |
| `timeResolution`                                                       | [models.TimeResolution](../models/timeresolution.md)                   | :heavy_minus_sign:                                                     | N/A                                                                    |
| `unit`                                                                 | *string*                                                               | :heavy_minus_sign:                                                     | N/A                                                                    |
| `catalog`                                                              | *string*                                                               | :heavy_minus_sign:                                                     | N/A                                                                    |
| `dbSchema`                                                             | *string*                                                               | :heavy_minus_sign:                                                     | N/A                                                                    |
| `valueColumn`                                                          | *string*                                                               | :heavy_minus_sign:                                                     | N/A                                                                    |
| `qualityTableSuffix`                                                   | *string*                                                               | :heavy_minus_sign:                                                     | N/A                                                                    |
| `secondaryDimension`                                                   | *string*                                                               | :heavy_minus_sign:                                                     | N/A                                                                    |
| `derivedValues`                                                        | *string*[]                                                             | :heavy_minus_sign:                                                     | N/A                                                                    |
| `format`                                                               | *number*                                                               | :heavy_minus_sign:                                                     | N/A                                                                    |
| `id`                                                                   | *number*                                                               | :heavy_check_mark:                                                     | N/A                                                                    |
| `ownerId`                                                              | *number*                                                               | :heavy_check_mark:                                                     | N/A                                                                    |