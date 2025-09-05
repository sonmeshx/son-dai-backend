# UpdateTileApiV1TilesTileIdPutRequest

## Example Usage

```typescript
import { UpdateTileApiV1TilesTileIdPutRequest } from "@meshxdata/dai/models/operations";

let value: UpdateTileApiV1TilesTileIdPutRequest = {
  tileId: 671553,
  tileUpdate: {
    name: "<value>",
    description: "pigpen jealously er instead boohoo yum gadzooks",
    type: "REFERENCE_METRICS",
    config: {
      "key": "<value>",
      "key1": "<value>",
      "key2": "<value>",
    },
    productName: "<value>",
    productUrn: null,
    tileMetadata: {},
    tags: [
      "<value 1>",
    ],
  },
};
```

## Fields

| Field                                           | Type                                            | Required                                        | Description                                     |
| ----------------------------------------------- | ----------------------------------------------- | ----------------------------------------------- | ----------------------------------------------- |
| `tileId`                                        | *number*                                        | :heavy_check_mark:                              | N/A                                             |
| `tileUpdate`                                    | [models.TileUpdate](../../models/tileupdate.md) | :heavy_check_mark:                              | N/A                                             |