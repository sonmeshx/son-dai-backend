# DataQueryRequest

Request for querying data

## Example Usage

```typescript
import { DataQueryRequest } from "@meshxdata/dai/models";

let value: DataQueryRequest = {
  metricId: 126612,
  sqlQuery: "<value>",
};
```

## Fields

| Field                         | Type                          | Required                      | Description                   |
| ----------------------------- | ----------------------------- | ----------------------------- | ----------------------------- |
| `metricId`                    | *number*                      | :heavy_check_mark:            | The metric ID to query        |
| `sqlQuery`                    | *string*                      | :heavy_check_mark:            | The SQL query to execute      |
| `cached`                      | *boolean*                     | :heavy_minus_sign:            | Whether to use cached results |