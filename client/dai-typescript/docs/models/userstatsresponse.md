# UserStatsResponse

Response model for user statistics

## Example Usage

```typescript
import { UserStatsResponse } from "@meshxdata/dai/models";

let value: UserStatsResponse = {
  stats: [
    {},
  ],
  summary: {},
};
```

## Fields

| Field                                  | Type                                   | Required                               | Description                            |
| -------------------------------------- | -------------------------------------- | -------------------------------------- | -------------------------------------- |
| `stats`                                | [models.Stat](../models/stat.md)[]     | :heavy_check_mark:                     | N/A                                    |
| `summary`                              | [models.Summary](../models/summary.md) | :heavy_check_mark:                     | N/A                                    |