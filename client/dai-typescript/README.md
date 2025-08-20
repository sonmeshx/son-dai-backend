# @meshxdata/dai

Developer-friendly & type-safe Typescript SDK specifically catered to leverage *@meshxdata/dai* API.

<div align="left">
    <a href="https://www.speakeasy.com/?utm_source=@meshxdata/dai&utm_campaign=typescript"><img src="https://custom-icon-badges.demolab.com/badge/-Built%20By%20Speakeasy-212015?style=for-the-badge&logoColor=FBE331&logo=speakeasy&labelColor=545454" /></a>
    <a href="https://opensource.org/licenses/MIT">
        <img src="https://img.shields.io/badge/License-MIT-blue.svg" style="width: 100px; height: 28px;" />
    </a>
</div>


<br /><br />
> [!IMPORTANT]
> This SDK is not yet ready for production use. To complete setup please follow the steps outlined in your [workspace](https://app.speakeasy.com/org/meshx/foundation). Delete this section before > publishing to a package manager.

<!-- Start Summary [summary] -->
## Summary


<!-- End Summary [summary] -->

<!-- Start Table of Contents [toc] -->
## Table of Contents
<!-- $toc-max-depth=2 -->
* [@meshxdata/dai](#meshxdatadai)
  * [SDK Installation](#sdk-installation)
  * [Requirements](#requirements)
  * [SDK Example Usage](#sdk-example-usage)
  * [Authentication](#authentication)
  * [Available Resources and Operations](#available-resources-and-operations)
  * [Standalone functions](#standalone-functions)
  * [File uploads](#file-uploads)
  * [Retries](#retries)
  * [Error Handling](#error-handling)
  * [Custom HTTP Client](#custom-http-client)
  * [Debugging](#debugging)
* [Development](#development)
  * [Maturity](#maturity)
  * [Contributions](#contributions)

<!-- End Table of Contents [toc] -->

<!-- Start SDK Installation [installation] -->
## SDK Installation

> [!TIP]
> To finish publishing your SDK to npm and others you must [run your first generation action](https://www.speakeasy.com/docs/github-setup#step-by-step-guide).


The SDK can be installed with either [npm](https://www.npmjs.com/), [pnpm](https://pnpm.io/), [bun](https://bun.sh/) or [yarn](https://classic.yarnpkg.com/en/) package managers.

### NPM

```bash
npm add <UNSET>
```

### PNPM

```bash
pnpm add <UNSET>
```

### Bun

```bash
bun add <UNSET>
```

### Yarn

```bash
yarn add <UNSET> zod

# Note that Yarn does not install peer dependencies automatically. You will need
# to install zod as shown above.
```

> [!NOTE]
> This package is published with CommonJS and ES Modules (ESM) support.


### Model Context Protocol (MCP) Server

This SDK is also an installable MCP server where the various SDK methods are
exposed as tools that can be invoked by AI applications.

> Node.js v20 or greater is required to run the MCP server from npm.

<details>
<summary>Claude installation steps</summary>

Add the following server definition to your `claude_desktop_config.json` file:

```json
{
  "mcpServers": {
    "Dai": {
      "command": "npx",
      "args": [
        "-y", "--package", "@meshxdata/dai",
        "--",
        "mcp", "start",
        "--server-url", "...",
        "--http-bearer", "..."
      ]
    }
  }
}
```

</details>

<details>
<summary>Cursor installation steps</summary>

Create a `.cursor/mcp.json` file in your project root with the following content:

```json
{
  "mcpServers": {
    "Dai": {
      "command": "npx",
      "args": [
        "-y", "--package", "@meshxdata/dai",
        "--",
        "mcp", "start",
        "--server-url", "...",
        "--http-bearer", "..."
      ]
    }
  }
}
```

</details>

You can also run MCP servers as a standalone binary with no additional dependencies. You must pull these binaries from available Github releases:

```bash
curl -L -o mcp-server \
    https://github.com/{org}/{repo}/releases/download/{tag}/mcp-server-bun-darwin-arm64 && \
chmod +x mcp-server
```

If the repo is a private repo you must add your Github PAT to download a release `-H "Authorization: Bearer {GITHUB_PAT}"`.


```json
{
  "mcpServers": {
    "Todos": {
      "command": "./DOWNLOAD/PATH/mcp-server",
      "args": [
        "start"
      ]
    }
  }
}
```

For a full list of server arguments, run:

```sh
npx -y --package @meshxdata/dai -- mcp start --help
```
<!-- End SDK Installation [installation] -->

<!-- Start Requirements [requirements] -->
## Requirements

For supported JavaScript runtimes, please consult [RUNTIMES.md](RUNTIMES.md).
<!-- End Requirements [requirements] -->

<!-- Start SDK Example Usage [usage] -->
## SDK Example Usage

### Example

```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.readRootGet();

  console.log(result);
}

run();

```
<!-- End SDK Example Usage [usage] -->

<!-- Start Authentication [security] -->
## Authentication

### Per-Client Security Schemes

This SDK supports the following security scheme globally:

| Name         | Type | Scheme      | Environment Variable |
| ------------ | ---- | ----------- | -------------------- |
| `httpBearer` | http | HTTP Bearer | `DAI_HTTP_BEARER`    |

To authenticate with the API the `httpBearer` parameter must be set when initializing the SDK client instance. For example:
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.readRootGet();

  console.log(result);
}

run();

```
<!-- End Authentication [security] -->

<!-- Start Available Resources and Operations [operations] -->
## Available Resources and Operations

<details open>
<summary>Available methods</summary>

### [authentication](docs/sdks/authentication/README.md)

* [logoutAuthLogoutGet](docs/sdks/authentication/README.md#logoutauthlogoutget) - Logout
* [getUserOrganizationsAuthUserOrganizationsGet](docs/sdks/authentication/README.md#getuserorganizationsauthuserorganizationsget) - Get User Organizations

### [Dai SDK](docs/sdks/dai/README.md)

* [readRootGet](docs/sdks/dai/README.md#readrootget) - Read Root
* [healthCheckHealthGet](docs/sdks/dai/README.md#healthcheckhealthget) - Health Check

### [dashboards](docs/sdks/dashboards/README.md)

* [listDashboardsDashboardsGet](docs/sdks/dashboards/README.md#listdashboardsdashboardsget) - List Dashboards
* [createDashboardDashboardsPost](docs/sdks/dashboards/README.md#createdashboarddashboardspost) - Create Dashboard
* [getDashboardDashboardsDashboardIdGet](docs/sdks/dashboards/README.md#getdashboarddashboardsdashboardidget) - Get Dashboard
* [updateDashboardDashboardsDashboardIdPut](docs/sdks/dashboards/README.md#updatedashboarddashboardsdashboardidput) - Update Dashboard
* [deleteDashboardDashboardsDashboardIdDelete](docs/sdks/dashboards/README.md#deletedashboarddashboardsdashboardiddelete) - Delete Dashboard
* [getDashboardLandscapeDashboardsDashboardIdLandscapeGet](docs/sdks/dashboards/README.md#getdashboardlandscapedashboardsdashboardidlandscapeget) - Get Dashboard Landscape
* [pinDashboardDashboardsDashboardIdPinPost](docs/sdks/dashboards/README.md#pindashboarddashboardsdashboardidpinpost) - Pin Dashboard
* [unpinDashboardDashboardsDashboardIdPinDelete](docs/sdks/dashboards/README.md#unpindashboarddashboardsdashboardidpindelete) - Unpin Dashboard
* [getPinnedDashboardsDashboardsPinnedGet](docs/sdks/dashboards/README.md#getpinneddashboardsdashboardspinnedget) - Get Pinned Dashboards
* [shareDashboardDashboardsDashboardIdSharePost](docs/sdks/dashboards/README.md#sharedashboarddashboardsdashboardidsharepost) - Share Dashboard
* [revokeDashboardShareDashboardsDashboardIdShareDelete](docs/sdks/dashboards/README.md#revokedashboardsharedashboardsdashboardidsharedelete) - Revoke Dashboard Share
* [getSharedDashboardSharedDashboardsShareTokenGet](docs/sdks/dashboards/README.md#getshareddashboardshareddashboardssharetokenget) - Get Shared Dashboard
* [getDashboardImageDashboardsDashboardIdImageGet](docs/sdks/dashboards/README.md#getdashboardimagedashboardsdashboardidimageget) - Get Dashboard Image
* [uploadDashboardImageDashboardsDashboardIdImagePost](docs/sdks/dashboards/README.md#uploaddashboardimagedashboardsdashboardidimagepost) - Upload Dashboard Image
* [deleteDashboardImageDashboardsDashboardIdImageDelete](docs/sdks/dashboards/README.md#deletedashboardimagedashboardsdashboardidimagedelete) - Delete Dashboard Image
* [updateDashboardPreferencesDashboardsDashboardIdPreferencesPatch](docs/sdks/dashboards/README.md#updatedashboardpreferencesdashboardsdashboardidpreferencespatch) - Update Dashboard Preferences
* [updateDashboardOrderDashboardsOrderPut](docs/sdks/dashboards/README.md#updatedashboardorderdashboardsorderput) - Update Dashboard Order
* [getUserDashboardPreferencesUserDashboardPreferencesGet](docs/sdks/dashboards/README.md#getuserdashboardpreferencesuserdashboardpreferencesget) - Get User Dashboard Preferences
* [updateUserDashboardPreferencesUserDashboardPreferencesPut](docs/sdks/dashboards/README.md#updateuserdashboardpreferencesuserdashboardpreferencesput) - Update User Dashboard Preferences
* [populateAllDashboardsCacheDashboardsCachePopulatePost](docs/sdks/dashboards/README.md#populatealldashboardscachedashboardscachepopulatepost) - Populate All Dashboards Cache
* [clearAllCacheDashboardsCacheClearPost](docs/sdks/dashboards/README.md#clearallcachedashboardscacheclearpost) - Clear All Cache
* [clearExpiredCacheDashboardsCacheClearExpiredPost](docs/sdks/dashboards/README.md#clearexpiredcachedashboardscacheclearexpiredpost) - Clear Expired Cache
* [clearDashboardCacheDashboardsDashboardIdCacheClearPost](docs/sdks/dashboards/README.md#cleardashboardcachedashboardsdashboardidcacheclearpost) - Clear Dashboard Cache
* [listTilesTilesGet](docs/sdks/dashboards/README.md#listtilestilesget) - List Tiles
* [createTileTilesPost](docs/sdks/dashboards/README.md#createtiletilespost) - Create Tile
* [getTileTilesTileIdGet](docs/sdks/dashboards/README.md#gettiletilestileidget) - Get Tile
* [updateTileTilesTileIdPut](docs/sdks/dashboards/README.md#updatetiletilestileidput) - Update Tile
* [deleteTileTilesTileIdDelete](docs/sdks/dashboards/README.md#deletetiletilestileiddelete) - Delete Tile
* [getDerivedTileDataTilesTileIdDerivedDimensionValueGet](docs/sdks/dashboards/README.md#getderivedtiledatatilestileidderiveddimensionvalueget) - Get Derived Tile Data
* [populateDashboardDashboardsDashboardIdDataGet](docs/sdks/dashboards/README.md#populatedashboarddashboardsdashboardiddataget) - Populate Dashboard
* [getTileDimensionsTilesTileIdDimensionsGet](docs/sdks/dashboards/README.md#gettiledimensionstilestileiddimensionsget) - Get Tile Dimensions
* [getDerivedTilesTilesTileIdDerivedGet](docs/sdks/dashboards/README.md#getderivedtilestilestileidderivedget) - Get Derived Tiles
* [createDerivedTileTilesTileIdDerivedPost](docs/sdks/dashboards/README.md#createderivedtiletilestileidderivedpost) - Create Derived Tile
* [createDerivedTilesBulkTilesTileIdDerivedBulkPost](docs/sdks/dashboards/README.md#createderivedtilesbulktilestileidderivedbulkpost) - Create Derived Tiles Bulk
* [getReferenceTileExampleExamplesReferenceTileGet](docs/sdks/dashboards/README.md#getreferencetileexampleexamplesreferencetileget) - Get Reference Tile Example
* [getDashboardWithReferencesExampleExamplesDashboardWithReferencesGet](docs/sdks/dashboards/README.md#getdashboardwithreferencesexampleexamplesdashboardwithreferencesget) - Get Dashboard With References Example
* [getUserDashboardInfoUserInfoGet](docs/sdks/dashboards/README.md#getuserdashboardinfouserinfoget) - Get User Dashboard Info
* [getSingleTilePopulatedDataTilesTileIdDataGet](docs/sdks/dashboards/README.md#getsingletilepopulateddatatilestileiddataget) - Get Single Tile Populated Data
* [getTileChartDataEndpointTilesTileIdChartDataGet](docs/sdks/dashboards/README.md#gettilechartdataendpointtilestileidchartdataget) - Get Tile Chart Data Endpoint
* [searchDashboardsSearchDashboardsGet](docs/sdks/dashboards/README.md#searchdashboardssearchdashboardsget) - Search Dashboards
* [searchTilesSearchTilesGet](docs/sdks/dashboards/README.md#searchtilessearchtilesget) - Search Tiles
* [searchDataProductsSearchProductsGet](docs/sdks/dashboards/README.md#searchdataproductssearchproductsget) - Search Data Products

### [feedback](docs/sdks/feedback/README.md)

* [getFeedbackFeedbackGet](docs/sdks/feedback/README.md#getfeedbackfeedbackget) - Get Feedback
* [submitFeedbackFeedbackPost](docs/sdks/feedback/README.md#submitfeedbackfeedbackpost) - Submit Feedback
* [getScreenshotFeedbackScreenshotsFilenameGet](docs/sdks/feedback/README.md#getscreenshotfeedbackscreenshotsfilenameget) - Get Screenshot

### [llm](docs/sdks/llm/README.md)

* [converseWithLlmLlmConversationPost](docs/sdks/llm/README.md#conversewithllmllmconversationpost) - Converse With Llm
* [getConversationsLlmConversationsGet](docs/sdks/llm/README.md#getconversationsllmconversationsget) - Get Conversations
* [getConversationLlmConversationConversationIdGet](docs/sdks/llm/README.md#getconversationllmconversationconversationidget) - Get Conversation
* [generateSqlLlmGenerateSqlPost](docs/sdks/llm/README.md#generatesqlllmgeneratesqlpost) - Generate Sql

### [mcpText2sql](docs/sdks/mcptext2sql/README.md)

* [generateSqlWithMcpMcpText2sqlPost](docs/sdks/mcptext2sql/README.md#generatesqlwithmcpmcptext2sqlpost) - Generate Sql With Mcp
* [cleanupUserContextMcpCleanupPost](docs/sdks/mcptext2sql/README.md#cleanupusercontextmcpcleanuppost) - Cleanup User Context

### [semanticSearch](docs/sdks/semanticsearch/README.md)

* [unifiedSemanticSearchApiV1SemanticSearchGet](docs/sdks/semanticsearch/README.md#unifiedsemanticsearchapiv1semanticsearchget) - Unified Semantic Search

### [text2sql](docs/sdks/text2sql/README.md)

* [generateSqlApiText2sqlPost](docs/sdks/text2sql/README.md#generatesqlapitext2sqlpost) - Generate Sql Api
* [addFeedbackTest2sqlFeedbackPost](docs/sdks/text2sql/README.md#addfeedbacktest2sqlfeedbackpost) - Add Feedback
* [getUserConversationsConversationsGet](docs/sdks/text2sql/README.md#getuserconversationsconversationsget) - Get User Conversations
* [getConversationMessagesConversationsConversationIdMessagesGet](docs/sdks/text2sql/README.md#getconversationmessagesconversationsconversationidmessagesget) - Get Conversation Messages
* [updateConversationConversationsConversationIdUpdatePost](docs/sdks/text2sql/README.md#updateconversationconversationsconversationidupdatepost) - Update Conversation
* [archiveConversationConversationsConversationIdArchivePost](docs/sdks/text2sql/README.md#archiveconversationconversationsconversationidarchivepost) - Archive Conversation
* [getUserStatisticsStatsGet](docs/sdks/text2sql/README.md#getuserstatisticsstatsget) - Get User Statistics
* [getSampleQueriesSampleQueriesGet](docs/sdks/text2sql/README.md#getsamplequeriessamplequeriesget) - Get Sample Queries
* [resetChatResetChatPost](docs/sdks/text2sql/README.md#resetchatresetchatpost) - Reset Chat
* [getCapabilitiesCapabilitiesGet](docs/sdks/text2sql/README.md#getcapabilitiescapabilitiesget) - Get Capabilities
* [clearCacheClearCachePost](docs/sdks/text2sql/README.md#clearcacheclearcachepost) - Clear Cache
* [getCacheStatsCacheStatsGet](docs/sdks/text2sql/README.md#getcachestatscachestatsget) - Get Cache Stats
* [executeSqlApiExecuteSqlPost](docs/sdks/text2sql/README.md#executesqlapiexecutesqlpost) - Execute Sql Api
* [cleanupUserCleanupPost](docs/sdks/text2sql/README.md#cleanupusercleanuppost) - Cleanup User

</details>
<!-- End Available Resources and Operations [operations] -->

<!-- Start Standalone functions [standalone-funcs] -->
## Standalone functions

All the methods listed above are available as standalone functions. These
functions are ideal for use in applications running in the browser, serverless
runtimes or other environments where application bundle size is a primary
concern. When using a bundler to build your application, all unused
functionality will be either excluded from the final bundle or tree-shaken away.

To read more about standalone functions, check [FUNCTIONS.md](./FUNCTIONS.md).

<details>

<summary>Available standalone functions</summary>

- [`authenticationGetUserOrganizationsAuthUserOrganizationsGet`](docs/sdks/authentication/README.md#getuserorganizationsauthuserorganizationsget) - Get User Organizations
- [`authenticationLogoutAuthLogoutGet`](docs/sdks/authentication/README.md#logoutauthlogoutget) - Logout
- [`dashboardsClearAllCacheDashboardsCacheClearPost`](docs/sdks/dashboards/README.md#clearallcachedashboardscacheclearpost) - Clear All Cache
- [`dashboardsClearDashboardCacheDashboardsDashboardIdCacheClearPost`](docs/sdks/dashboards/README.md#cleardashboardcachedashboardsdashboardidcacheclearpost) - Clear Dashboard Cache
- [`dashboardsClearExpiredCacheDashboardsCacheClearExpiredPost`](docs/sdks/dashboards/README.md#clearexpiredcachedashboardscacheclearexpiredpost) - Clear Expired Cache
- [`dashboardsCreateDashboardDashboardsPost`](docs/sdks/dashboards/README.md#createdashboarddashboardspost) - Create Dashboard
- [`dashboardsCreateDerivedTilesBulkTilesTileIdDerivedBulkPost`](docs/sdks/dashboards/README.md#createderivedtilesbulktilestileidderivedbulkpost) - Create Derived Tiles Bulk
- [`dashboardsCreateDerivedTileTilesTileIdDerivedPost`](docs/sdks/dashboards/README.md#createderivedtiletilestileidderivedpost) - Create Derived Tile
- [`dashboardsCreateTileTilesPost`](docs/sdks/dashboards/README.md#createtiletilespost) - Create Tile
- [`dashboardsDeleteDashboardDashboardsDashboardIdDelete`](docs/sdks/dashboards/README.md#deletedashboarddashboardsdashboardiddelete) - Delete Dashboard
- [`dashboardsDeleteDashboardImageDashboardsDashboardIdImageDelete`](docs/sdks/dashboards/README.md#deletedashboardimagedashboardsdashboardidimagedelete) - Delete Dashboard Image
- [`dashboardsDeleteTileTilesTileIdDelete`](docs/sdks/dashboards/README.md#deletetiletilestileiddelete) - Delete Tile
- [`dashboardsGetDashboardDashboardsDashboardIdGet`](docs/sdks/dashboards/README.md#getdashboarddashboardsdashboardidget) - Get Dashboard
- [`dashboardsGetDashboardImageDashboardsDashboardIdImageGet`](docs/sdks/dashboards/README.md#getdashboardimagedashboardsdashboardidimageget) - Get Dashboard Image
- [`dashboardsGetDashboardLandscapeDashboardsDashboardIdLandscapeGet`](docs/sdks/dashboards/README.md#getdashboardlandscapedashboardsdashboardidlandscapeget) - Get Dashboard Landscape
- [`dashboardsGetDashboardWithReferencesExampleExamplesDashboardWithReferencesGet`](docs/sdks/dashboards/README.md#getdashboardwithreferencesexampleexamplesdashboardwithreferencesget) - Get Dashboard With References Example
- [`dashboardsGetDerivedTileDataTilesTileIdDerivedDimensionValueGet`](docs/sdks/dashboards/README.md#getderivedtiledatatilestileidderiveddimensionvalueget) - Get Derived Tile Data
- [`dashboardsGetDerivedTilesTilesTileIdDerivedGet`](docs/sdks/dashboards/README.md#getderivedtilestilestileidderivedget) - Get Derived Tiles
- [`dashboardsGetPinnedDashboardsDashboardsPinnedGet`](docs/sdks/dashboards/README.md#getpinneddashboardsdashboardspinnedget) - Get Pinned Dashboards
- [`dashboardsGetReferenceTileExampleExamplesReferenceTileGet`](docs/sdks/dashboards/README.md#getreferencetileexampleexamplesreferencetileget) - Get Reference Tile Example
- [`dashboardsGetSharedDashboardSharedDashboardsShareTokenGet`](docs/sdks/dashboards/README.md#getshareddashboardshareddashboardssharetokenget) - Get Shared Dashboard
- [`dashboardsGetSingleTilePopulatedDataTilesTileIdDataGet`](docs/sdks/dashboards/README.md#getsingletilepopulateddatatilestileiddataget) - Get Single Tile Populated Data
- [`dashboardsGetTileChartDataEndpointTilesTileIdChartDataGet`](docs/sdks/dashboards/README.md#gettilechartdataendpointtilestileidchartdataget) - Get Tile Chart Data Endpoint
- [`dashboardsGetTileDimensionsTilesTileIdDimensionsGet`](docs/sdks/dashboards/README.md#gettiledimensionstilestileiddimensionsget) - Get Tile Dimensions
- [`dashboardsGetTileTilesTileIdGet`](docs/sdks/dashboards/README.md#gettiletilestileidget) - Get Tile
- [`dashboardsGetUserDashboardInfoUserInfoGet`](docs/sdks/dashboards/README.md#getuserdashboardinfouserinfoget) - Get User Dashboard Info
- [`dashboardsGetUserDashboardPreferencesUserDashboardPreferencesGet`](docs/sdks/dashboards/README.md#getuserdashboardpreferencesuserdashboardpreferencesget) - Get User Dashboard Preferences
- [`dashboardsListDashboardsDashboardsGet`](docs/sdks/dashboards/README.md#listdashboardsdashboardsget) - List Dashboards
- [`dashboardsListTilesTilesGet`](docs/sdks/dashboards/README.md#listtilestilesget) - List Tiles
- [`dashboardsPinDashboardDashboardsDashboardIdPinPost`](docs/sdks/dashboards/README.md#pindashboarddashboardsdashboardidpinpost) - Pin Dashboard
- [`dashboardsPopulateAllDashboardsCacheDashboardsCachePopulatePost`](docs/sdks/dashboards/README.md#populatealldashboardscachedashboardscachepopulatepost) - Populate All Dashboards Cache
- [`dashboardsPopulateDashboardDashboardsDashboardIdDataGet`](docs/sdks/dashboards/README.md#populatedashboarddashboardsdashboardiddataget) - Populate Dashboard
- [`dashboardsRevokeDashboardShareDashboardsDashboardIdShareDelete`](docs/sdks/dashboards/README.md#revokedashboardsharedashboardsdashboardidsharedelete) - Revoke Dashboard Share
- [`dashboardsSearchDashboardsSearchDashboardsGet`](docs/sdks/dashboards/README.md#searchdashboardssearchdashboardsget) - Search Dashboards
- [`dashboardsSearchDataProductsSearchProductsGet`](docs/sdks/dashboards/README.md#searchdataproductssearchproductsget) - Search Data Products
- [`dashboardsSearchTilesSearchTilesGet`](docs/sdks/dashboards/README.md#searchtilessearchtilesget) - Search Tiles
- [`dashboardsShareDashboardDashboardsDashboardIdSharePost`](docs/sdks/dashboards/README.md#sharedashboarddashboardsdashboardidsharepost) - Share Dashboard
- [`dashboardsUnpinDashboardDashboardsDashboardIdPinDelete`](docs/sdks/dashboards/README.md#unpindashboarddashboardsdashboardidpindelete) - Unpin Dashboard
- [`dashboardsUpdateDashboardDashboardsDashboardIdPut`](docs/sdks/dashboards/README.md#updatedashboarddashboardsdashboardidput) - Update Dashboard
- [`dashboardsUpdateDashboardOrderDashboardsOrderPut`](docs/sdks/dashboards/README.md#updatedashboardorderdashboardsorderput) - Update Dashboard Order
- [`dashboardsUpdateDashboardPreferencesDashboardsDashboardIdPreferencesPatch`](docs/sdks/dashboards/README.md#updatedashboardpreferencesdashboardsdashboardidpreferencespatch) - Update Dashboard Preferences
- [`dashboardsUpdateTileTilesTileIdPut`](docs/sdks/dashboards/README.md#updatetiletilestileidput) - Update Tile
- [`dashboardsUpdateUserDashboardPreferencesUserDashboardPreferencesPut`](docs/sdks/dashboards/README.md#updateuserdashboardpreferencesuserdashboardpreferencesput) - Update User Dashboard Preferences
- [`dashboardsUploadDashboardImageDashboardsDashboardIdImagePost`](docs/sdks/dashboards/README.md#uploaddashboardimagedashboardsdashboardidimagepost) - Upload Dashboard Image
- [`feedbackGetFeedbackFeedbackGet`](docs/sdks/feedback/README.md#getfeedbackfeedbackget) - Get Feedback
- [`feedbackGetScreenshotFeedbackScreenshotsFilenameGet`](docs/sdks/feedback/README.md#getscreenshotfeedbackscreenshotsfilenameget) - Get Screenshot
- [`feedbackSubmitFeedbackFeedbackPost`](docs/sdks/feedback/README.md#submitfeedbackfeedbackpost) - Submit Feedback
- [`healthCheckHealthGet`](docs/sdks/dai/README.md#healthcheckhealthget) - Health Check
- [`llmConverseWithLlmLlmConversationPost`](docs/sdks/llm/README.md#conversewithllmllmconversationpost) - Converse With Llm
- [`llmGenerateSqlLlmGenerateSqlPost`](docs/sdks/llm/README.md#generatesqlllmgeneratesqlpost) - Generate Sql
- [`llmGetConversationLlmConversationConversationIdGet`](docs/sdks/llm/README.md#getconversationllmconversationconversationidget) - Get Conversation
- [`llmGetConversationsLlmConversationsGet`](docs/sdks/llm/README.md#getconversationsllmconversationsget) - Get Conversations
- [`mcpText2sqlCleanupUserContextMcpCleanupPost`](docs/sdks/mcptext2sql/README.md#cleanupusercontextmcpcleanuppost) - Cleanup User Context
- [`mcpText2sqlGenerateSqlWithMcpMcpText2sqlPost`](docs/sdks/mcptext2sql/README.md#generatesqlwithmcpmcptext2sqlpost) - Generate Sql With Mcp
- [`readRootGet`](docs/sdks/dai/README.md#readrootget) - Read Root
- [`semanticSearchUnifiedSemanticSearchApiV1SemanticSearchGet`](docs/sdks/semanticsearch/README.md#unifiedsemanticsearchapiv1semanticsearchget) - Unified Semantic Search
- [`text2sqlAddFeedbackTest2sqlFeedbackPost`](docs/sdks/text2sql/README.md#addfeedbacktest2sqlfeedbackpost) - Add Feedback
- [`text2sqlArchiveConversationConversationsConversationIdArchivePost`](docs/sdks/text2sql/README.md#archiveconversationconversationsconversationidarchivepost) - Archive Conversation
- [`text2sqlCleanupUserCleanupPost`](docs/sdks/text2sql/README.md#cleanupusercleanuppost) - Cleanup User
- [`text2sqlClearCacheClearCachePost`](docs/sdks/text2sql/README.md#clearcacheclearcachepost) - Clear Cache
- [`text2sqlExecuteSqlApiExecuteSqlPost`](docs/sdks/text2sql/README.md#executesqlapiexecutesqlpost) - Execute Sql Api
- [`text2sqlGenerateSqlApiText2sqlPost`](docs/sdks/text2sql/README.md#generatesqlapitext2sqlpost) - Generate Sql Api
- [`text2sqlGetCacheStatsCacheStatsGet`](docs/sdks/text2sql/README.md#getcachestatscachestatsget) - Get Cache Stats
- [`text2sqlGetCapabilitiesCapabilitiesGet`](docs/sdks/text2sql/README.md#getcapabilitiescapabilitiesget) - Get Capabilities
- [`text2sqlGetConversationMessagesConversationsConversationIdMessagesGet`](docs/sdks/text2sql/README.md#getconversationmessagesconversationsconversationidmessagesget) - Get Conversation Messages
- [`text2sqlGetSampleQueriesSampleQueriesGet`](docs/sdks/text2sql/README.md#getsamplequeriessamplequeriesget) - Get Sample Queries
- [`text2sqlGetUserConversationsConversationsGet`](docs/sdks/text2sql/README.md#getuserconversationsconversationsget) - Get User Conversations
- [`text2sqlGetUserStatisticsStatsGet`](docs/sdks/text2sql/README.md#getuserstatisticsstatsget) - Get User Statistics
- [`text2sqlResetChatResetChatPost`](docs/sdks/text2sql/README.md#resetchatresetchatpost) - Reset Chat
- [`text2sqlUpdateConversationConversationsConversationIdUpdatePost`](docs/sdks/text2sql/README.md#updateconversationconversationsconversationidupdatepost) - Update Conversation

</details>
<!-- End Standalone functions [standalone-funcs] -->

<!-- Start File uploads [file-upload] -->
## File uploads

Certain SDK methods accept files as part of a multi-part request. It is possible and typically recommended to upload files as a stream rather than reading the entire contents into memory. This avoids excessive memory consumption and potentially crashing with out-of-memory errors when working with very large files. The following example demonstrates how to attach a file stream to a request.

> [!TIP]
>
> Depending on your JavaScript runtime, there are convenient utilities that return a handle to a file without reading the entire contents into memory:
>
> - **Node.js v20+:** Since v20, Node.js comes with a native `openAsBlob` function in [`node:fs`](https://nodejs.org/docs/latest-v20.x/api/fs.html#fsopenasblobpath-options).
> - **Bun:** The native [`Bun.file`](https://bun.sh/docs/api/file-io#reading-files-bun-file) function produces a file handle that can be used for streaming file uploads.
> - **Browsers:** All supported browsers return an instance to a [`File`](https://developer.mozilla.org/en-US/docs/Web/API/File) when reading the value from an `<input type="file">` element.
> - **Node.js v18:** A file stream can be created using the `fileFrom` helper from [`fetch-blob/from.js`](https://www.npmjs.com/package/fetch-blob).

```typescript
import { Dai } from "@meshxdata/dai";
import { openAsBlob } from "node:fs";

const dai = new Dai({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.dashboards
    .uploadDashboardImageDashboardsDashboardIdImagePost({
      dashboardId: "<id>",
      bodyUploadDashboardImageDashboardsDashboardIdImagePost: {
        image: await openAsBlob("example.file"),
      },
    });

  console.log(result);
}

run();

```
<!-- End File uploads [file-upload] -->

<!-- Start Retries [retries] -->
## Retries

Some of the endpoints in this SDK support retries.  If you use the SDK without any configuration, it will fall back to the default retry strategy provided by the API.  However, the default retry strategy can be overridden on a per-operation basis, or across the entire SDK.

To change the default retry strategy for a single API call, simply provide a retryConfig object to the call:
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.readRootGet({
    retries: {
      strategy: "backoff",
      backoff: {
        initialInterval: 1,
        maxInterval: 50,
        exponent: 1.1,
        maxElapsedTime: 100,
      },
      retryConnectionErrors: false,
    },
  });

  console.log(result);
}

run();

```

If you'd like to override the default retry strategy for all operations that support retries, you can provide a retryConfig at SDK initialization:
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  serverURL: "https://api.example.com",
  retryConfig: {
    strategy: "backoff",
    backoff: {
      initialInterval: 1,
      maxInterval: 50,
      exponent: 1.1,
      maxElapsedTime: 100,
    },
    retryConnectionErrors: false,
  },
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.readRootGet();

  console.log(result);
}

run();

```
<!-- End Retries [retries] -->

<!-- Start Error Handling [errors] -->
## Error Handling

[`DaiError`](./src/models/errors/daierror.ts) is the base class for all HTTP error responses. It has the following properties:

| Property            | Type       | Description                                                                             |
| ------------------- | ---------- | --------------------------------------------------------------------------------------- |
| `error.message`     | `string`   | Error message                                                                           |
| `error.statusCode`  | `number`   | HTTP response status code eg `404`                                                      |
| `error.headers`     | `Headers`  | HTTP response headers                                                                   |
| `error.body`        | `string`   | HTTP body. Can be empty string if no body is returned.                                  |
| `error.rawResponse` | `Response` | Raw HTTP response                                                                       |
| `error.data$`       |            | Optional. Some errors may contain structured data. [See Error Classes](#error-classes). |

### Example
```typescript
import { Dai } from "@meshxdata/dai";
import * as errors from "@meshxdata/dai/models/errors";

const dai = new Dai({
  serverURL: "https://api.example.com",
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  try {
    const result = await dai.dashboards.listDashboardsDashboardsGet({});

    console.log(result);
  } catch (error) {
    // The base class for HTTP error responses
    if (error instanceof errors.DaiError) {
      console.log(error.message);
      console.log(error.statusCode);
      console.log(error.body);
      console.log(error.headers);

      // Depending on the method different errors may be thrown
      if (error instanceof errors.HTTPValidationError) {
        console.log(error.data$.detail); // ValidationError[]
      }
    }
  }
}

run();

```

### Error Classes
**Primary error:**
* [`DaiError`](./src/models/errors/daierror.ts): The base class for HTTP error responses.

<details><summary>Less common errors (7)</summary>

<br />

**Network errors:**
* [`ConnectionError`](./src/models/errors/httpclienterrors.ts): HTTP client was unable to make a request to a server.
* [`RequestTimeoutError`](./src/models/errors/httpclienterrors.ts): HTTP request timed out due to an AbortSignal signal.
* [`RequestAbortedError`](./src/models/errors/httpclienterrors.ts): HTTP request was aborted by the client.
* [`InvalidRequestError`](./src/models/errors/httpclienterrors.ts): Any input used to create a request is invalid.
* [`UnexpectedClientError`](./src/models/errors/httpclienterrors.ts): Unrecognised or unexpected error.


**Inherit from [`DaiError`](./src/models/errors/daierror.ts)**:
* [`HTTPValidationError`](./src/models/errors/httpvalidationerror.ts): Validation Error. Status code `422`. Applicable to 53 of 70 methods.*
* [`ResponseValidationError`](./src/models/errors/responsevalidationerror.ts): Type mismatch between the data returned from the server and the structure expected by the SDK. See `error.rawValue` for the raw value and `error.pretty()` for a nicely formatted multi-line string.

</details>

\* Check [the method documentation](#available-resources-and-operations) to see if the error is applicable.
<!-- End Error Handling [errors] -->

<!-- Start Custom HTTP Client [http-client] -->
## Custom HTTP Client

The TypeScript SDK makes API calls using an `HTTPClient` that wraps the native
[Fetch API](https://developer.mozilla.org/en-US/docs/Web/API/Fetch_API). This
client is a thin wrapper around `fetch` and provides the ability to attach hooks
around the request lifecycle that can be used to modify the request or handle
errors and response.

The `HTTPClient` constructor takes an optional `fetcher` argument that can be
used to integrate a third-party HTTP client or when writing tests to mock out
the HTTP client and feed in fixtures.

The following example shows how to use the `"beforeRequest"` hook to to add a
custom header and a timeout to requests and how to use the `"requestError"` hook
to log errors:

```typescript
import { Dai } from "@meshxdata/dai";
import { HTTPClient } from "@meshxdata/dai/lib/http";

const httpClient = new HTTPClient({
  // fetcher takes a function that has the same signature as native `fetch`.
  fetcher: (request) => {
    return fetch(request);
  }
});

httpClient.addHook("beforeRequest", (request) => {
  const nextRequest = new Request(request, {
    signal: request.signal || AbortSignal.timeout(5000)
  });

  nextRequest.headers.set("x-custom-header", "custom value");

  return nextRequest;
});

httpClient.addHook("requestError", (error, request) => {
  console.group("Request Error");
  console.log("Reason:", `${error}`);
  console.log("Endpoint:", `${request.method} ${request.url}`);
  console.groupEnd();
});

const sdk = new Dai({ httpClient });
```
<!-- End Custom HTTP Client [http-client] -->

<!-- Start Debugging [debug] -->
## Debugging

You can setup your SDK to emit debug logs for SDK requests and responses.

You can pass a logger that matches `console`'s interface as an SDK option.

> [!WARNING]
> Beware that debug logging will reveal secrets, like API tokens in headers, in log messages printed to a console or files. It's recommended to use this feature only during local development and not in production.

```typescript
import { Dai } from "@meshxdata/dai";

const sdk = new Dai({ debugLogger: console });
```

You can also enable a default debug logger by setting an environment variable `DAI_DEBUG` to true.
<!-- End Debugging [debug] -->

<!-- Placeholder for Future Speakeasy SDK Sections -->

# Development

## Maturity

This SDK is in beta, and there may be breaking changes between versions without a major version update. Therefore, we recommend pinning usage
to a specific package version. This way, you can install the same version each time without breaking changes unless you are intentionally
looking for the latest version.

## Contributions

While we value open-source contributions to this SDK, this library is generated programmatically. Any manual changes added to internal files will be overwritten on the next generation. 
We look forward to hearing your feedback. Feel free to open a PR or an issue with a proof of concept and we'll do our best to include it in a future release. 

### SDK Created by [Speakeasy](https://www.speakeasy.com/?utm_source=@meshxdata/dai&utm_campaign=typescript)
