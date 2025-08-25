# DashboardList

Response for enhanced dashboard list endpoint

## Example Usage

```typescript
import { DashboardList } from "@meshxdata/dai/models";

let value: DashboardList = {
  data: [
    {
      name: "<value>",
      owner: {
        id: 340881,
        name: "<value>",
        email: "Giovani75@hotmail.com",
        username: "Frank.Jacobi",
      },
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

| Field                                                        | Type                                                         | Required                                                     | Description                                                  |
| ------------------------------------------------------------ | ------------------------------------------------------------ | ------------------------------------------------------------ | ------------------------------------------------------------ |
| `data`                                                       | [models.DashboardResponse](../models/dashboardresponse.md)[] | :heavy_check_mark:                                           | List of dashboards                                           |
| `pagination`                                                 | [models.PaginationInfo](../models/paginationinfo.md)         | :heavy_check_mark:                                           | Standard pagination information for API responses            |