# UnifiedSemanticSearchApiV1SemanticSearchGetRequest

## Example Usage

```typescript
import { UnifiedSemanticSearchApiV1SemanticSearchGetRequest } from "@meshxdata/dai/models/operations";

let value: UnifiedSemanticSearchApiV1SemanticSearchGetRequest = {
  query: "<value>",
};
```

## Fields

| Field                                                     | Type                                                      | Required                                                  | Description                                               |
| --------------------------------------------------------- | --------------------------------------------------------- | --------------------------------------------------------- | --------------------------------------------------------- |
| `query`                                                   | *string*                                                  | :heavy_check_mark:                                        | Natural language search query                             |
| `entityType`                                              | *string*                                                  | :heavy_minus_sign:                                        | Optional filter by entity type (dashboard, tile, product) |