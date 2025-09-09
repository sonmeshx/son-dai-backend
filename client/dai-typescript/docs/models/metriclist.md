# MetricList

Model for listing metrics with pagination

## Example Usage

```typescript
import { MetricList } from "@meshxdata/dai/models";

let value: MetricList = {
  data: [
    {
      name: "<value>",
      type: "PREVIOUS_DAY",
      refreshInterval: 383367,
      id: 78659,
      ownerId: 296282,
    },
  ],
  pagination: {
    page: 619257,
    pageSize: 427423,
    totalPages: 709129,
    totalCount: 933844,
    hasNext: true,
    hasPrevious: true,
    startIndex: 721247,
    endIndex: 787287,
  },
};
```

## Fields

| Field                                                  | Type                                                   | Required                                               | Description                                            |
| ------------------------------------------------------ | ------------------------------------------------------ | ------------------------------------------------------ | ------------------------------------------------------ |
| `data`                                                 | [models.MetricResponse](../models/metricresponse.md)[] | :heavy_check_mark:                                     | N/A                                                    |
| `pagination`                                           | [models.PaginationInfo](../models/paginationinfo.md)   | :heavy_check_mark:                                     | Standard pagination information for API responses      |