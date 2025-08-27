# MetricCreate

Model for creating a new metric

## Example Usage

```typescript
import { MetricCreate } from "@meshxdata/dai/models";

let value: MetricCreate = {
  name: "<value>",
  type: "PREVIOUS_MONTH",
  refreshInterval: 418456,
  aggregation: "<value>",
  dateColumn: "<value>",
  filters: {
    "key": "<value>",
    "key1": "<value>",
  },
  tableName: "<value>",
  timeResolution: "<value>",
  unit: "watt",
  catalog: "<value>",
  dbSchema: "<value>",
  valueColumn: "<value>",
  qualityTableSuffix: "<value>",
  ownerId: 504227,
};
```

## Fields

| Field                                                          | Type                                                           | Required                                                       | Description                                                    |
| -------------------------------------------------------------- | -------------------------------------------------------------- | -------------------------------------------------------------- | -------------------------------------------------------------- |
| `name`                                                         | *string*                                                       | :heavy_check_mark:                                             | N/A                                                            |
| `type`                                                         | [models.MetricType](../models/metrictype.md)                   | :heavy_check_mark:                                             | N/A                                                            |
| `changeDirection`                                              | [models.ChangeDirection](../models/changedirection.md)         | :heavy_minus_sign:                                             | N/A                                                            |
| `targetValue`                                                  | *number*                                                       | :heavy_minus_sign:                                             | N/A                                                            |
| `refreshInterval`                                              | *number*                                                       | :heavy_check_mark:                                             | N/A                                                            |
| `paramsPrediction`                                             | [models.PredictionParams](../models/predictionparams.md)       | :heavy_minus_sign:                                             | N/A                                                            |
| `paramsTarget`                                                 | [models.TargetParams](../models/targetparams.md)               | :heavy_minus_sign:                                             | N/A                                                            |
| `paramsMovingAverage`                                          | [models.MovingAverageParams](../models/movingaverageparams.md) | :heavy_minus_sign:                                             | N/A                                                            |
| `paramsCustom`                                                 | [models.CustomParams](../models/customparams.md)               | :heavy_minus_sign:                                             | N/A                                                            |
| `aggregation`                                                  | *string*                                                       | :heavy_check_mark:                                             | N/A                                                            |
| `dateColumn`                                                   | *string*                                                       | :heavy_check_mark:                                             | N/A                                                            |
| `filters`                                                      | Record<string, *string*>                                       | :heavy_check_mark:                                             | N/A                                                            |
| `tableName`                                                    | *string*                                                       | :heavy_check_mark:                                             | N/A                                                            |
| `timeResolution`                                               | *string*                                                       | :heavy_check_mark:                                             | N/A                                                            |
| `unit`                                                         | *string*                                                       | :heavy_check_mark:                                             | N/A                                                            |
| `catalog`                                                      | *string*                                                       | :heavy_check_mark:                                             | N/A                                                            |
| `dbSchema`                                                     | *string*                                                       | :heavy_check_mark:                                             | N/A                                                            |
| `valueColumn`                                                  | *string*                                                       | :heavy_check_mark:                                             | N/A                                                            |
| `qualityTableSuffix`                                           | *string*                                                       | :heavy_check_mark:                                             | N/A                                                            |
| `secondaryDimension`                                           | *string*                                                       | :heavy_minus_sign:                                             | N/A                                                            |
| `derivedValues`                                                | *string*[]                                                     | :heavy_minus_sign:                                             | N/A                                                            |
| `format`                                                       | *number*                                                       | :heavy_minus_sign:                                             | N/A                                                            |
| `ownerId`                                                      | *number*                                                       | :heavy_check_mark:                                             | Owner ID must be a positive integer                            |