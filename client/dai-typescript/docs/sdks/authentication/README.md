# Authentication
(*authentication*)

## Overview

### Available Operations

* [logoutAuthLogoutGet](#logoutauthlogoutget) - Logout
* [getUserOrganizationsAuthUserOrganizationsGet](#getuserorganizationsauthuserorganizationsget) - Get User Organizations

## logoutAuthLogoutGet

Log out the user from Auth0 using the SDK

Returns a redirect to the Auth0 logout endpoint

### Example Usage

<!-- UsageSnippet language="typescript" operationID="logout_auth_logout_get" method="get" path="/auth/logout" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.authentication.logoutAuthLogoutGet();

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { authenticationLogoutAuthLogoutGet } from "@meshxdata/dai/funcs/authenticationLogoutAuthLogoutGet.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await authenticationLogoutAuthLogoutGet(dai);
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("authenticationLogoutAuthLogoutGet failed:", res.error);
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

**Promise\<[any](../../models/.md)\>**

### Errors

| Error Type             | Status Code            | Content Type           |
| ---------------------- | ---------------------- | ---------------------- |
| errors.DaiDefaultError | 4XX, 5XX               | \*/\*                  |

## getUserOrganizationsAuthUserOrganizationsGet

Get organizations for the current user using the Auth0 SDK

Returns:
    List of organizations the user belongs to

### Example Usage

<!-- UsageSnippet language="typescript" operationID="get_user_organizations_auth_user_organizations_get" method="get" path="/auth/user-organizations" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.authentication.getUserOrganizationsAuthUserOrganizationsGet();

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { authenticationGetUserOrganizationsAuthUserOrganizationsGet } from "@meshxdata/dai/funcs/authenticationGetUserOrganizationsAuthUserOrganizationsGet.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await authenticationGetUserOrganizationsAuthUserOrganizationsGet(dai);
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("authenticationGetUserOrganizationsAuthUserOrganizationsGet failed:", res.error);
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

**Promise\<[any](../../models/.md)\>**

### Errors

| Error Type             | Status Code            | Content Type           |
| ---------------------- | ---------------------- | ---------------------- |
| errors.DaiDefaultError | 4XX, 5XX               | \*/\*                  |