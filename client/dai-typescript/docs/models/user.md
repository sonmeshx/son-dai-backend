# User

User model for database operations

## Example Usage

```typescript
import { User } from "@meshxdata/dai/models";

let value: User = {
  username: "Joanie79",
  email: "Sally.Runte41@yahoo.com",
  name: "<value>",
  id: 285485,
};
```

## Fields

| Field              | Type               | Required           | Description        |
| ------------------ | ------------------ | ------------------ | ------------------ |
| `createdAt`        | *string*           | :heavy_minus_sign: | N/A                |
| `updatedAt`        | *string*           | :heavy_minus_sign: | N/A                |
| `username`         | *string*           | :heavy_check_mark: | N/A                |
| `email`            | *string*           | :heavy_check_mark: | N/A                |
| `name`             | *string*           | :heavy_check_mark: | N/A                |
| `theme`            | *string*           | :heavy_minus_sign: | N/A                |
| `language`         | *string*           | :heavy_minus_sign: | N/A                |
| `timezone`         | *string*           | :heavy_minus_sign: | N/A                |
| `picture`          | *string*           | :heavy_minus_sign: | N/A                |
| `id`               | *number*           | :heavy_check_mark: | N/A                |