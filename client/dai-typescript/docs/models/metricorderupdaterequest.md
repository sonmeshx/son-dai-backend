# MetricOrderUpdateRequest

Request model for updating multiple metric orders in a tile

## Example Usage

```typescript
import { MetricOrderUpdateRequest } from "@meshxdata/dai/models";

let value: MetricOrderUpdateRequest = {
  metricOrders: [
    {
      metricId: 808442,
      order: 184146,
    },
  ],
};
```

## Fields

| Field                                                        | Type                                                         | Required                                                     | Description                                                  |
| ------------------------------------------------------------ | ------------------------------------------------------------ | ------------------------------------------------------------ | ------------------------------------------------------------ |
| `metricOrders`                                               | [models.MetricOrderUpdate](../models/metricorderupdate.md)[] | :heavy_check_mark:                                           | N/A                                                          |