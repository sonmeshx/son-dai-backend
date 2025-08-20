# PopulatedTileData

Data populated for a tile when rendering

## Example Usage

```typescript
import { PopulatedTileData } from "@meshxdata/dai/models";

let value: PopulatedTileData = {};
```

## Fields

| Field                                                                                         | Type                                                                                          | Required                                                                                      | Description                                                                                   |
| --------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| `value`                                                                                       | *number*                                                                                      | :heavy_minus_sign:                                                                            | N/A                                                                                           |
| `qualityScore`                                                                                | *number*                                                                                      | :heavy_minus_sign:                                                                            | N/A                                                                                           |
| `metadata`                                                                                    | [models.PopulatedTileDataMetadata](../models/populatedtiledatametadata.md)                    | :heavy_minus_sign:                                                                            | N/A                                                                                           |
| `error`                                                                                       | *string*                                                                                      | :heavy_minus_sign:                                                                            | N/A                                                                                           |
| `effectiveDate`                                                                               | [Date](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Date) | :heavy_minus_sign:                                                                            | N/A                                                                                           |
| `referenceValues`                                                                             | [models.ReferenceValue](../models/referencevalue.md)[]                                        | :heavy_minus_sign:                                                                            | N/A                                                                                           |
| `glowMetric`                                                                                  | [models.ReferenceMetricType](../models/referencemetrictype.md)                                | :heavy_minus_sign:                                                                            | N/A                                                                                           |