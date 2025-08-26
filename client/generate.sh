#!/bin/bash


curl -O http://127.0.0.1:8000/openapi.json
cd dai-typescript
speakeasy run --watch
npm publish