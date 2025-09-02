# TaskResponse

Response containing task ID

## Example Usage

```typescript
import { TaskResponse } from "@meshxdata/dai/models";

let value: TaskResponse = {
  taskId: "<id>",
  status: "COMPLETED",
};
```

## Fields

| Field                                                                                         | Type                                                                                          | Required                                                                                      | Description                                                                                   |
| --------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| `taskId`                                                                                      | *string*                                                                                      | :heavy_check_mark:                                                                            | Unique task identifier                                                                        |
| `status`                                                                                      | [models.TaskStatus](../models/taskstatus.md)                                                  | :heavy_check_mark:                                                                            | Status of a data query task                                                                   |
| `estimatedCompletion`                                                                         | [Date](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Date) | :heavy_minus_sign:                                                                            | Estimated completion time                                                                     |
| `message`                                                                                     | *string*                                                                                      | :heavy_minus_sign:                                                                            | Additional information about the task                                                         |