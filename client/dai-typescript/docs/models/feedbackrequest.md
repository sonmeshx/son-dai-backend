# FeedbackRequest

Request model for submitting feedback

## Example Usage

```typescript
import { FeedbackRequest } from "@meshxdata/dai/models";

let value: FeedbackRequest = {
  conversationId: "<id>",
  messageId: "<id>",
  feedbackType: "positive",
};
```

## Fields

| Field                                            | Type                                             | Required                                         | Description                                      |
| ------------------------------------------------ | ------------------------------------------------ | ------------------------------------------------ | ------------------------------------------------ |
| `conversationId`                                 | *string*                                         | :heavy_check_mark:                               | N/A                                              |
| `messageId`                                      | *string*                                         | :heavy_check_mark:                               | N/A                                              |
| `feedbackType`                                   | [models.FeedbackType](../models/feedbacktype.md) | :heavy_check_mark:                               | Type of feedback given by a user                 |
| `comment`                                        | *string*                                         | :heavy_minus_sign:                               | N/A                                              |