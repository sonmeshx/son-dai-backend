# UpdateResponse

Response for update operations

## Example Usage

```typescript
import { UpdateResponse } from "@meshxdata/dai/models";

let value: UpdateResponse = {
  success: false,
  message: "<value>",
  taskId: "<id>",
};
```

## Fields

| Field                             | Type                              | Required                          | Description                       |
| --------------------------------- | --------------------------------- | --------------------------------- | --------------------------------- |
| `success`                         | *boolean*                         | :heavy_check_mark:                | Whether the update was successful |
| `message`                         | *string*                          | :heavy_check_mark:                | Update result message             |
| `taskId`                          | *string*                          | :heavy_check_mark:                | Task identifier                   |