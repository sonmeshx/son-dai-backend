# TileWithMetricsResponse

Model for tile response with associated metrics details

## Example Usage

```typescript
import { TileWithMetricsResponse } from "@meshxdata/dai/models";

let value: TileWithMetricsResponse = {
  id: 237772,
  name: "<value>",
  description: null,
  type: "REFERENCE_METRICS",
  config: {
    "key": "<value>",
    "key1": "<value>",
    "key2": "<value>",
  },
  productName: "<value>",
  productUrn: "<value>",
  tileMetadata: {},
  tags: [],
  organizationId: 595842,
  ownerId: 718917,
  metrics: [],
};
```

## Fields

| Field                                                  | Type                                                   | Required                                               | Description                                            |
| ------------------------------------------------------ | ------------------------------------------------------ | ------------------------------------------------------ | ------------------------------------------------------ |
| `id`                                                   | *number*                                               | :heavy_check_mark:                                     | N/A                                                    |
| `name`                                                 | *string*                                               | :heavy_check_mark:                                     | N/A                                                    |
| `description`                                          | *string*                                               | :heavy_check_mark:                                     | N/A                                                    |
| `type`                                                 | [models.TileType](../models/tiletype.md)               | :heavy_check_mark:                                     | Enum for tile types                                    |
| `config`                                               | Record<string, *any*>                                  | :heavy_check_mark:                                     | N/A                                                    |
| `productName`                                          | *string*                                               | :heavy_check_mark:                                     | N/A                                                    |
| `productUrn`                                           | *string*                                               | :heavy_check_mark:                                     | N/A                                                    |
| `tileMetadata`                                         | Record<string, *any*>                                  | :heavy_check_mark:                                     | N/A                                                    |
| `tags`                                                 | *string*[]                                             | :heavy_check_mark:                                     | N/A                                                    |
| `organizationId`                                       | *number*                                               | :heavy_check_mark:                                     | N/A                                                    |
| `ownerId`                                              | *number*                                               | :heavy_check_mark:                                     | N/A                                                    |
| `metrics`                                              | [models.MetricResponse](../models/metricresponse.md)[] | :heavy_check_mark:                                     | N/A                                                    |