# SQLGenerationRequest

Request model for generating SQL queries

## Example Usage

```typescript
import { SQLGenerationRequest } from "@meshxdata/dai/models";

let value: SQLGenerationRequest = {
  query: "<value>",
};
```

## Fields

| Field               | Type                | Required            | Description         |
| ------------------- | ------------------- | ------------------- | ------------------- |
| `query`             | *string*            | :heavy_check_mark:  | N/A                 |
| `dashboardId`       | *string*            | :heavy_minus_sign:  | N/A                 |
| `tableNames`        | *string*[]          | :heavy_minus_sign:  | N/A                 |
| `includeSchemaInfo` | *boolean*           | :heavy_minus_sign:  | N/A                 |
| `providerType`      | *string*            | :heavy_minus_sign:  | N/A                 |