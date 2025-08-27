# TileList

Model for listing tiles with pagination

## Example Usage

```typescript
import { TileList } from "@meshxdata/dai/models";

let value: TileList = {
  tiles: [
    {
      id: 630483,
      name: "<value>",
      config: {},
      productName: "<value>",
      tileMetadata: {},
      tags: [],
      organizationId: 792404,
      ownerId: 596125,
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
| `tiles`                                              | [models.TileResponse](../models/tileresponse.md)[]   | :heavy_check_mark:                                   | N/A                                                  |
| `pagination`                                         | [models.PaginationInfo](../models/paginationinfo.md) | :heavy_check_mark:                                   | Standard pagination information for API responses    |