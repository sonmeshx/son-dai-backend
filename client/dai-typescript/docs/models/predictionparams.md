# PredictionParams

For PREDICTION, params must contain `prediction_table_name` (str),
`prediction_date_column` (str), `prediction_value_column` (str),
and optionally `days_ahead` (int, default 1).
Optionally `metadata_table` (str) can be provided to fetch model.

## Example Usage

```typescript
import { PredictionParams } from "@meshxdata/dai/models";

let value: PredictionParams = {
  predictionTableName: "<value>",
  predictionDateColumn: "<value>",
  predictionValueColumn: "<value>",
};
```

## Fields

| Field                   | Type                    | Required                | Description             |
| ----------------------- | ----------------------- | ----------------------- | ----------------------- |
| `predictionTableName`   | *string*                | :heavy_check_mark:      | N/A                     |
| `predictionDateColumn`  | *string*                | :heavy_check_mark:      | N/A                     |
| `predictionValueColumn` | *string*                | :heavy_check_mark:      | N/A                     |
| `daysAhead`             | *number*                | :heavy_minus_sign:      | N/A                     |
| `metadataTable`         | *string*                | :heavy_minus_sign:      | N/A                     |