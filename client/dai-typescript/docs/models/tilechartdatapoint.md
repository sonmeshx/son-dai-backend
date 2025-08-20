# TileChartDataPoint

## Example Usage

```typescript
import { TileChartDataPoint } from "@meshxdata/dai/models";
import { RFCDate } from "@meshxdata/dai/types";

let value: TileChartDataPoint = {
  date: new RFCDate("2024-02-06"),
  value: 206.7,
};
```

## Fields

| Field                          | Type                           | Required                       | Description                    |
| ------------------------------ | ------------------------------ | ------------------------------ | ------------------------------ |
| `date`                         | [RFCDate](../types/rfcdate.md) | :heavy_check_mark:             | N/A                            |
| `value`                        | *number*                       | :heavy_check_mark:             | N/A                            |