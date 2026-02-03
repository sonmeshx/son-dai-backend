# Setting Up Python Environment for TTYD Evaluations

## Prerequisites

- **Python 3.13+** (required by `pyproject.toml`)
- **uv** package manager (modern, fast Python package manager)

## Step 1: Install uv

If you don't have `uv` installed:

```bash
# Install uv (recommended method)
curl -LsSf https://astral.sh/uv/install.sh | sh

# Or using pip
pip install uv

# Or using homebrew (macOS)
brew install uv
```

Verify installation:
```bash
uv --version
```

## Step 2: Install Dependencies

From the `dai-backend` directory:

```bash
# Install all dependencies (recommended)
uv sync

# This will:
# - Create a virtual environment automatically
# - Install all dependencies from pyproject.toml
# - Install dev dependencies (ruff, flake8, autopep8)
```

**Alternative method** (if `uv sync` doesn't work):

```bash
# Create virtual environment manually
uv venv

# Activate it
source .venv/bin/activate  # Linux/macOS
# OR
.venv\Scripts\activate  # Windows

# Install dependencies
uv pip install -e .
```

## Step 3: Verify Installation

Check that pytest and required packages are installed:

```bash
# Using uv
uv run pytest --version

# Or if you activated the venv
pytest --version
```

## Step 4: Set Environment Variables

Set your OpenAI API key (see [ENV_SETUP.md](ENV_SETUP.md) for details):

```bash
export OPENAI_API_KEY="sk-your-key-here"
```

## Step 5: Run Tests

```bash
# Using uv (recommended - automatically uses the venv)
uv run pytest evals/ -v

# Or if you activated the venv manually
pytest evals/ -v
```

## Quick Setup Script

Here's a complete setup script:

```bash
#!/bin/bash
# setup-evals.sh

# Install uv if not present
if ! command -v uv &> /dev/null; then
    echo "Installing uv..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
fi

# Install dependencies
echo "Installing dependencies..."
uv sync

# Set API key (you'll need to replace this)
echo "Don't forget to set OPENAI_API_KEY:"
echo "export OPENAI_API_KEY='sk-your-key-here'"

# Run a test to verify
echo "Running a test to verify setup..."
uv run pytest evals/test_intent_classifier_live.py::TestTextToSqlIntent::test_simple_data_question -v
```

## Troubleshooting

### Error: "Python 3.13+ required"

**Solution:** Install Python 3.13 or later:
```bash
# Check your Python version
python3 --version

# If < 3.13, install Python 3.13+
# On macOS with homebrew:
brew install python@3.13

# On Ubuntu/Debian:
# You may need to use deadsnakes PPA or compile from source
```

### Error: "uv: command not found"

**Solution:** Install uv (see Step 1 above)

### Error: "Module not found" when running tests

**Solution:** Make sure dependencies are installed:
```bash
uv sync
```

### Error: "pytest-asyncio not found"

**Solution:** The project uses `pytest-asyncio` which should be installed automatically. If not:
```bash
uv pip install pytest-asyncio
```

### Error: "psycopg2 installation failed" or "pg_config not found"

**Solution:** `psycopg2` requires PostgreSQL development libraries. However, **you don't need it for evals** since evals use mock databases.

If you still want to install it (for running the full backend):

```bash
# Ubuntu/Debian
sudo apt-get install libpq-dev python3-dev

# macOS
brew install postgresql

# Then reinstall
uv sync
```

**Note for evals:** Even if `psycopg2` fails to install, evals will still work because they use `InMemorySession` (mock database) instead of real PostgreSQL connections.

### Using a Different Python Version

If you have multiple Python versions:

```bash
# Specify Python version for uv
uv sync --python 3.13

# Or create venv with specific version
uv venv --python 3.13
```

## Project Structure

The project uses:
- **`pyproject.toml`** - Dependency definitions (PEP 621 format)
- **`uv`** - Package manager (replaces pip/poetry)
- **Virtual environment** - Created automatically by `uv sync` in `.venv/`

## Dependencies for Evals

Key dependencies needed for evals (from `pyproject.toml`):
- `pytest>=7.4.3` - Testing framework
- `pytest-asyncio>=0.21.0` - Async test support
- `openai==1.61.1` - OpenAI API client
- `qdrant-client>=1.11.0` - Qdrant client (mocked in tests)
- `sqlglot[rs]>=27.10.0` - SQL parsing
- `sqlalchemy>=2.0.0` - Database ORM
- `sqlmodel>=0.0.24` - SQLModel (SQLAlchemy + Pydantic)

**Note:** `psycopg2` is also listed but **not needed for evals** - evals use mock databases (`InMemorySession`). If `psycopg2` installation fails, you can ignore it for running evals.

All dependencies are automatically installed with `uv sync`.

## Alternative: Using pip (Not Recommended)

If you must use pip instead of uv:

```bash
# Create virtual environment
python3.13 -m venv .venv
source .venv/bin/activate

# Install dependencies (requires converting pyproject.toml)
pip install -e .

# Note: This may not work perfectly due to:
# - Git dependencies (foundation SDK)
# - uv-specific features
```

**Recommendation:** Use `uv` as it's the project's standard and handles all dependencies correctly.

## Next Steps

1. ✅ Install uv
2. ✅ Run `uv sync`
3. ✅ Set `OPENAI_API_KEY`
4. ✅ Run tests: `uv run pytest evals/ -v`

See [ENV_SETUP.md](ENV_SETUP.md) for environment variable details.
