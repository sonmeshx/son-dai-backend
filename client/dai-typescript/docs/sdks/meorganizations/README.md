# MeOrganizations
(*me.organizations*)

## Overview

### Available Operations

* [get](#get) - Get User Organizations

## get

Get all organizations the current user belongs to with their roles.

### Example Usage

<!-- UsageSnippet language="typescript" operationID="get_user_organizations_api_v1_me_organizations_get" method="get" path="/api/v1/me/organizations" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.me.organizations.get();

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { meOrganizationsGet } from "@meshxdata/dai/funcs/meOrganizationsGet.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await meOrganizationsGet(dai);
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("meOrganizationsGet failed:", res.error);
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