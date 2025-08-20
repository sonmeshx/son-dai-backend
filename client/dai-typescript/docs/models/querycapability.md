# QueryCapability

Capability information for the UI about what can be queried

## Example Usage

```typescript
import { QueryCapability } from "@meshxdata/dai/models";

let value: QueryCapability = {
  dataDomains: [
    "<value 1>",
    "<value 2>",
    "<value 3>",
  ],
  supportedQueryTypes: [
    "<value 1>",
  ],
  timeRanges: [
    "<value 1>",
  ],
  exampleEntities: [
    "<value 1>",
    "<value 2>",
  ],
};
```

## Fields

| Field                 | Type                  | Required              | Description           |
| --------------------- | --------------------- | --------------------- | --------------------- |
| `dataDomains`         | *string*[]            | :heavy_check_mark:    | N/A                   |
| `supportedQueryTypes` | *string*[]            | :heavy_check_mark:    | N/A                   |
| `timeRanges`          | *string*[]            | :heavy_check_mark:    | N/A                   |
| `exampleEntities`     | *string*[]            | :heavy_check_mark:    | N/A                   |