# PaginatedResponseOrganization

## Example Usage

```typescript
import { PaginatedResponseOrganization } from "@meshxdata/dai/models";

let value: PaginatedResponseOrganization = {
  data: [
    "<value 1>",
    "<value 2>",
    "<value 3>",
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

| Field                                                | Type                                                 | Required                                             | Description                                          |
| ---------------------------------------------------- | ---------------------------------------------------- | ---------------------------------------------------- | ---------------------------------------------------- |
| `data`                                               | *any*[]                                              | :heavy_check_mark:                                   | List of items for the current page                   |
| `pagination`                                         | [models.PaginationInfo](../models/paginationinfo.md) | :heavy_check_mark:                                   | Standard pagination information for API responses    |