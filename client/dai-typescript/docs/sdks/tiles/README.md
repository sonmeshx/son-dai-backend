# Tiles
(*tiles*)

## Overview

### Available Operations

* [create](#create) - Create Tile
* [list](#list) - List Tiles
* [get](#get) - Get Tile With Metrics
* [update](#update) - Update Tile
* [delete](#delete) - Delete Tile
* [getByOwner](#getbyowner) - Get Tiles By Owner
* [getByDashboard](#getbydashboard) - Get Tiles By Dashboard
* [associateMetric](#associatemetric) - Associate Metric With Tile
* [removeMetric](#removemetric) - Remove Metric From Tile
* [updateMetricOrder](#updatemetricorder) - Update Metric Order

## create

Create a new tile.

Args:
    tile_data: Tile creation data
    session: Database session dependency
    user: Current authenticated user

Returns:
    Created tile response

Raises:
    HTTPException: 400 if invalid data, 403 if access denied

### Example Usage

<!-- UsageSnippet language="typescript" operationID="create_tile_api_v1_tiles__post" method="post" path="/api/v1/tiles/" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.tiles.create({
    name: "<value>",
    description: "whoa across bend outdo cook relative above wiggly impressionable",
    type: "REFERENCE_METRICS",
    productName: "<value>",
    productUrn: "<value>",
    organizationId: 601533,
    ownerId: 872996,
  });

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { tilesCreate } from "@meshxdata/dai/funcs/tilesCreate.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await tilesCreate(dai, {
    name: "<value>",
    description: "whoa across bend outdo cook relative above wiggly impressionable",
    type: "REFERENCE_METRICS",
    productName: "<value>",
    productUrn: "<value>",
    organizationId: 601533,
    ownerId: 872996,
  });
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("tilesCreate failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                      | Type                                                                                                                                                                           | Required                                                                                                                                                                       | Description                                                                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `request`                                                                                                                                                                      | [models.TileCreate](../../models/tilecreate.md)                                                                                                                                | :heavy_check_mark:                                                                                                                                                             | The request object to use for the request.                                                                                                                                     |
| `options`                                                                                                                                                                      | RequestOptions                                                                                                                                                                 | :heavy_minus_sign:                                                                                                                                                             | Used to set various options for making HTTP requests.                                                                                                                          |
| `options.fetchOptions`                                                                                                                                                         | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                        | :heavy_minus_sign:                                                                                                                                                             | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed. |
| `options.retries`                                                                                                                                                              | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                  | :heavy_minus_sign:                                                                                                                                                             | Enables retrying HTTP requests under certain failure conditions.                                                                                                               |

### Response

**Promise\<[models.TileResponse](../../models/tileresponse.md)\>**

### Errors

| Error Type                 | Status Code                | Content Type               |
| -------------------------- | -------------------------- | -------------------------- |
| errors.HTTPValidationError | 422                        | application/json           |
| errors.DaiDefaultError     | 4XX, 5XX                   | \*/\*                      |

## list

List tiles in an organization with pagination and optional search.

Args:
    organization_id: Organization ID to filter tiles
    page: Page number (1-based)
    size: Page size (1-1000)
    search: Optional search term for tile names
    session: Database session dependency
    user: Current authenticated user

Returns:
    Paginated list of tiles

Raises:
    HTTPException: 400 if invalid parameters, 403 if access denied

### Example Usage

<!-- UsageSnippet language="typescript" operationID="list_tiles_api_v1_tiles__get" method="get" path="/api/v1/tiles/" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.tiles.list({
    organizationId: 266477,
  });

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { tilesList } from "@meshxdata/dai/funcs/tilesList.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await tilesList(dai, {
    organizationId: 266477,
  });
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("tilesList failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                      | Type                                                                                                                                                                           | Required                                                                                                                                                                       | Description                                                                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `request`                                                                                                                                                                      | [operations.ListTilesApiV1TilesGetRequest](../../models/operations/listtilesapiv1tilesgetrequest.md)                                                                           | :heavy_check_mark:                                                                                                                                                             | The request object to use for the request.                                                                                                                                     |
| `options`                                                                                                                                                                      | RequestOptions                                                                                                                                                                 | :heavy_minus_sign:                                                                                                                                                             | Used to set various options for making HTTP requests.                                                                                                                          |
| `options.fetchOptions`                                                                                                                                                         | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                        | :heavy_minus_sign:                                                                                                                                                             | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed. |
| `options.retries`                                                                                                                                                              | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                  | :heavy_minus_sign:                                                                                                                                                             | Enables retrying HTTP requests under certain failure conditions.                                                                                                               |

### Response

**Promise\<[models.TileList](../../models/tilelist.md)\>**

### Errors

| Error Type                 | Status Code                | Content Type               |
| -------------------------- | -------------------------- | -------------------------- |
| errors.HTTPValidationError | 422                        | application/json           |
| errors.DaiDefaultError     | 4XX, 5XX                   | \*/\*                      |

## get

Get a tile by ID with all associated metrics details.

Args:
    tile_id: ID of the tile to retrieve
    session: Database session dependency
    user: Current authenticated user

Returns:
    Tile response with metrics details

Raises:
    HTTPException: 404 if tile not found, 403 if access denied

### Example Usage

<!-- UsageSnippet language="typescript" operationID="get_tile_with_metrics_api_v1_tiles__tile_id__get" method="get" path="/api/v1/tiles/{tile_id}" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.tiles.get({
    tileId: 91258,
  });

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { tilesGet } from "@meshxdata/dai/funcs/tilesGet.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await tilesGet(dai, {
    tileId: 91258,
  });
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("tilesGet failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                      | Type                                                                                                                                                                           | Required                                                                                                                                                                       | Description                                                                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `request`                                                                                                                                                                      | [operations.GetTileWithMetricsApiV1TilesTileIdGetRequest](../../models/operations/gettilewithmetricsapiv1tilestileidgetrequest.md)                                             | :heavy_check_mark:                                                                                                                                                             | The request object to use for the request.                                                                                                                                     |
| `options`                                                                                                                                                                      | RequestOptions                                                                                                                                                                 | :heavy_minus_sign:                                                                                                                                                             | Used to set various options for making HTTP requests.                                                                                                                          |
| `options.fetchOptions`                                                                                                                                                         | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                        | :heavy_minus_sign:                                                                                                                                                             | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed. |
| `options.retries`                                                                                                                                                              | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                  | :heavy_minus_sign:                                                                                                                                                             | Enables retrying HTTP requests under certain failure conditions.                                                                                                               |

### Response

**Promise\<[models.TileWithMetricsResponse](../../models/tilewithmetricsresponse.md)\>**

### Errors

| Error Type                 | Status Code                | Content Type               |
| -------------------------- | -------------------------- | -------------------------- |
| errors.HTTPValidationError | 422                        | application/json           |
| errors.DaiDefaultError     | 4XX, 5XX                   | \*/\*                      |

## update

Update a tile.

Args:
    tile_id: ID of the tile to update
    tile_data: Tile update data
    session: Database session dependency
    user: Current authenticated user

Returns:
    Updated tile response

Raises:
    HTTPException: 404 if tile not found, 403 if access denied

### Example Usage

<!-- UsageSnippet language="typescript" operationID="update_tile_api_v1_tiles__tile_id__put" method="put" path="/api/v1/tiles/{tile_id}" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.tiles.update({
    tileId: 285174,
    tileUpdate: {
      name: "<value>",
      description: null,
      type: "REFERENCE_METRICS",
      config: {
        "key": "<value>",
        "key1": "<value>",
        "key2": "<value>",
      },
      productName: null,
      productUrn: "<value>",
      tileMetadata: {
        "key": "<value>",
        "key1": "<value>",
        "key2": "<value>",
      },
      tags: [
        "<value 1>",
        "<value 2>",
      ],
    },
  });

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { tilesUpdate } from "@meshxdata/dai/funcs/tilesUpdate.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await tilesUpdate(dai, {
    tileId: 285174,
    tileUpdate: {
      name: "<value>",
      description: null,
      type: "REFERENCE_METRICS",
      config: {
        "key": "<value>",
        "key1": "<value>",
        "key2": "<value>",
      },
      productName: null,
      productUrn: "<value>",
      tileMetadata: {
        "key": "<value>",
        "key1": "<value>",
        "key2": "<value>",
      },
      tags: [
        "<value 1>",
        "<value 2>",
      ],
    },
  });
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("tilesUpdate failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                      | Type                                                                                                                                                                           | Required                                                                                                                                                                       | Description                                                                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `request`                                                                                                                                                                      | [operations.UpdateTileApiV1TilesTileIdPutRequest](../../models/operations/updatetileapiv1tilestileidputrequest.md)                                                             | :heavy_check_mark:                                                                                                                                                             | The request object to use for the request.                                                                                                                                     |
| `options`                                                                                                                                                                      | RequestOptions                                                                                                                                                                 | :heavy_minus_sign:                                                                                                                                                             | Used to set various options for making HTTP requests.                                                                                                                          |
| `options.fetchOptions`                                                                                                                                                         | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                        | :heavy_minus_sign:                                                                                                                                                             | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed. |
| `options.retries`                                                                                                                                                              | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                  | :heavy_minus_sign:                                                                                                                                                             | Enables retrying HTTP requests under certain failure conditions.                                                                                                               |

### Response

**Promise\<[models.TileResponse](../../models/tileresponse.md)\>**

### Errors

| Error Type                 | Status Code                | Content Type               |
| -------------------------- | -------------------------- | -------------------------- |
| errors.HTTPValidationError | 422                        | application/json           |
| errors.DaiDefaultError     | 4XX, 5XX                   | \*/\*                      |

## delete

Delete a tile.

Args:
    tile_id: ID of the tile to delete
    session: Database session dependency
    user: Current authenticated user

Returns:
    Success message

Raises:
    HTTPException: 404 if tile not found, 403 if access denied

### Example Usage

<!-- UsageSnippet language="typescript" operationID="delete_tile_api_v1_tiles__tile_id__delete" method="delete" path="/api/v1/tiles/{tile_id}" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.tiles.delete({
    tileId: 714337,
  });

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { tilesDelete } from "@meshxdata/dai/funcs/tilesDelete.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await tilesDelete(dai, {
    tileId: 714337,
  });
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("tilesDelete failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                      | Type                                                                                                                                                                           | Required                                                                                                                                                                       | Description                                                                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `request`                                                                                                                                                                      | [operations.DeleteTileApiV1TilesTileIdDeleteRequest](../../models/operations/deletetileapiv1tilestileiddeleterequest.md)                                                       | :heavy_check_mark:                                                                                                                                                             | The request object to use for the request.                                                                                                                                     |
| `options`                                                                                                                                                                      | RequestOptions                                                                                                                                                                 | :heavy_minus_sign:                                                                                                                                                             | Used to set various options for making HTTP requests.                                                                                                                          |
| `options.fetchOptions`                                                                                                                                                         | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                        | :heavy_minus_sign:                                                                                                                                                             | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed. |
| `options.retries`                                                                                                                                                              | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                  | :heavy_minus_sign:                                                                                                                                                             | Enables retrying HTTP requests under certain failure conditions.                                                                                                               |

### Response

**Promise\<[{ [k: string]: any }](../../models/.md)\>**

### Errors

| Error Type                 | Status Code                | Content Type               |
| -------------------------- | -------------------------- | -------------------------- |
| errors.HTTPValidationError | 422                        | application/json           |
| errors.DaiDefaultError     | 4XX, 5XX                   | \*/\*                      |

## getByOwner

Get tiles by owner in a specific organization.

Args:
    organization_id: Organization ID
    owner_id: Owner ID to filter tiles
    session: Database session dependency
    user: Current authenticated user

Returns:
    List of tiles owned by the specified user

Raises:
    HTTPException: 400 if invalid parameters, 403 if access denied

### Example Usage

<!-- UsageSnippet language="typescript" operationID="get_tiles_by_owner_api_v1_tiles_organization__organization_id__owner__owner_id__get" method="get" path="/api/v1/tiles/organization/{organization_id}/owner/{owner_id}" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.tiles.getByOwner({
    organizationId: 253970,
    ownerId: 470845,
  });

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { tilesGetByOwner } from "@meshxdata/dai/funcs/tilesGetByOwner.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await tilesGetByOwner(dai, {
    organizationId: 253970,
    ownerId: 470845,
  });
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("tilesGetByOwner failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                                    | Type                                                                                                                                                                                         | Required                                                                                                                                                                                     | Description                                                                                                                                                                                  |
| -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `request`                                                                                                                                                                                    | [operations.GetTilesByOwnerApiV1TilesOrganizationOrganizationIdOwnerOwnerIdGetRequest](../../models/operations/gettilesbyownerapiv1tilesorganizationorganizationidownerowneridgetrequest.md) | :heavy_check_mark:                                                                                                                                                                           | The request object to use for the request.                                                                                                                                                   |
| `options`                                                                                                                                                                                    | RequestOptions                                                                                                                                                                               | :heavy_minus_sign:                                                                                                                                                                           | Used to set various options for making HTTP requests.                                                                                                                                        |
| `options.fetchOptions`                                                                                                                                                                       | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                                      | :heavy_minus_sign:                                                                                                                                                                           | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed.               |
| `options.retries`                                                                                                                                                                            | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                                | :heavy_minus_sign:                                                                                                                                                                           | Enables retrying HTTP requests under certain failure conditions.                                                                                                                             |

### Response

**Promise\<[models.TileResponse[]](../../models/.md)\>**

### Errors

| Error Type                 | Status Code                | Content Type               |
| -------------------------- | -------------------------- | -------------------------- |
| errors.HTTPValidationError | 422                        | application/json           |
| errors.DaiDefaultError     | 4XX, 5XX                   | \*/\*                      |

## getByDashboard

Get all tiles used in a specific dashboard.

Args:
    dashboard_id: Dashboard ID to get tiles for
    session: Database session dependency
    user: Current authenticated user

Returns:
    List of tiles used in the dashboard

Raises:
    HTTPException: 404 if dashboard not found, 403 if access denied

### Example Usage

<!-- UsageSnippet language="typescript" operationID="get_tiles_by_dashboard_api_v1_tiles_dashboard__dashboard_id__get" method="get" path="/api/v1/tiles/dashboard/{dashboard_id}" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.tiles.getByDashboard({
    dashboardId: 381200,
  });

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { tilesGetByDashboard } from "@meshxdata/dai/funcs/tilesGetByDashboard.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await tilesGetByDashboard(dai, {
    dashboardId: 381200,
  });
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("tilesGetByDashboard failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                      | Type                                                                                                                                                                           | Required                                                                                                                                                                       | Description                                                                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `request`                                                                                                                                                                      | [operations.GetTilesByDashboardApiV1TilesDashboardDashboardIdGetRequest](../../models/operations/gettilesbydashboardapiv1tilesdashboarddashboardidgetrequest.md)               | :heavy_check_mark:                                                                                                                                                             | The request object to use for the request.                                                                                                                                     |
| `options`                                                                                                                                                                      | RequestOptions                                                                                                                                                                 | :heavy_minus_sign:                                                                                                                                                             | Used to set various options for making HTTP requests.                                                                                                                          |
| `options.fetchOptions`                                                                                                                                                         | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                        | :heavy_minus_sign:                                                                                                                                                             | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed. |
| `options.retries`                                                                                                                                                              | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                  | :heavy_minus_sign:                                                                                                                                                             | Enables retrying HTTP requests under certain failure conditions.                                                                                                               |

### Response

**Promise\<[models.TileResponse[]](../../models/.md)\>**

### Errors

| Error Type                 | Status Code                | Content Type               |
| -------------------------- | -------------------------- | -------------------------- |
| errors.HTTPValidationError | 422                        | application/json           |
| errors.DaiDefaultError     | 4XX, 5XX                   | \*/\*                      |

## associateMetric

Associate a metric with a tile.

Args:
    tile_id: ID of the tile
    metric_id: ID of the metric to associate
    session: Database session dependency
    user: Current authenticated user

Returns:
    Success message

Raises:
    HTTPException: 404 if tile or metric not found, 403 if access denied,
    409 if already associated

### Example Usage

<!-- UsageSnippet language="typescript" operationID="associate_metric_with_tile_api_v1_tiles__tile_id__metrics__metric_id__post" method="post" path="/api/v1/tiles/{tile_id}/metrics/{metric_id}" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.tiles.associateMetric({
    tileId: 977234,
    metricId: 157931,
  });

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { tilesAssociateMetric } from "@meshxdata/dai/funcs/tilesAssociateMetric.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await tilesAssociateMetric(dai, {
    tileId: 977234,
    metricId: 157931,
  });
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("tilesAssociateMetric failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                      | Type                                                                                                                                                                           | Required                                                                                                                                                                       | Description                                                                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `request`                                                                                                                                                                      | [operations.AssociateMetricWithTileApiV1TilesTileIdMetricsMetricIdPostRequest](../../models/operations/associatemetricwithtileapiv1tilestileidmetricsmetricidpostrequest.md)   | :heavy_check_mark:                                                                                                                                                             | The request object to use for the request.                                                                                                                                     |
| `options`                                                                                                                                                                      | RequestOptions                                                                                                                                                                 | :heavy_minus_sign:                                                                                                                                                             | Used to set various options for making HTTP requests.                                                                                                                          |
| `options.fetchOptions`                                                                                                                                                         | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                        | :heavy_minus_sign:                                                                                                                                                             | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed. |
| `options.retries`                                                                                                                                                              | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                  | :heavy_minus_sign:                                                                                                                                                             | Enables retrying HTTP requests under certain failure conditions.                                                                                                               |

### Response

**Promise\<[{ [k: string]: any }](../../models/.md)\>**

### Errors

| Error Type                 | Status Code                | Content Type               |
| -------------------------- | -------------------------- | -------------------------- |
| errors.HTTPValidationError | 422                        | application/json           |
| errors.DaiDefaultError     | 4XX, 5XX                   | \*/\*                      |

## removeMetric

Remove association between a metric and a tile.

Args:
    tile_id: ID of the tile
    metric_id: ID of the metric to remove
    session: Database session dependency
    user: Current authenticated user

Returns:
    Success message

Raises:
    HTTPException: 404 if tile not found or association doesn't exist,
    403 if access denied

### Example Usage

<!-- UsageSnippet language="typescript" operationID="remove_metric_from_tile_api_v1_tiles__tile_id__metrics__metric_id__delete" method="delete" path="/api/v1/tiles/{tile_id}/metrics/{metric_id}" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.tiles.removeMetric({
    tileId: 612061,
    metricId: 985312,
  });

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { tilesRemoveMetric } from "@meshxdata/dai/funcs/tilesRemoveMetric.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await tilesRemoveMetric(dai, {
    tileId: 612061,
    metricId: 985312,
  });
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("tilesRemoveMetric failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                      | Type                                                                                                                                                                           | Required                                                                                                                                                                       | Description                                                                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `request`                                                                                                                                                                      | [operations.RemoveMetricFromTileApiV1TilesTileIdMetricsMetricIdDeleteRequest](../../models/operations/removemetricfromtileapiv1tilestileidmetricsmetriciddeleterequest.md)     | :heavy_check_mark:                                                                                                                                                             | The request object to use for the request.                                                                                                                                     |
| `options`                                                                                                                                                                      | RequestOptions                                                                                                                                                                 | :heavy_minus_sign:                                                                                                                                                             | Used to set various options for making HTTP requests.                                                                                                                          |
| `options.fetchOptions`                                                                                                                                                         | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                        | :heavy_minus_sign:                                                                                                                                                             | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed. |
| `options.retries`                                                                                                                                                              | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                  | :heavy_minus_sign:                                                                                                                                                             | Enables retrying HTTP requests under certain failure conditions.                                                                                                               |

### Response

**Promise\<[{ [k: string]: any }](../../models/.md)\>**

### Errors

| Error Type                 | Status Code                | Content Type               |
| -------------------------- | -------------------------- | -------------------------- |
| errors.HTTPValidationError | 422                        | application/json           |
| errors.DaiDefaultError     | 4XX, 5XX                   | \*/\*                      |

## updateMetricOrder

Update the order of metrics in a tile.

Args:
    tile_id: ID of the tile
    order_request: Request containing metric IDs and their new orders
    session: Database session dependency
    user: Current authenticated user

Returns:
    MetricOrderResponse with success message and ordered metric IDs

Raises:
    HTTPException: 404 if tile not found, 403 if access denied,
    400 if invalid metric IDs provided

### Example Usage

<!-- UsageSnippet language="typescript" operationID="update_metric_order_api_v1_tiles__tile_id__metrics_order_put" method="put" path="/api/v1/tiles/{tile_id}/metrics/order" -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.tiles.updateMetricOrder({
    tileId: 219218,
    metricOrderUpdateRequest: {
      metricOrders: [
        {
          metricId: 340358,
          order: 742664,
        },
      ],
    },
  });

  console.log(result);
}

