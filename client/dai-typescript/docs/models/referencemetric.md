# ReferenceMetric

A reference metric to compare the main tile value against

## Example Usage

```typescript
import { ReferenceMetric } from "@meshxdata/dai/models";

let value: ReferenceMetric = {
  type: "previous_week",
  name: "<value>",
};
```

## Fields

| Field                                                          | Type                                                           | Required                                                       | Description                                                    |
| -------------------------------------------------------------- | -------------------------------------------------------------- | -------------------------------------------------------------- | -------------------------------------------------------------- |
| `type`                                                         | [models.ReferenceMetricType](../models/referencemetrictype.md) | :heavy_check_mark:                                             | N/A                                                            |
| `name`                                                         | *string*                                                       | :heavy_check_mark:                                             | N/A                                                            |
| `params`                                                       | [models.Params](../models/params.md)                           | :heavy_minus_sign:                                             | N/A                                                            |