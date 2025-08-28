# UpdateDashboardTilesApiV1DashboardsDashboardIdTilesUpdatePutRequest

## Example Usage

```typescript
import { UpdateDashboardTilesApiV1DashboardsDashboardIdTilesUpdatePutRequest } from "@meshxdata/dai/models/operations";

let value: UpdateDashboardTilesApiV1DashboardsDashboardIdTilesUpdatePutRequest =
  {
    dashboardId: 467532,
    dashboardTilesUpdateRequest: {
      tiles: [
        {
          tileId: 366646,
          order: 545575,
        },
      ],
    },
  };
```

## Fields

| Field                                                                             | Type                                                                              | Required                                                                          | Description                                                                       |
| --------------------------------------------------------------------------------- | --------------------------------------------------------------------------------- | --------------------------------------------------------------------------------- | --------------------------------------------------------------------------------- |
| `dashboardId`                                                                     | *number*                                                                          | :heavy_check_mark:                                                                | N/A                                                                               |
| `dashboardTilesUpdateRequest`                                                     | [models.DashboardTilesUpdateRequest](../../models/dashboardtilesupdaterequest.md) | :heavy_check_mark:                                                                | N/A                                                                               |