run();
```

### Standalone function

The standalone function version of this method:

```typescript
import { DaiCore } from "@meshxdata/dai/core.js";
import { tilesUpdateMetricOrder } from "@meshxdata/dai/funcs/tilesUpdateMetricOrder.js";

// Use `DaiCore` for best tree-shaking performance.
// You can create one instance of it to use across an application.
const dai = new DaiCore({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const res = await tilesUpdateMetricOrder(dai, {
    tileId: 219218,
    metricOrderUpdateRequest: {
      metricOrders: [
        {
          metricId: 340358,
          order: 742664,
        },
      ],
    },
  });
  if (res.ok) {
    const { value: result } = res;
    console.log(result);
  } else {
    console.log("tilesUpdateMetricOrder failed:", res.error);
  }
}

run();
```

### Parameters

| Parameter                                                                                                                                                                      | Type                                                                                                                                                                           | Required                                                                                                                                                                       | Description                                                                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `request`                                                                                                                                                                      | [operations.UpdateMetricOrderApiV1TilesTileIdMetricsOrderPutRequest](../../models/operations/updatemetricorderapiv1tilestileidmetricsorderputrequest.md)                       | :heavy_check_mark:                                                                                                                                                             | The request object to use for the request.                                                                                                                                     |
| `options`                                                                                                                                                                      | RequestOptions                                                                                                                                                                 | :heavy_minus_sign:                                                                                                                                                             | Used to set various options for making HTTP requests.                                                                                                                          |
| `options.fetchOptions`                                                                                                                                                         | [RequestInit](https://developer.mozilla.org/en-US/docs/Web/API/Request/Request#options)                                                                                        | :heavy_minus_sign:                                                                                                                                                             | Options that are passed to the underlying HTTP request. This can be used to inject extra headers for examples. All `Request` options, except `method` and `body`, are allowed. |
| `options.retries`                                                                                                                                                              | [RetryConfig](../../lib/utils/retryconfig.md)                                                                                                                                  | :heavy_minus_sign:                                                                                                                                                             | Enables retrying HTTP requests under certain failure conditions.                                                                                                               |

### Response

**Promise\<[models.MetricOrderResponse](../../models/metricorderresponse.md)\>**

### Errors

| Error Type                 | Status Code                | Content Type               |
| -------------------------- | -------------------------- | -------------------------- |
| errors.HTTPValidationError | 422                        | application/json           |
| errors.DaiDefaultError     | 4XX, 5XX                   | \*/\*                      |