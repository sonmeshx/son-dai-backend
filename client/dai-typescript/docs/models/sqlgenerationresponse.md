# SQLGenerationResponse

Response model for SQL generation

## Example Usage

```typescript
import { SQLGenerationResponse } from "@meshxdata/dai/models";

let value: SQLGenerationResponse = {
  query: "<value>",
  sql: "<value>",
  explanation: "<value>",
};
```

## Fields

| Field                                                                                            | Type                                                                                             | Required                                                                                         | Description                                                                                      |
| ------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------ |
| `query`                                                                                          | *string*                                                                                         | :heavy_check_mark:                                                                               | N/A                                                                                              |
| `sql`                                                                                            | *string*                                                                                         | :heavy_check_mark:                                                                               | N/A                                                                                              |
| `explanation`                                                                                    | *string*                                                                                         | :heavy_check_mark:                                                                               | N/A                                                                                              |
| `executionResult`                                                                                | [models.SQLGenerationResponseExecutionResult](../models/sqlgenerationresponseexecutionresult.md) | :heavy_minus_sign:                                                                               | N/A                                                                                              |