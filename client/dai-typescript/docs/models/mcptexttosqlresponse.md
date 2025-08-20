# MCPTextToSQLResponse

## Example Usage

```typescript
import { MCPTextToSQLResponse } from "@meshxdata/dai/models";

let value: MCPTextToSQLResponse = {
  sql: "<value>",
  content: "<value>",
  explanation: "<value>",
  executionResult: {},
  retries: 363787,
  conversationId: "<id>",
  messageId: "<id>",
};
```

## Fields

| Field                                                                                          | Type                                                                                           | Required                                                                                       | Description                                                                                    |
| ---------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| `sql`                                                                                          | *string*                                                                                       | :heavy_check_mark:                                                                             | N/A                                                                                            |
| `content`                                                                                      | *string*                                                                                       | :heavy_check_mark:                                                                             | N/A                                                                                            |
| `explanation`                                                                                  | *string*                                                                                       | :heavy_check_mark:                                                                             | N/A                                                                                            |
| `executionResult`                                                                              | [models.MCPTextToSQLResponseExecutionResult](../models/mcptexttosqlresponseexecutionresult.md) | :heavy_check_mark:                                                                             | N/A                                                                                            |
| `retries`                                                                                      | *number*                                                                                       | :heavy_check_mark:                                                                             | N/A                                                                                            |
| `conversationId`                                                                               | *string*                                                                                       | :heavy_check_mark:                                                                             | N/A                                                                                            |
| `messageId`                                                                                    | *string*                                                                                       | :heavy_check_mark:                                                                             | N/A                                                                                            |
| `mcpContextUsed`                                                                               | *boolean*                                                                                      | :heavy_minus_sign:                                                                             | N/A                                                                                            |
| `availableEntities`                                                                            | [models.AvailableEntity](../models/availableentity.md)[]                                       | :heavy_minus_sign:                                                                             | N/A                                                                                            |