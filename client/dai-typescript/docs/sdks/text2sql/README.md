# Text2sql
(*text2sql*)

## Overview

### Available Operations

* [generateSqlApiText2sqlPost](#generatesqlapitext2sqlpost) - Generate Sql Api
* [addFeedbackTest2sqlFeedbackPost](#addfeedbacktest2sqlfeedbackpost) - Add Feedback
* [getUserConversationsConversationsGet](#getuserconversationsconversationsget) - Get User Conversations
* [getConversationMessagesConversationsConversationIdMessagesGet](#getconversationmessagesconversationsconversationidmessagesget) - Get Conversation Messages
* [updateConversationConversationsConversationIdUpdatePost](#updateconversationconversationsconversationidupdatepost) - Update Conversation
* [archiveConversationConversationsConversationIdArchivePost](#archiveconversationconversationsconversationidarchivepost) - Archive Conversation
* [getUserStatisticsStatsGet](#getuserstatisticsstatsget) - Get User Statistics
* [getSampleQueriesSampleQueriesGet](#getsamplequeriessamplequeriesget) - Get Sample Queries
* [resetChatResetChatPost](#resetchatresetchatpost) - Reset Chat
* [getCapabilitiesCapabilitiesGet](#getcapabilitiescapabilitiesget) - Get Capabilities
* [clearCacheClearCachePost](#clearcacheclearcachepost) - Clear Cache
* [getCacheStatsCacheStatsGet](#getcachestatscachestatsget) - Get Cache Stats
* [executeSqlApiExecuteSqlPost](#executesqlapiexecutesqlpost) - Execute Sql Api
* [cleanupUserCleanupPost](#cleanupusercleanuppost) - Cleanup User

## generateSqlApiText2sqlPost

Generate SQL from natural language query and execute it

This endpoint handles the entire text-to-SQL workflow:
1. Converting natural language to SQL
2. Executing the SQL
3. Retrying with fixes if errors occur
4. Returning results in a structured format

When dashboard_id is provided, only the schema for products used in that dashboard will be available.
When conversation_id is provided, the request will be added to that existing conversation.

### Example Usage

<!-- UsageSnippet language="typescript" operationID="generate_sql_api_text2sql_post" method="post" path="/text2sql" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.text2sql.generateSqlApiText2sqlPost({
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
import { text2sqlGenerateSqlApiText2sqlPost } from "@meshxdata/dai/funcs/text2sqlGenerateSqlApiText2sqlPost.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await text2sqlGenerateSqlApiText2sqlPost(dai, {
    query: "<value>",
  });
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("text2sqlGenerateSqlApiText2sqlPost failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                      | Type                                                                                                                                                                           | Required                                                                                                                                                                       | Description                                                                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `request`                                                                                                                                                                      | [models.TextToSQLRequest](../../models/texttosqlrequest.md)                                                                                                                    | :heavy_check_mark:                                                                                                                                                             | The request object to use for the request.                                                                                                                                     |
| `options`                                                                                                                                                                      | RequestOptions                                                                                                                                                                 | :heavy_minus_sign:                                                                                                                                                             | Used to set various options for making HTTP requests.                                                                                                                          |
| `options.fetchOptions`                                                                                                                                                         | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                        | :heavy_minus_sign:                                                                                                                                                             | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed. |
| `options.retries`                                                                                                                                                              | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                  | :heavy_minus_sign:                                                                                                                                                             | Enables retrying HTTP requests under certain failure conditions.                                                                                                               |

### Response

**Promise\<[models.TextToSQLResponse](../../models/texttosqlresponse.md)\>**

### Errors

| Error Type                 | Status Code                | Content Type               |
| -------------------------- | -------------------------- | -------------------------- |
| errors.HTTPValidationError | 422                        | application/json           |
| errors.DaiDefaultError     | 4XX, 5XX                   | \*/\*                      |

## addFeedbackTest2sqlFeedbackPost

Add user feedback for a specific message

This feedback helps improve the system and track user satisfaction.

### Example Usage

<!-- UsageSnippet language="typescript" operationID="add_feedback_test2sql_feedback_post" method="post" path="/test2sql/feedback" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.text2sql.addFeedbackTest2sqlFeedbackPost({
    conversationId: "<id>",
    messageId: "<id>",
    feedbackType: "negative",
  });

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { text2sqlAddFeedbackTest2sqlFeedbackPost } from "@meshxdata/dai/funcs/text2sqlAddFeedbackTest2sqlFeedbackPost.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await text2sqlAddFeedbackTest2sqlFeedbackPost(dai, {
    conversationId: "<id>",
    messageId: "<id>",
    feedbackType: "negative",
  });
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("text2sqlAddFeedbackTest2sqlFeedbackPost failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                      | Type                                                                                                                                                                           | Required                                                                                                                                                                       | Description                                                                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `request`                                                                                                                                                                      | [models.FeedbackRequest](../../models/feedbackrequest.md)                                                                                                                      | :heavy_check_mark:                                                                                                                                                             | The request object to use for the request.                                                                                                                                     |
| `options`                                                                                                                                                                      | RequestOptions                                                                                                                                                                 | :heavy_minus_sign:                                                                                                                                                             | Used to set various options for making HTTP requests.                                                                                                                          |
| `options.fetchOptions`                                                                                                                                                         | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                        | :heavy_minus_sign:                                                                                                                                                             | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed. |
| `options.retries`                                                                                                                                                              | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                  | :heavy_minus_sign:                                                                                                                                                             | Enables retrying HTTP requests under certain failure conditions.                                                                                                               |

### Response

**Promise\<[any](../../models/.md)\>**

### Errors

| Error Type                 | Status Code                | Content Type               |
| -------------------------- | -------------------------- | -------------------------- |
| errors.HTTPValidationError | 422                        | application/json           |
| errors.DaiDefaultError     | 4XX, 5XX                   | \*/\*                      |

## getUserConversationsConversationsGet

Get all conversations for the current user

Returns a list of conversations with their metadata.

### Example Usage

<!-- UsageSnippet language="typescript" operationID="get_user_conversations_conversations_get" method="get" path="/conversations" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.text2sql.getUserConversationsConversationsGet({});

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { text2sqlGetUserConversationsConversationsGet } from "@meshxdata/dai/funcs/text2sqlGetUserConversationsConversationsGet.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await text2sqlGetUserConversationsConversationsGet(dai, {});
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("text2sqlGetUserConversationsConversationsGet failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                      | Type                                                                                                                                                                           | Required                                                                                                                                                                       | Description                                                                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `request`                                                                                                                                                                      | [operations.GetUserConversationsConversationsGetRequest](../../models/operations/getuserconversationsconversationsgetrequest.md)                                               | :heavy_check_mark:                                                                                                                                                             | The request object to use for the request.                                                                                                                                     |
| `options`                                                                                                                                                                      | RequestOptions                                                                                                                                                                 | :heavy_minus_sign:                                                                                                                                                             | Used to set various options for making HTTP requests.                                                                                                                          |
| `options.fetchOptions`                                                                                                                                                         | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                        | :heavy_minus_sign:                                                                                                                                                             | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed. |
| `options.retries`                                                                                                                                                              | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                  | :heavy_minus_sign:                                                                                                                                                             | Enables retrying HTTP requests under certain failure conditions.                                                                                                               |

### Response

**Promise\<[models.ConversationListResponse](../../models/conversationlistresponse.md)\>**

### Errors

| Error Type                 | Status Code                | Content Type               |
| -------------------------- | -------------------------- | -------------------------- |
| errors.HTTPValidationError | 422                        | application/json           |
| errors.DaiDefaultError     | 4XX, 5XX                   | \*/\*                      |

## getConversationMessagesConversationsConversationIdMessagesGet

Get all messages for a specific conversation

Returns messages in chronological order.

### Example Usage

<!-- UsageSnippet language="typescript" operationID="get_conversation_messages_conversations__conversation_id__messages_get" method="get" path="/conversations/{conversation_id}/messages" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.text2sql.getConversationMessagesConversationsConversationIdMessagesGet({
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
import { text2sqlGetConversationMessagesConversationsConversationIdMessagesGet } from "@meshxdata/dai/funcs/text2sqlGetConversationMessagesConversationsConversationIdMessagesGet.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await text2sqlGetConversationMessagesConversationsConversationIdMessagesGet(dai, {
    conversationId: "<id>",
  });
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("text2sqlGetConversationMessagesConversationsConversationIdMessagesGet failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                          | Type                                                                                                                                                                               | Required                                                                                                                                                                           | Description                                                                                                                                                                        |
| ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `request`                                                                                                                                                                          | [operations.GetConversationMessagesConversationsConversationIdMessagesGetRequest](../../models/operations/getconversationmessagesconversationsconversationidmessagesgetrequest.md) | :heavy_check_mark:                                                                                                                                                                 | The request object to use for the request.                                                                                                                                         |
| `options`                                                                                                                                                                          | RequestOptions                                                                                                                                                                     | :heavy_minus_sign:                                                                                                                                                                 | Used to set various options for making HTTP requests.                                                                                                                              |
| `options.fetchOptions`                                                                                                                                                             | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                            | :heavy_minus_sign:                                                                                                                                                                 | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed.     |
| `options.retries`                                                                                                                                                                  | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                      | :heavy_minus_sign:                                                                                                                                                                 | Enables retrying HTTP requests under certain failure conditions.                                                                                                                   |

### Response

**Promise\<[models.MessageListResponse](../../models/messagelistresponse.md)\>**

### Errors

| Error Type                 | Status Code                | Content Type               |
| -------------------------- | -------------------------- | -------------------------- |
| errors.HTTPValidationError | 422                        | application/json           |
| errors.DaiDefaultError     | 4XX, 5XX                   | \*/\*                      |

## updateConversationConversationsConversationIdUpdatePost

Update a conversation's metadata

Currently supports updating the title.

### Example Usage

<!-- UsageSnippet language="typescript" operationID="update_conversation_conversations__conversation_id__update_post" method="post" path="/conversations/{conversation_id}/update" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.text2sql.updateConversationConversationsConversationIdUpdatePost({
    conversationId: "<id>",
    title: "<value>",
  });

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { text2sqlUpdateConversationConversationsConversationIdUpdatePost } from "@meshxdata/dai/funcs/text2sqlUpdateConversationConversationsConversationIdUpdatePost.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await text2sqlUpdateConversationConversationsConversationIdUpdatePost(dai, {
    conversationId: "<id>",
    title: "<value>",
  });
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("text2sqlUpdateConversationConversationsConversationIdUpdatePost failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                      | Type                                                                                                                                                                           | Required                                                                                                                                                                       | Description                                                                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `request`                                                                                                                                                                      | [operations.UpdateConversationConversationsConversationIdUpdatePostRequest](../../models/operations/updateconversationconversationsconversationidupdatepostrequest.md)         | :heavy_check_mark:                                                                                                                                                             | The request object to use for the request.                                                                                                                                     |
| `options`                                                                                                                                                                      | RequestOptions                                                                                                                                                                 | :heavy_minus_sign:                                                                                                                                                             | Used to set various options for making HTTP requests.                                                                                                                          |
| `options.fetchOptions`                                                                                                                                                         | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                        | :heavy_minus_sign:                                                                                                                                                             | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed. |
| `options.retries`                                                                                                                                                              | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                  | :heavy_minus_sign:                                                                                                                                                             | Enables retrying HTTP requests under certain failure conditions.                                                                                                               |

### Response

**Promise\<[any](../../models/.md)\>**

### Errors

| Error Type                 | Status Code                | Content Type               |
| -------------------------- | -------------------------- | -------------------------- |
| errors.HTTPValidationError | 422                        | application/json           |
| errors.DaiDefaultError     | 4XX, 5XX                   | \*/\*                      |

## archiveConversationConversationsConversationIdArchivePost

Archive a conversation

Marks the conversation as inactive.

### Example Usage

<!-- UsageSnippet language="typescript" operationID="archive_conversation_conversations__conversation_id__archive_post" method="post" path="/conversations/{conversation_id}/archive" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.text2sql.archiveConversationConversationsConversationIdArchivePost({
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
import { text2sqlArchiveConversationConversationsConversationIdArchivePost } from "@meshxdata/dai/funcs/text2sqlArchiveConversationConversationsConversationIdArchivePost.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await text2sqlArchiveConversationConversationsConversationIdArchivePost(dai, {
    conversationId: "<id>",
  });
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("text2sqlArchiveConversationConversationsConversationIdArchivePost failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                      | Type                                                                                                                                                                           | Required                                                                                                                                                                       | Description                                                                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `request`                                                                                                                                                                      | [operations.ArchiveConversationConversationsConversationIdArchivePostRequest](../../models/operations/archiveconversationconversationsconversationidarchivepostrequest.md)     | :heavy_check_mark:                                                                                                                                                             | The request object to use for the request.                                                                                                                                     |
| `options`                                                                                                                                                                      | RequestOptions                                                                                                                                                                 | :heavy_minus_sign:                                                                                                                                                             | Used to set various options for making HTTP requests.                                                                                                                          |
| `options.fetchOptions`                                                                                                                                                         | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                        | :heavy_minus_sign:                                                                                                                                                             | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed. |
| `options.retries`                                                                                                                                                              | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                  | :heavy_minus_sign:                                                                                                                                                             | Enables retrying HTTP requests under certain failure conditions.                                                                                                               |

### Response

**Promise\<[any](../../models/.md)\>**

### Errors

| Error Type                 | Status Code                | Content Type               |
| -------------------------- | -------------------------- | -------------------------- |
| errors.HTTPValidationError | 422                        | application/json           |
| errors.DaiDefaultError     | 4XX, 5XX                   | \*/\*                      |

## getUserStatisticsStatsGet

Get activity statistics for the current user

Returns daily activity stats and a summary.

### Example Usage

<!-- UsageSnippet language="typescript" operationID="get_user_statistics_stats_get" method="get" path="/stats" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.text2sql.getUserStatisticsStatsGet({});

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { text2sqlGetUserStatisticsStatsGet } from "@meshxdata/dai/funcs/text2sqlGetUserStatisticsStatsGet.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await text2sqlGetUserStatisticsStatsGet(dai, {});
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("text2sqlGetUserStatisticsStatsGet failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                      | Type                                                                                                                                                                           | Required                                                                                                                                                                       | Description                                                                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `request`                                                                                                                                                                      | [operations.GetUserStatisticsStatsGetRequest](../../models/operations/getuserstatisticsstatsgetrequest.md)                                                                     | :heavy_check_mark:                                                                                                                                                             | The request object to use for the request.                                                                                                                                     |
| `options`                                                                                                                                                                      | RequestOptions                                                                                                                                                                 | :heavy_minus_sign:                                                                                                                                                             | Used to set various options for making HTTP requests.                                                                                                                          |
| `options.fetchOptions`                                                                                                                                                         | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                        | :heavy_minus_sign:                                                                                                                                                             | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed. |
| `options.retries`                                                                                                                                                              | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                  | :heavy_minus_sign:                                                                                                                                                             | Enables retrying HTTP requests under certain failure conditions.                                                                                                               |

### Response

**Promise\<[models.UserStatsResponse](../../models/userstatsresponse.md)\>**

### Errors

| Error Type                 | Status Code                | Content Type               |
| -------------------------- | -------------------------- | -------------------------- |
| errors.HTTPValidationError | 422                        | application/json           |
| errors.DaiDefaultError     | 4XX, 5XX                   | \*/\*                      |

## getSampleQueriesSampleQueriesGet

Get sample natural language queries for the UI

These can be used to populate a dropdown of example queries
that users can select from

### Example Usage

<!-- UsageSnippet language="typescript" operationID="get_sample_queries_sample_queries_get" method="get" path="/sample_queries" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.text2sql.getSampleQueriesSampleQueriesGet();

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { text2sqlGetSampleQueriesSampleQueriesGet } from "@meshxdata/dai/funcs/text2sqlGetSampleQueriesSampleQueriesGet.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await text2sqlGetSampleQueriesSampleQueriesGet(dai);
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("text2sqlGetSampleQueriesSampleQueriesGet failed:", res.error);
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

**Promise\<[models.SampleQuery[]](../../models/.md)\>**

### Errors

| Error Type             | Status Code            | Content Type           |
| ---------------------- | ---------------------- | ---------------------- |
| errors.DaiDefaultError | 4XX, 5XX               | \*/\*                  |

## resetChatResetChatPost

Reset the chat history for the text-to-SQL converter

Use this when starting a new conversation

### Example Usage

<!-- UsageSnippet language="typescript" operationID="reset_chat_reset_chat_post" method="post" path="/reset_chat" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.text2sql.resetChatResetChatPost();

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { text2sqlResetChatResetChatPost } from "@meshxdata/dai/funcs/text2sqlResetChatResetChatPost.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await text2sqlResetChatResetChatPost(dai);
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("text2sqlResetChatResetChatPost failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                      | Type                                                                                                                                                                           | Required                                                                                                                                                                       | Description                                                                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `request`                                                                                                                                                                      | [operations.ResetChatResetChatPostRequest](../../models/operations/resetchatresetchatpostrequest.md)                                                                           | :heavy_check_mark:                                                                                                                                                             | The request object to use for the request.                                                                                                                                     |
| `options`                                                                                                                                                                      | RequestOptions                                                                                                                                                                 | :heavy_minus_sign:                                                                                                                                                             | Used to set various options for making HTTP requests.                                                                                                                          |
| `options.fetchOptions`                                                                                                                                                         | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                        | :heavy_minus_sign:                                                                                                                                                             | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed. |
| `options.retries`                                                                                                                                                              | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                  | :heavy_minus_sign:                                                                                                                                                             | Enables retrying HTTP requests under certain failure conditions.                                                                                                               |

### Response

**Promise\<[any](../../models/.md)\>**

### Errors

| Error Type                 | Status Code                | Content Type               |
| -------------------------- | -------------------------- | -------------------------- |
| errors.HTTPValidationError | 422                        | application/json           |
| errors.DaiDefaultError     | 4XX, 5XX                   | \*/\*                      |

## getCapabilitiesCapabilitiesGet

Get information about what can be queried

Returns high-level information about available data domains and query capabilities
without exposing detailed schema information

### Example Usage

<!-- UsageSnippet language="typescript" operationID="get_capabilities_capabilities_get" method="get" path="/capabilities" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.text2sql.getCapabilitiesCapabilitiesGet();

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { text2sqlGetCapabilitiesCapabilitiesGet } from "@meshxdata/dai/funcs/text2sqlGetCapabilitiesCapabilitiesGet.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await text2sqlGetCapabilitiesCapabilitiesGet(dai);
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("text2sqlGetCapabilitiesCapabilitiesGet failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                      | Type                                                                                                                                                                           | Required                                                                                                                                                                       | Description                                                                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `request`                                                                                                                                                                      | [operations.GetCapabilitiesCapabilitiesGetRequest](../../models/operations/getcapabilitiescapabilitiesgetrequest.md)                                                           | :heavy_check_mark:                                                                                                                                                             | The request object to use for the request.                                                                                                                                     |
| `options`                                                                                                                                                                      | RequestOptions                                                                                                                                                                 | :heavy_minus_sign:                                                                                                                                                             | Used to set various options for making HTTP requests.                                                                                                                          |
| `options.fetchOptions`                                                                                                                                                         | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                        | :heavy_minus_sign:                                                                                                                                                             | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed. |
| `options.retries`                                                                                                                                                              | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                  | :heavy_minus_sign:                                                                                                                                                             | Enables retrying HTTP requests under certain failure conditions.                                                                                                               |

### Response

**Promise\<[models.QueryCapability](../../models/querycapability.md)\>**

### Errors

| Error Type                 | Status Code                | Content Type               |
| -------------------------- | -------------------------- | -------------------------- |
| errors.HTTPValidationError | 422                        | application/json           |
| errors.DaiDefaultError     | 4XX, 5XX                   | \*/\*                      |

## clearCacheClearCachePost

Clear the distinct values cache

This is useful for administrators to force refreshing the cache
after database updates

### Example Usage

<!-- UsageSnippet language="typescript" operationID="clear_cache_clear_cache_post" method="post" path="/clear_cache" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.text2sql.clearCacheClearCachePost();

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { text2sqlClearCacheClearCachePost } from "@meshxdata/dai/funcs/text2sqlClearCacheClearCachePost.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await text2sqlClearCacheClearCachePost(dai);
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("text2sqlClearCacheClearCachePost failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                      | Type                                                                                                                                                                           | Required                                                                                                                                                                       | Description                                                                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `request`                                                                                                                                                                      | [operations.ClearCacheClearCachePostRequest](../../models/operations/clearcacheclearcachepostrequest.md)                                                                       | :heavy_check_mark:                                                                                                                                                             | The request object to use for the request.                                                                                                                                     |
| `options`                                                                                                                                                                      | RequestOptions                                                                                                                                                                 | :heavy_minus_sign:                                                                                                                                                             | Used to set various options for making HTTP requests.                                                                                                                          |
| `options.fetchOptions`                                                                                                                                                         | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                        | :heavy_minus_sign:                                                                                                                                                             | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed. |
| `options.retries`                                                                                                                                                              | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                  | :heavy_minus_sign:                                                                                                                                                             | Enables retrying HTTP requests under certain failure conditions.                                                                                                               |

### Response

**Promise\<[any](../../models/.md)\>**

### Errors

| Error Type                 | Status Code                | Content Type               |
| -------------------------- | -------------------------- | -------------------------- |
| errors.HTTPValidationError | 422                        | application/json           |
| errors.DaiDefaultError     | 4XX, 5XX                   | \*/\*                      |

## getCacheStatsCacheStatsGet

Get statistics about the distinct values cache

Returns information about the cache size and entry ages

### Example Usage

<!-- UsageSnippet language="typescript" operationID="get_cache_stats_cache_stats_get" method="get" path="/cache_stats" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.text2sql.getCacheStatsCacheStatsGet();

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { text2sqlGetCacheStatsCacheStatsGet } from "@meshxdata/dai/funcs/text2sqlGetCacheStatsCacheStatsGet.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await text2sqlGetCacheStatsCacheStatsGet(dai);
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("text2sqlGetCacheStatsCacheStatsGet failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                      | Type                                                                                                                                                                           | Required                                                                                                                                                                       | Description                                                                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `request`                                                                                                                                                                      | [operations.GetCacheStatsCacheStatsGetRequest](../../models/operations/getcachestatscachestatsgetrequest.md)                                                                   | :heavy_check_mark:                                                                                                                                                             | The request object to use for the request.                                                                                                                                     |
| `options`                                                                                                                                                                      | RequestOptions                                                                                                                                                                 | :heavy_minus_sign:                                                                                                                                                             | Used to set various options for making HTTP requests.                                                                                                                          |
| `options.fetchOptions`                                                                                                                                                         | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                        | :heavy_minus_sign:                                                                                                                                                             | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed. |
| `options.retries`                                                                                                                                                              | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                  | :heavy_minus_sign:                                                                                                                                                             | Enables retrying HTTP requests under certain failure conditions.                                                                                                               |

### Response

**Promise\<[any](../../models/.md)\>**

### Errors

| Error Type                 | Status Code                | Content Type               |
| -------------------------- | -------------------------- | -------------------------- |
| errors.HTTPValidationError | 422                        | application/json           |
| errors.DaiDefaultError     | 4XX, 5XX                   | \*/\*                      |

## executeSqlApiExecuteSqlPost

Execute a raw SQL query (for development and testing)

This endpoint is useful for testing SQL queries directly
without going through the text-to-SQL conversion.

### Example Usage

<!-- UsageSnippet language="typescript" operationID="execute_sql_api_execute_sql_post" method="post" path="/execute_sql" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.text2sql.executeSqlApiExecuteSqlPost({
    sql: "<value>",
  });

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { text2sqlExecuteSqlApiExecuteSqlPost } from "@meshxdata/dai/funcs/text2sqlExecuteSqlApiExecuteSqlPost.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await text2sqlExecuteSqlApiExecuteSqlPost(dai, {
    sql: "<value>",
  });
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("text2sqlExecuteSqlApiExecuteSqlPost failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                      | Type                                                                                                                                                                           | Required                                                                                                                                                                       | Description                                                                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `request`                                                                                                                                                                      | [operations.ExecuteSqlApiExecuteSqlPostRequest](../../models/operations/executesqlapiexecutesqlpostrequest.md)                                                                 | :heavy_check_mark:                                                                                                                                                             | The request object to use for the request.                                                                                                                                     |
| `options`                                                                                                                                                                      | RequestOptions                                                                                                                                                                 | :heavy_minus_sign:                                                                                                                                                             | Used to set various options for making HTTP requests.                                                                                                                          |
| `options.fetchOptions`                                                                                                                                                         | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                        | :heavy_minus_sign:                                                                                                                                                             | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed. |
| `options.retries`                                                                                                                                                              | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                  | :heavy_minus_sign:                                                                                                                                                             | Enables retrying HTTP requests under certain failure conditions.                                                                                                               |

### Response

**Promise\<[any](../../models/.md)\>**

### Errors

| Error Type                 | Status Code                | Content Type               |
| -------------------------- | -------------------------- | -------------------------- |
| errors.HTTPValidationError | 422                        | application/json           |
| errors.DaiDefaultError     | 4XX, 5XX                   | \*/\*                      |

## cleanupUserCleanupPost

Clean up resources for the current user

This endpoint should be called when a user is done with their session
to free up resources.

### Example Usage

<!-- UsageSnippet language="typescript" operationID="cleanup_user_cleanup_post" method="post" path="/cleanup" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.text2sql.cleanupUserCleanupPost();

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { text2sqlCleanupUserCleanupPost } from "@meshxdata/dai/funcs/text2sqlCleanupUserCleanupPost.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await text2sqlCleanupUserCleanupPost(dai);
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("text2sqlCleanupUserCleanupPost failed:", res.error);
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