# MetricResponse

Model for metric response with relationships

## Example Usage

```typescript
import { MetricResponse } from "@meshxdata/dai/models";

let value: MetricResponse = {
  name: "<value>",
  type: "PREVIOUS_DAY",
  refreshInterval: 657037,
  aggregation: "<value>",
  dateColumn: "<value>",
  filters: {
    "key": "<value>",
    "key1": "<value>",
  },
  tableName: "<value>",
  timeResolution: "<value>",
  unit: "pascal",
  catalog: "<value>",
  dbSchema: "<value>",
  valueColumn: "<value>",
  qualityTableSuffix: "<value>",
  id: 766777,
  ownerId: 177313,
  createdAt: "1714209073423",
  updatedAt: "1735673207652",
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
| `id`                                                           | *number*                                                       | :heavy_check_mark:                                             | N/A                                                            |
| `ownerId`                                                      | *number*                                                       | :heavy_check_mark:                                             | N/A                                                            |
| `createdAt`                                                    | *string*                                                       | :heavy_check_mark:                                             | N/A                                                            |
| `updatedAt`                                                    | *string*                                                       | :heavy_check_mark:                                             | N/A                                                            |