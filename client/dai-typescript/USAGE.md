<!-- Start SDK Example Usage [usage] -->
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