# SearchProductsByNameApiV1ProductsSearchGetRequest

## Example Usage

```typescript
import { SearchProductsByNameApiV1ProductsSearchGetRequest } from "@meshxdata/dai/models/operations";

let value: SearchProductsByNameApiV1ProductsSearchGetRequest = {
  name: "<value>",
};
```

## Fields

| Field                               | Type                                | Required                            | Description                         |
| ----------------------------------- | ----------------------------------- | ----------------------------------- | ----------------------------------- |
| `name`                              | *string*                            | :heavy_check_mark:                  | Product name to search for          |
| `organizationId`                    | *number*                            | :heavy_minus_sign:                  | Optional: Filter by organization ID |
| `page`                              | *number*                            | :heavy_minus_sign:                  | Page number (1-based)               |
| `pageSize`                          | *number*                            | :heavy_minus_sign:                  | Items per page                      |