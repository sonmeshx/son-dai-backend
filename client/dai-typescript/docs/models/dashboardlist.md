# DashboardList

Model for listing dashboards with pagination

## Example Usage

```typescript
import { DashboardList } from "@meshxdata/dai/models";

let value: DashboardList = {
  data: [
    {
      name: "<value>",
      description: "that psst connect legislature pleasing",
      id: 192472,
      ownerId: 482031,
      organizationId: 156572,
      createdAt: "1732434210246",
      owner: {
        id: 750162,
        name: "<value>",
        email: "Aidan99@gmail.com",
        username: "Brant_Ryan",
      },
      tileCount: 756348,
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
| `data`                                                       | [models.DashboardResponse](../models/dashboardresponse.md)[] | :heavy_check_mark:                                           | List of dashboards for the current page                      |
| `pagination`                                                 | [models.PaginationInfo](../models/paginationinfo.md)         | :heavy_check_mark:                                           | Standard pagination information for API responses            |