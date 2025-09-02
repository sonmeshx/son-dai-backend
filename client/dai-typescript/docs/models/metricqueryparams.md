# MetricQueryParams

Parameters for metric data queries

## Example Usage

```typescript
import { MetricQueryParams } from "@meshxdata/dai/models";

let value: MetricQueryParams = {};
```

## Fields

| Field                                                                                         | Type                                                                                          | Required                                                                                      | Description                                                                                   |
| --------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| `cached`                                                                                      | *boolean*                                                                                     | :heavy_minus_sign:                                                                            | Whether to use cached results                                                                 |
| `endDate`                                                                                     | [Date](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Date) | :heavy_minus_sign:                                                                            | End date for the query                                                                        |
| `filters`                                                                                     | Record<string, *any*>                                                                         | :heavy_minus_sign:                                                                            | Additional filters for the query                                                              |
| `aggregation`                                                                                 | *string*                                                                                      | :heavy_minus_sign:                                                                            | Aggregation method to apply                                                                   |