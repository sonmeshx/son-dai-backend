# ProductPaginatedResponse

Paginated response for products

## Example Usage

```typescript
import { ProductPaginatedResponse } from "@meshxdata/dai/models";

let value: ProductPaginatedResponse = {
  data: [
    {
      identifier: "<value>",
      urn: "<value>",
      name: "<value>",
      description: "phooey untidy unless eyebrow empty scrabble fruitful",
      label: "<value>",
      createdAt: new Date("2024-04-14T23:12:58.057Z"),
      state: {
        code: "<value>",
        reason: "<value>",
        healthy: true,
      },
      hostMeshIdentifier: "<value>",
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