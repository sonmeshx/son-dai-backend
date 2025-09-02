# MovingAverageParams

For MOVING_AVERAGE, params must contain `window_size` (int).

## Example Usage

```typescript
import { MovingAverageParams } from "@meshxdata/dai/models";

let value: MovingAverageParams = {};
```

## Fields

| Field                                                          | Type                                                           | Required                                                       | Description                                                    |
| -------------------------------------------------------------- | -------------------------------------------------------------- | -------------------------------------------------------------- | -------------------------------------------------------------- |
| `windowSize`                                                   | *number*                                                       | :heavy_minus_sign:                                             | Window size in DAYS for moving average. Must be greater than 0 |