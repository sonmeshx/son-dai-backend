# PredictionMetadataTable

## Example Usage

```typescript
import { PredictionMetadataTable } from "@meshxdata/dai/models";

let value: PredictionMetadataTable = {
  modelName: "<value>",
  version: "<value>",
  trainingDate: "<value>",
  targetColumn: "<value>",
  timestampColumn: "<value>",
  featureColumns: [],
  metrics: {
    "key": 5916.77,
  },
  hyperparameters: {
    objective: "<value>",
    metric: "<value>",
    boostingType: "<value>",
    numLeaves: 209032,
    maxDepth: 211264,
    learningRate: 8507.9,
    numIterations: 882983,
    lambdaL1: 8574.93,
    lambdaL2: 6920.3,
    featureFraction: 5995.4,
    baggingFraction: 1407.87,
    baggingFreq: 112927,
    verbosity: 181243,
    seed: 434111,
  },
  trainingSamples: 138914,
  testSamples: 951538,
  modelPath: "<value>",
  metadataPath: "<value>",
};
```

## Fields

| Field                                                  | Type                                                   | Required                                               | Description                                            |
| ------------------------------------------------------ | ------------------------------------------------------ | ------------------------------------------------------ | ------------------------------------------------------ |
| `runId`                                                | *string*                                               | :heavy_minus_sign:                                     | N/A                                                    |
| `modelName`                                            | *string*                                               | :heavy_check_mark:                                     | N/A                                                    |
| `modelType`                                            | *string*                                               | :heavy_minus_sign:                                     | N/A                                                    |
| `version`                                              | *string*                                               | :heavy_check_mark:                                     | N/A                                                    |
| `trainingDate`                                         | *string*                                               | :heavy_check_mark:                                     | N/A                                                    |
| `targetColumn`                                         | *string*                                               | :heavy_check_mark:                                     | N/A                                                    |
| `timestampColumn`                                      | *string*                                               | :heavy_check_mark:                                     | N/A                                                    |
| `featureColumns`                                       | *string*[]                                             | :heavy_check_mark:                                     | N/A                                                    |
| `metrics`                                              | Record<string, *number*>                               | :heavy_check_mark:                                     | N/A                                                    |
| `hyperparameters`                                      | [models.Hyperparameters](../models/hyperparameters.md) | :heavy_check_mark:                                     | N/A                                                    |
| `trainingSamples`                                      | *number*                                               | :heavy_check_mark:                                     | N/A                                                    |
| `testSamples`                                          | *number*                                               | :heavy_check_mark:                                     | N/A                                                    |
| `modelPath`                                            | *string*                                               | :heavy_check_mark:                                     | N/A                                                    |
| `metadataPath`                                         | *string*                                               | :heavy_check_mark:                                     | N/A                                                    |