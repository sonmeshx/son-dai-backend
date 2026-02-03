# Environment Variables for TTYD Evaluations

## Required Variables

### Backend Configuration (Required for Test Collection)

The tests require some backend configuration variables to be set (even though they use mocks). These are automatically set in `conftest.py`, but if you see validation errors, you may need to set them:

```bash
# These are set automatically in conftest.py, but you can override if needed
export MX_AUTH0_DOMAIN="test.auth0.com"
export MX_AUTH0_CLIENT_ID="test-client-id"
export MX_AUTH0_AUDIENCE="test-audience"
export MX_AUTH0_ISSUER="https://test.auth0.com/"
export MX_ENV="test"
export MX_RELEASE_TAG="test"
```

**Note:** These are dummy values for test collection only. The actual backend services are mocked.

### OpenAI API Key (Required)

You need **at least one** of these:

```bash
# Option 1: Standard OpenAI API key
export OPENAI_API_KEY="sk-..."

# Option 2: MeshX-prefixed OpenAI API key
export MX_OPENAI_API_KEY="sk-..."
```

**Note:** The tests will skip if neither is set.

## Optional: Azure OpenAI Configuration

If you're using Azure OpenAI instead of direct OpenAI API, set these:

```bash
# Azure OpenAI endpoint
export MX_AZURE_OPENAI_ENDPOINT="https://your-resource.openai.azure.com"

# Azure OpenAI API key (can use OPENAI_API_KEY or MX_OPENAI_API_KEY instead)
export MX_AZURE_OPENAI_API_KEY="your-azure-key"

# Azure OpenAI API version (optional, defaults to "2024-02-15-preview")
export MX_AZURE_OPENAI_API_VERSION="2024-02-15-preview"

# Azure OpenAI deployment name (optional, uses model name from config if not set)
export MX_AZURE_OPENAI_DEPLOYMENT_NAME="gpt-4"
```

## Not Required (Mocked Services)

The evaluation tests use **mocks** for these services, so you don't need to configure them:

- ❌ **Database** - Uses `InMemorySession` (no PostgreSQL needed)
- ❌ **NATS** - Uses `MockNATSService` (no NATS server needed)
- ❌ **Qdrant** - Uses `MockQdrantClient` (no Qdrant server needed)
- ❌ **Foundation** - Not used in tests

## Quick Setup

### Minimal Setup (OpenAI Direct)

```bash
export OPENAI_API_KEY="sk-your-key-here"
pytest evals/ -v
```

### Azure OpenAI Setup

```bash
export MX_OPENAI_API_KEY="your-azure-key"
export MX_AZURE_OPENAI_ENDPOINT="https://your-resource.openai.azure.com"
export MX_AZURE_OPENAI_DEPLOYMENT_NAME="gpt-4"
pytest evals/ -v
```

## Verification

To verify your setup, run a simple test:

```bash
# Check if API key is set
echo $OPENAI_API_KEY  # or $MX_OPENAI_API_KEY

# Run a single test to verify
pytest evals/test_intent_classifier_live.py::TestTextToSqlIntent::test_simple_data_question -v
```

## Cost Estimation

Each test makes real API calls:
- **Intent Classification**: ~$0.001-0.01 per test
- **Schema Retrieval**: ~$0.0001-0.001 per test (embeddings)
- **SQL Generation**: ~$0.01-0.05 per test
- **Full Suite**: ~$8-12 per complete run

## Troubleshooting

### Error: "OPENAI_API_KEY or MX_OPENAI_API_KEY not set"

**Solution:** Set one of the API key environment variables:
```bash
export OPENAI_API_KEY="sk-..."
```

### Error: "OPENAI_API_KEY or MX_OPENAI_API_KEY must be set for eval tests"

**Solution:** The API key wasn't found. Check:
1. Variable is exported (not just set in current shell)
2. Variable name is correct (OPENAI_API_KEY or MX_OPENAI_API_KEY)
3. No typos in the variable name

### Azure OpenAI Errors

If using Azure OpenAI and getting errors:
1. Verify `MX_AZURE_OPENAI_ENDPOINT` is set correctly
2. Verify API key has access to the deployment
3. Check `MX_AZURE_OPENAI_DEPLOYMENT_NAME` matches your deployment
4. Verify `MX_AZURE_OPENAI_API_VERSION` is correct for your deployment

## Example .env File

Create a `.env` file in the `dai-backend` directory:

```bash
# .env file for evals
OPENAI_API_KEY=sk-your-key-here

# Or for Azure:
# MX_OPENAI_API_KEY=your-azure-key
# MX_AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com
# MX_AZURE_OPENAI_DEPLOYMENT_NAME=gpt-4
```

Then load it:
```bash
export $(cat .env | xargs)
pytest evals/ -v
```
