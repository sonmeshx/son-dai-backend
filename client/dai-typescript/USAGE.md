<!-- Start SDK Example Usage [usage] -->
```typescript
import { Dai } from "@meshxdata/dai";

const dai = new Dai({
  httpBearer: process.env["DAI_HTTP_BEARER"] ?? "",
});

async function run() {
  const result = await dai.users.getCurrentUserInfo();

  console.log(result);
}

run();

```
<!-- End SDK Example Usage [usage] -->