# Users
(*users*)

## Overview

### Available Operations

* [getCurrentUserInfo](#getcurrentuserinfo) - Get Current User Info
* [updateCurrentUserApiV1UsersMePut](#updatecurrentuserapiv1usersmeput) - Update Current User
* [getOrganizations](#getorganizations) - Get Current User Organizations

## getCurrentUserInfo

Get current user information or create if doesn't exist.
Uses the JWT token subject (sub) to identify the user.

### Example Usage

<!-- UsageSnippet language="typescript" operationID="get_current_user_info_api_v1_users_me_get" method="get" path="/api/v1/users/me" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.users.getCurrentUserInfo();

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { usersGetCurrentUserInfo } from "@meshxdata/dai/funcs/usersGetCurrentUserInfo.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await usersGetCurrentUserInfo(dai);
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("usersGetCurrentUserInfo failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                      | Type                                                                                                                                                                           | Required                                                                                                                                                                       | Description                                                                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `options`                                                                                                                                                                      | RequestOptions                                                                                                                                                                 | :heavy_minus_sign:                                                                                                                                                             | Used to set various options for making HTTP requests.                                                                                                                          |
| `options.fetchOptions`                                                                                                                                                         | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                        | :heavy_minus_sign:                                                                                                                                                             | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed. |
| `options.retries`                                                                                                                                                              | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                  | :heavy_minus_sign:                                                                                                                                                             | Enables retrying HTTP requests under certain failure conditions.                                                                                                               |

### Response

**Promise\<[models.User](../../models/user.md)\>**

### Errors

| Error Type             | Status Code            | Content Type           |
| ---------------------- | ---------------------- | ---------------------- |
| errors.DaiDefaultError | 4XX, 5XX               | \*/\*                  |

## updateCurrentUserApiV1UsersMePut

Update current user information.
Allows updating: full_name, theme, language, timezone, and picture.

### Example Usage

<!-- UsageSnippet language="typescript" operationID="update_current_user_api_v1_users_me_put" method="put" path="/api/v1/users/me" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.users.updateCurrentUserApiV1UsersMePut({});

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { usersUpdateCurrentUserApiV1UsersMePut } from "@meshxdata/dai/funcs/usersUpdateCurrentUserApiV1UsersMePut.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await usersUpdateCurrentUserApiV1UsersMePut(dai, {});
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("usersUpdateCurrentUserApiV1UsersMePut failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                      | Type                                                                                                                                                                           | Required                                                                                                                                                                       | Description                                                                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `request`                                                                                                                                                                      | [models.UserUpdate](../../models/userupdate.md)                                                                                                                                | :heavy_check_mark:                                                                                                                                                             | The request object to use for the request.                                                                                                                                     |
| `options`                                                                                                                                                                      | RequestOptions                                                                                                                                                                 | :heavy_minus_sign:                                                                                                                                                             | Used to set various options for making HTTP requests.                                                                                                                          |
| `options.fetchOptions`                                                                                                                                                         | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                        | :heavy_minus_sign:                                                                                                                                                             | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed. |
| `options.retries`                                                                                                                                                              | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                  | :heavy_minus_sign:                                                                                                                                                             | Enables retrying HTTP requests under certain failure conditions.                                                                                                               |

### Response

**Promise\<[models.User](../../models/user.md)\>**

### Errors

| Error Type                 | Status Code                | Content Type               |
| -------------------------- | -------------------------- | -------------------------- |
| errors.HTTPValidationError | 422                        | application/json           |
| errors.DaiDefaultError     | 4XX, 5XX                   | \*/\*                      |

## getOrganizations

Get all organizations the current user belongs to with their roles.

### Example Usage

<!-- UsageSnippet language="typescript" operationID="get_current_user_organizations_api_v1_users_me_organizations_get" method="get" path="/api/v1/users/me/organizations" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.users.getOrganizations();

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { usersGetOrganizations } from "@meshxdata/dai/funcs/usersGetOrganizations.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await usersGetOrganizations(dai);
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("usersGetOrganizations failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                      | Type                                                                                                                                                                           | Required                                                                                                                                                                       | Description                                                                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `options`                                                                                                                                                                      | RequestOptions                                                                                                                                                                 | :heavy_minus_sign:                                                                                                                                                             | Used to set various options for making HTTP requests.                                                                                                                          |
| `options.fetchOptions`                                                                                                                                                         | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                        | :heavy_minus_sign:                                                                                                                                                             | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed. |
| `options.retries`                                                                                                                                                              | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                  | :heavy_minus_sign:                                                                                                                                                             | Enables retrying HTTP requests under certain failure conditions.                                                                                                               |

### Response

**Promise\<[models.OrganizationRole[]](../../models/.md)\>**

### Errors

| Error Type             | Status Code            | Content Type           |
| ---------------------- | ---------------------- | ---------------------- |
| errors.DaiDefaultError | 4XX, 5XX               | \*/\*                  |