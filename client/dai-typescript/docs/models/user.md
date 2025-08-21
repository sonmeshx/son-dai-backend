# User

User model for database operations

## Example Usage

```typescript
import { User } from "@meshxdata/dai/models";

let value: User = {
  id: 503572,
  email: "Jackie43@gmail.com",
  username: "Eusebio.Fritsch17",
  fullName: "Sonja Rodriguez",
};
```

## Fields

| Field              | Type               | Required           | Description        |
| ------------------ | ------------------ | ------------------ | ------------------ |
| `id`               | *number*           | :heavy_check_mark: | N/A                |
| `email`            | *string*           | :heavy_check_mark: | N/A                |
| `username`         | *string*           | :heavy_check_mark: | N/A                |
| `fullName`         | *string*           | :heavy_check_mark: | N/A                |
| `theme`            | *string*           | :heavy_minus_sign: | N/A                |
| `language`         | *string*           | :heavy_minus_sign: | N/A                |
| `timezone`         | *string*           | :heavy_minus_sign: | N/A                |
| `picture`          | *string*           | :heavy_minus_sign: | N/A                |