# AuthenticatedUser

Authenticated user model for API responses with access token

## Example Usage

```typescript
import { AuthenticatedUser } from "@meshxdata/dai/models";

let value: AuthenticatedUser = {
  id: 892559,
  username: "Carolyne.Boyle21",
  email: "Freddy.Feil30@gmail.com",
  name: "<value>",
  theme: "<value>",
  language: "<value>",
  timezone: "Africa/Gaborone",
};
```

## Fields

| Field              | Type               | Required           | Description        |
| ------------------ | ------------------ | ------------------ | ------------------ |
| `id`               | *number*           | :heavy_check_mark: | N/A                |
| `username`         | *string*           | :heavy_check_mark: | N/A                |
| `email`            | *string*           | :heavy_check_mark: | N/A                |
| `name`             | *string*           | :heavy_check_mark: | N/A                |
| `theme`            | *string*           | :heavy_check_mark: | N/A                |
| `language`         | *string*           | :heavy_check_mark: | N/A                |
| `timezone`         | *string*           | :heavy_check_mark: | N/A                |
| `picture`          | *string*           | :heavy_minus_sign: | N/A                |
| `accessToken`      | *string*           | :heavy_minus_sign: | N/A                |