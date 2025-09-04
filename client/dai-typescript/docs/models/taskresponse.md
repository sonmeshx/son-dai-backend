# TaskResponse

Model for task response

## Example Usage

```typescript
import { TaskResponse } from "@meshxdata/dai/models";

let value: TaskResponse = {
  taskId: "<id>",
  userId: 402084,
  status: "COMPLETED",
  createdAt: "1720411800119",
  updatedAt: "1735626269432",
  completedAt: new Date("2025-06-24T12:54:41.326Z"),
  errorMessage: "<value>",
  expiresAt: "1757494235436",
};
```

## Fields

| Field                                                                                         | Type                                                                                          | Required                                                                                      | Description                                                                                   |
| --------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| `taskId`                                                                                      | *string*                                                                                      | :heavy_check_mark:                                                                            | N/A                                                                                           |
| `userId`                                                                                      | *number*                                                                                      | :heavy_check_mark:                                                                            | N/A                                                                                           |
| `status`                                                                                      | [models.TaskStatus](../models/taskstatus.md)                                                  | :heavy_check_mark:                                                                            | Status of a data query task                                                                   |
| `createdAt`                                                                                   | *string*                                                                                      | :heavy_check_mark:                                                                            | N/A                                                                                           |
| `updatedAt`                                                                                   | *string*                                                                                      | :heavy_check_mark:                                                                            | N/A                                                                                           |
| `completedAt`                                                                                 | [Date](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Date) | :heavy_check_mark:                                                                            | N/A                                                                                           |
| `errorMessage`                                                                                | *string*                                                                                      | :heavy_check_mark:                                                                            | N/A                                                                                           |
| `expiresAt`                                                                                   | *string*                                                                                      | :heavy_check_mark:                                                                            | N/A                                                                                           |