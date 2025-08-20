# TextToSQLResponse

## Example Usage

```typescript
import { TextToSQLResponse } from "@meshxdata/dai/models";

let value: TextToSQLResponse = {
  sql: "<value>",
  content: "<value>",
  explanation: "<value>",
  executionResult: {
    resultType: "<value>",
    success: true,
  },
  retries: 99036,
  conversationId: "<id>",
  messageId: "<id>",
};
```

## Fields

| Field                                                  | Type                                                   | Required                                               | Description                                            |
| ------------------------------------------------------ | ------------------------------------------------------ | ------------------------------------------------------ | ------------------------------------------------------ |
| `sql`                                                  | *string*                                               | :heavy_check_mark:                                     | N/A                                                    |
| `content`                                              | *string*                                               | :heavy_check_mark:                                     | N/A                                                    |
| `explanation`                                          | *string*                                               | :heavy_check_mark:                                     | N/A                                                    |
| `executionResult`                                      | [models.ExecutionResult](../models/executionresult.md) | :heavy_check_mark:                                     | N/A                                                    |
| `retries`                                              | *number*                                               | :heavy_check_mark:                                     | N/A                                                    |
| `conversationId`                                       | *string*                                               | :heavy_check_mark:                                     | N/A                                                    |
| `messageId`                                            | *string*                                               | :heavy_check_mark:                                     | N/A                                                    |
| `anchors`                                              | Record<string, *string*>[]                             | :heavy_minus_sign:                                     | N/A                                                    |