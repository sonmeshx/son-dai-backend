# DashboardList

Model for listing dashboards with pagination

## Example Usage

```typescript
import { DashboardList } from "@meshxdata/dai/models";

let value: DashboardList = {
  dashboards: [
    {
      name: "<value>",
      description: "that psst connect legislature pleasing",
      id: 192472,
      ownerId: 482031,
      organizationId: 156572,
      createdAt: "1732434210246",
    },
  ],
  pagination: {
    page: 619257,
    pageSize: 427423,
    totalPages: 709129,
    totalCount: 933844,
    hasNext: true,
    hasPrevious: true,
  },
};
```

## Fields

| Field                                                        | Type                                                         | Required                                                     | Description                                                  |
| ------------------------------------------------------------ | ------------------------------------------------------------ | ------------------------------------------------------------ | ------------------------------------------------------------ |
| `dashboards`                                                 | [models.DashboardResponse](../models/dashboardresponse.md)[] | :heavy_check_mark:                                           | N/A                                                          |
| `pagination`                                                 | [models.PaginationInfo](../models/paginationinfo.md)         | :heavy_check_mark:                                           | Standard pagination information for API responses            |