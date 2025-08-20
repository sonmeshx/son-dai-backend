# ConversationResponse

## Example Usage

```typescript
import { ConversationResponse } from "@meshxdata/dai/models";

let value: ConversationResponse = {
  conversationId: "<id>",
  message: "<value>",
};
```

## Fields

| Field                                              | Type                                               | Required                                           | Description                                        |
| -------------------------------------------------- | -------------------------------------------------- | -------------------------------------------------- | -------------------------------------------------- |
| `conversationId`                                   | *string*                                           | :heavy_check_mark:                                 | N/A                                                |
| `message`                                          | *string*                                           | :heavy_check_mark:                                 | N/A                                                |
| `thinking`                                         | *string*                                           | :heavy_minus_sign:                                 | N/A                                                |
| `actionsTaken`                                     | [models.ActionsTaken](../models/actionstaken.md)[] | :heavy_minus_sign:                                 | N/A                                                |