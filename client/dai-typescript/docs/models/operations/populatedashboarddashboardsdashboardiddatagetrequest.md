# PopulateDashboardDashboardsDashboardIdDataGetRequest

## Example Usage

```typescript
import { PopulateDashboardDashboardsDashboardIdDataGetRequest } from "@meshxdata/dai/models/operations";

let value: PopulateDashboardDashboardsDashboardIdDataGetRequest = {
  dashboardId: "<id>",
};
```

## Fields

| Field                                                    | Type                                                     | Required                                                 | Description                                              |
| -------------------------------------------------------- | -------------------------------------------------------- | -------------------------------------------------------- | -------------------------------------------------------- |
| `dashboardId`                                            | *string*                                                 | :heavy_check_mark:                                       | N/A                                                      |
| `useCache`                                               | *boolean*                                                | :heavy_minus_sign:                                       | N/A                                                      |
| `refreshCache`                                           | *boolean*                                                | :heavy_minus_sign:                                       | N/A                                                      |
| `dateVisibility`                                         | [models.DateVisibility](../../models/datevisibility.md)  | :heavy_minus_sign:                                       | Controls whether future dates are shown in the dashboard |