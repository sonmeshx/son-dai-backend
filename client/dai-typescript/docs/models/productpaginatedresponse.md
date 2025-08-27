# ProductPaginatedResponse

Paginated response for products

## Example Usage

```typescript
import { ProductPaginatedResponse } from "@meshxdata/dai/models";

let value: ProductPaginatedResponse = {
  data: [
    {
      id: 577514,
      organizationId: 921646,
      urn: "<value>",
      label: "<value>",
      description: "when crooked gallivant",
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

| Field                                                | Type                                                 | Required                                             | Description                                          |
| ---------------------------------------------------- | ---------------------------------------------------- | ---------------------------------------------------- | ---------------------------------------------------- |
| `data`                                               | [models.Product](../models/product.md)[]             | :heavy_check_mark:                                   | List of products for the current page                |
| `pagination`                                         | [models.PaginationInfo](../models/paginationinfo.md) | :heavy_check_mark:                                   | Standard pagination information for API responses    |