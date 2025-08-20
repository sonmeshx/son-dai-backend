# GetTileChartDataEndpointTilesTileIdChartDataGetRequest

## Example Usage

```typescript
import { GetTileChartDataEndpointTilesTileIdChartDataGetRequest } from "@meshxdata/dai/models/operations";

let value: GetTileChartDataEndpointTilesTileIdChartDataGetRequest = {
  tileId: "<id>",
};
```

## Fields

| Field                                                    | Type                                                     | Required                                                 | Description                                              |
| -------------------------------------------------------- | -------------------------------------------------------- | -------------------------------------------------------- | -------------------------------------------------------- |
| `tileId`                                                 | *string*                                                 | :heavy_check_mark:                                       | N/A                                                      |
| `daysHistorical`                                         | *number*                                                 | :heavy_minus_sign:                                       | N/A                                                      |
| `daysPrediction`                                         | *number*                                                 | :heavy_minus_sign:                                       | N/A                                                      |
| `dateVisibility`                                         | [models.DateVisibility](../../models/datevisibility.md)  | :heavy_minus_sign:                                       | Controls whether future dates are shown in the dashboard |