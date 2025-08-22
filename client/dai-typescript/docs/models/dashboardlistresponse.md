# DashboardListResponse

Response for enhanced dashboard list endpoint

## Example Usage

```typescript
import { DashboardListResponse } from "@meshxdata/dai/models";

let value: DashboardListResponse = {
  data: [
    {
      id: 208078,
      name: "<value>",
      tileCount: 78320,
      owner: {
        id: 527828,
        name: "<value>",
        email: "Ismael5@gmail.com",
        initials: "<value>",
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
| `data`                                                       | [models.EnhancedDashboard](../models/enhanceddashboard.md)[] | :heavy_check_mark:                                           | List of enhanced dashboards                                  |
| `pagination`                                                 | [models.PaginationInfo](../models/paginationinfo.md)         | :heavy_check_mark:                                           | Standard pagination information for API responses            |