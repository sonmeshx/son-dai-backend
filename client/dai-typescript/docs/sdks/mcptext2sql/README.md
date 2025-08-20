# McpText2sql
(*mcpText2sql*)

## Overview

### Available Operations

* [generateSqlWithMcpMcpText2sqlPost](#generatesqlwithmcpmcptext2sqlpost) - Generate Sql With Mcp
* [cleanupUserContextMcpCleanupPost](#cleanupusercontextmcpcleanuppost) - Cleanup User Context

## generateSqlWithMcpMcpText2sqlPost

Generate SQL from natural language using MCP context system

This endpoint provides enhanced text-to-SQL with secure access to
dashboards, tiles, and data products through the MCP context system.

### Example Usage

<!-- UsageSnippet language="typescript" operationID="generate_sql_with_mcp_mcp_text2sql_post" method="post" path="/mcp/text2sql" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.mcpText2sql.generateSqlWithMcpMcpText2sqlPost({
    query: "<value>",
  });

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { mcpText2sqlGenerateSqlWithMcpMcpText2sqlPost } from "@meshxdata/dai/funcs/mcpText2sqlGenerateSqlWithMcpMcpText2sqlPost.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await mcpText2sqlGenerateSqlWithMcpMcpText2sqlPost(dai, {
    query: "<value>",
  });
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("mcpText2sqlGenerateSqlWithMcpMcpText2sqlPost failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                      | Type                                                                                                                                                                           | Required                                                                                                                                                                       | Description                                                                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `request`                                                                                                                                                                      | [models.MCPTextToSQLRequest](../../models/mcptexttosqlrequest.md)                                                                                                              | :heavy_check_mark:                                                                                                                                                             | The request object to use for the request.                                                                                                                                     |
| `options`                                                                                                                                                                      | RequestOptions                                                                                                                                                                 | :heavy_minus_sign:                                                                                                                                                             | Used to set various options for making HTTP requests.                                                                                                                          |
| `options.fetchOptions`                                                                                                                                                         | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                        | :heavy_minus_sign:                                                                                                                                                             | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed. |
| `options.retries`                                                                                                                                                              | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                  | :heavy_minus_sign:                                                                                                                                                             | Enables retrying HTTP requests under certain failure conditions.                                                                                                               |

### Response

**Promise\<[models.MCPTextToSQLResponse](../../models/mcptexttosqlresponse.md)\>**

### Errors

| Error Type                 | Status Code                | Content Type               |
| -------------------------- | -------------------------- | -------------------------- |
| errors.HTTPValidationError | 422                        | application/json           |
| errors.DaiDefaultError     | 4XX, 5XX                   | \*/\*                      |

## cleanupUserContextMcpCleanupPost

Clean up MCP context and resources for the current user

### Example Usage

<!-- UsageSnippet language="typescript" operationID="cleanup_user_context_mcp_cleanup_post" method="post" path="/mcp/cleanup" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.mcpText2sql.cleanupUserContextMcpCleanupPost();

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { mcpText2sqlCleanupUserContextMcpCleanupPost } from "@meshxdata/dai/funcs/mcpText2sqlCleanupUserContextMcpCleanupPost.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await mcpText2sqlCleanupUserContextMcpCleanupPost(dai);
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("mcpText2sqlCleanupUserContextMcpCleanupPost failed:", res.error);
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