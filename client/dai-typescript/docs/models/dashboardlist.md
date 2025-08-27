# DashboardList

Response for enhanced dashboard list endpoint

## Example Usage

```typescript
import { DashboardList } from "@meshxdata/dai/models";

let value: DashboardList = {
  data: [
    {
      id: 340881,
      name: "<value>",
      description:
        "hefty kinase viciously though digital partially save scout oh",
      owner: {
        id: 791088,
        name: "<value>",
        email: "Horace.Pfannerstill@yahoo.com",
        username: "Jody.Kerluke",
      },
      tileCount: 470088,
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