# PaginationInfo

Standard pagination information for API responses

## Example Usage

```typescript
import { PaginationInfo } from "@meshxdata/dai/models";

let value: PaginationInfo = {
  page: 593004,
  pageSize: 910490,
  totalPages: 867739,
  totalCount: 184463,
  hasNext: true,
  hasPrevious: true,
  startIndex: 796146,
  endIndex: 185768,
};
```

## Fields

| Field                                                 | Type                                                  | Required                                              | Description                                           |
| ----------------------------------------------------- | ----------------------------------------------------- | ----------------------------------------------------- | ----------------------------------------------------- |
| `page`                                                | *number*                                              | :heavy_check_mark:                                    | Current page number (1-based)                         |
| `pageSize`                                            | *number*                                              | :heavy_check_mark:                                    | Number of items per page                              |
| `totalPages`                                          | *number*                                              | :heavy_check_mark:                                    | Total number of pages                                 |
| `totalCount`                                          | *number*                                              | :heavy_check_mark:                                    | Total number of items across all pages                |
| `hasNext`                                             | *boolean*                                             | :heavy_check_mark:                                    | Whether there is a next page                          |
| `hasPrevious`                                         | *boolean*                                             | :heavy_check_mark:                                    | Whether there is a previous page                      |
| `nextPage`                                            | *number*                                              | :heavy_minus_sign:                                    | Next page number if available                         |
| `previousPage`                                        | *number*                                              | :heavy_minus_sign:                                    | Previous page number if available                     |
| `startIndex`                                          | *number*                                              | :heavy_check_mark:                                    | Index of the first item on the current page (0-based) |
| `endIndex`                                            | *number*                                              | :heavy_check_mark:                                    | Index of the last item on the current page (0-based)  |