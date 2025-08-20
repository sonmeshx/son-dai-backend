# Llm
(*llm*)

## Overview

### Available Operations

* [converseWithLlmLlmConversationPost](#conversewithllmllmconversationpost) - Converse With Llm
* [getConversationsLlmConversationsGet](#getconversationsllmconversationsget) - Get Conversations
* [getConversationLlmConversationConversationIdGet](#getconversationllmconversationconversationidget) - Get Conversation
* [generateSqlLlmGenerateSqlPost](#generatesqlllmgeneratesqlpost) - Generate Sql

## converseWithLlmLlmConversationPost

Converse with an LLM about data in the system

This endpoint:
1. Takes a user message and optional conversation ID
2. Sends the message to an LLM with available tools
3. Processes any tool calls made by the LLM
4. Returns the LLM's final response

### Example Usage

<!-- UsageSnippet language="typescript" operationID="converse_with_llm_llm_conversation_post" method="post" path="/llm/conversation" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.llm.converseWithLlmLlmConversationPost({
    message: "<value>",
  });

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { llmConverseWithLlmLlmConversationPost } from "@meshxdata/dai/funcs/llmConverseWithLlmLlmConversationPost.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await llmConverseWithLlmLlmConversationPost(dai, {
    message: "<value>",
  });
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("llmConverseWithLlmLlmConversationPost failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                      | Type                                                                                                                                                                           | Required                                                                                                                                                                       | Description                                                                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `request`                                                                                                                                                                      | [models.ConversationRequest](../../models/conversationrequest.md)                                                                                                              | :heavy_check_mark:                                                                                                                                                             | The request object to use for the request.                                                                                                                                     |
| `options`                                                                                                                                                                      | RequestOptions                                                                                                                                                                 | :heavy_minus_sign:                                                                                                                                                             | Used to set various options for making HTTP requests.                                                                                                                          |
| `options.fetchOptions`                                                                                                                                                         | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                        | :heavy_minus_sign:                                                                                                                                                             | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed. |
| `options.retries`                                                                                                                                                              | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                  | :heavy_minus_sign:                                                                                                                                                             | Enables retrying HTTP requests under certain failure conditions.                                                                                                               |

### Response

**Promise\<[models.ConversationResponse](../../models/conversationresponse.md)\>**

### Errors

| Error Type                 | Status Code                | Content Type               |
| -------------------------- | -------------------------- | -------------------------- |
| errors.HTTPValidationError | 422                        | application/json           |
| errors.DaiDefaultError     | 4XX, 5XX                   | \*/\*                      |

## getConversationsLlmConversationsGet

Get all conversations for the current user

### Example Usage

<!-- UsageSnippet language="typescript" operationID="get_conversations_llm_conversations_get" method="get" path="/llm/conversations" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.llm.getConversationsLlmConversationsGet();

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { llmGetConversationsLlmConversationsGet } from "@meshxdata/dai/funcs/llmGetConversationsLlmConversationsGet.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await llmGetConversationsLlmConversationsGet(dai);
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("llmGetConversationsLlmConversationsGet failed:", res.error);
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

**Promise\<[operations.GetConversationsLlmConversationsGetResponse[]](../../models/.md)\>**

### Errors

| Error Type             | Status Code            | Content Type           |
| ---------------------- | ---------------------- | ---------------------- |
| errors.DaiDefaultError | 4XX, 5XX               | \*/\*                  |

## getConversationLlmConversationConversationIdGet

Get a specific conversation by ID

### Example Usage

<!-- UsageSnippet language="typescript" operationID="get_conversation_llm_conversation__conversation_id__get" method="get" path="/llm/conversation/{conversation_id}" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.llm.getConversationLlmConversationConversationIdGet({
    conversationId: "<id>",
  });

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { llmGetConversationLlmConversationConversationIdGet } from "@meshxdata/dai/funcs/llmGetConversationLlmConversationConversationIdGet.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await llmGetConversationLlmConversationConversationIdGet(dai, {
    conversationId: "<id>",
  });
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("llmGetConversationLlmConversationConversationIdGet failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                      | Type                                                                                                                                                                           | Required                                                                                                                                                                       | Description                                                                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `request`                                                                                                                                                                      | [operations.GetConversationLlmConversationConversationIdGetRequest](../../models/operations/getconversationllmconversationconversationidgetrequest.md)                         | :heavy_check_mark:                                                                                                                                                             | The request object to use for the request.                                                                                                                                     |
| `options`                                                                                                                                                                      | RequestOptions                                                                                                                                                                 | :heavy_minus_sign:                                                                                                                                                             | Used to set various options for making HTTP requests.                                                                                                                          |
| `options.fetchOptions`                                                                                                                                                         | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                        | :heavy_minus_sign:                                                                                                                                                             | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed. |
| `options.retries`                                                                                                                                                              | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                  | :heavy_minus_sign:                                                                                                                                                             | Enables retrying HTTP requests under certain failure conditions.                                                                                                               |

### Response

**Promise\<[operations.ResponseGetConversationLlmConversationConversationIdGet](../../models/operations/responsegetconversationllmconversationconversationidget.md)\>**

### Errors

| Error Type                 | Status Code                | Content Type               |
| -------------------------- | -------------------------- | -------------------------- |
| errors.HTTPValidationError | 422                        | application/json           |
| errors.DaiDefaultError     | 4XX, 5XX                   | \*/\*                      |

## generateSqlLlmGenerateSqlPost

Generate SQL from natural language query

This endpoint:
1. Takes a natural language query
2. Optionally takes a dashboard_id to provide context
3. Generates SQL and explanation
4. Optionally executes the SQL and returns results

### Example Usage

<!-- UsageSnippet language="typescript" operationID="generate_sql_llm_generate_sql_post" method="post" path="/llm/generate_sql" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.llm.generateSqlLlmGenerateSqlPost({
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
import { llmGenerateSqlLlmGenerateSqlPost } from "@meshxdata/dai/funcs/llmGenerateSqlLlmGenerateSqlPost.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await llmGenerateSqlLlmGenerateSqlPost(dai, {
    query: "<value>",
  });
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("llmGenerateSqlLlmGenerateSqlPost failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                      | Type                                                                                                                                                                           | Required                                                                                                                                                                       | Description                                                                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `request`                                                                                                                                                                      | [models.SQLGenerationRequest](../../models/sqlgenerationrequest.md)                                                                                                            | :heavy_check_mark:                                                                                                                                                             | The request object to use for the request.                                                                                                                                     |
| `options`                                                                                                                                                                      | RequestOptions                                                                                                                                                                 | :heavy_minus_sign:                                                                                                                                                             | Used to set various options for making HTTP requests.                                                                                                                          |
| `options.fetchOptions`                                                                                                                                                         | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                        | :heavy_minus_sign:                                                                                                                                                             | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed. |
| `options.retries`                                                                                                                                                              | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                  | :heavy_minus_sign:                                                                                                                                                             | Enables retrying HTTP requests under certain failure conditions.                                                                                                               |

### Response

**Promise\<[models.SQLGenerationResponse](../../models/sqlgenerationresponse.md)\>**

### Errors

| Error Type                 | Status Code                | Content Type               |
| -------------------------- | -------------------------- | -------------------------- |
| errors.HTTPValidationError | 422                        | application/json           |
| errors.DaiDefaultError     | 4XX, 5XX                   | \*/\*                      |