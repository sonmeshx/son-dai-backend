# DashboardListResponse

Response for enhanced dashboard list endpoint

## Example Usage

```typescript
import { DashboardListResponse } from "@meshxdata/dai/models";

let value: DashboardListResponse = {
  sections: {
    "key": [],
    "key1": [],
  },
  totalCount: 527828,
  meta: {},
};
```

## Fields

| Field                                                                        | Type                                                                         | Required                                                                     | Description                                                                  |
| ---------------------------------------------------------------------------- | ---------------------------------------------------------------------------- | ---------------------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| `sections`                                                                   | Record<string, [models.EnhancedDashboard](../models/enhanceddashboard.md)[]> | :heavy_check_mark:                                                           | N/A                                                                          |
| `totalCount`                                                                 | *number*                                                                     | :heavy_check_mark:                                                           | N/A                                                                          |
| `meta`                                                                       | [models.DashboardListResponseMeta](../models/dashboardlistresponsemeta.md)   | :heavy_check_mark:                                                           | N/A                                                                          |