# TaskRegistry

Registry for tracking async data query tasks

## Example Usage

```typescript
import { TaskRegistry } from "@meshxdata/dai/models";

let value: TaskRegistry = {
  taskId: "<id>",
  userId: 905804,
  cacheKey: "<value>",
  expiresAt: new Date("2023-01-14T06:00:44.296Z"),
};
```

## Fields

| Field                                                                                         | Type                                                                                          | Required                                                                                      | Description                                                                                   |
| --------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| `createdAt`                                                                                   | *string*                                                                                      | :heavy_minus_sign:                                                                            | N/A                                                                                           |
| `updatedAt`                                                                                   | *string*                                                                                      | :heavy_minus_sign:                                                                            | N/A                                                                                           |
| `id`                                                                                          | *number*                                                                                      | :heavy_minus_sign:                                                                            | N/A                                                                                           |
| `taskId`                                                                                      | *string*                                                                                      | :heavy_check_mark:                                                                            | UUID for task identification                                                                  |
| `userId`                                                                                      | *number*                                                                                      | :heavy_check_mark:                                                                            | ID of the user who initiated the query                                                        |
| `status`                                                                                      | [models.TaskStatus](../models/taskstatus.md)                                                  | :heavy_minus_sign:                                                                            | Status of a data query task                                                                   |
| `completedAt`                                                                                 | [Date](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Date) | :heavy_minus_sign:                                                                            | When the task was completed                                                                   |
| `errorMessage`                                                                                | *string*                                                                                      | :heavy_minus_sign:                                                                            | Error message if task failed                                                                  |
| `sqlQuery`                                                                                    | *string*                                                                                      | :heavy_minus_sign:                                                                            | The generated SQL query                                                                       |
| `foundationTaskId`                                                                            | *string*                                                                                      | :heavy_minus_sign:                                                                            | Foundation service task ID                                                                    |
| `cacheKey`                                                                                    | *string*                                                                                      | :heavy_check_mark:                                                                            | Cache key for invalidation                                                                    |
| `expiresAt`                                                                                   | [Date](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Date) | :heavy_check_mark:                                                                            | Cache expiration time                                                                         |