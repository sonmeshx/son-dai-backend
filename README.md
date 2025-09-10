# DAI Backend

### Run Locally

```bash
docker-compose up -d
uv run uvicorn src.main:app --reload
cd nats consumer && uv run start.py
```

A microservice for handling data operations and user feedback.

## Documentation

- [Dashboard-Tile Many-to-Many Relationship](docs/dashboard_tile_relationship.md) - Detailed explanation of the dashboard and tile relationship architecture
- [Architecture](docs/architecture.md) - System architecture overview
- [Schema](docs/schema.md) - Database schema documentation
- [User Routes](docs/user_routes.md) - User management API documentation

## Local Development Setup

### Prerequisites
- Python 3.13+ environment with uv package installed
- PostgreSQL
- Trino (for data queries)
- Ollama (for LLM functionality)

### Environment Variables
Copy `.env.local` to `.env` and update values as needed:

```bash
cp .env.local .env
```

### Installation

1. Install dependencies:
```bash
uv sync
```

2. Start the development server:

**Option 1: From the src directory (recommended)**
```bash
cd src
uv run uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

**Option 2: From the root directory**
```bash
uv run uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
```

**Option 3: Using the development script**
```bash
./dev.sh start dev        # From src directory
./dev.sh start dev-root   # From root directory
./dev.sh start docker     # Using Docker
```

### Development Commands

The project includes a convenient development script (`dev.sh`) and Makefile with useful commands:

```bash
# Using the development script
./dev.sh start dev        # Start in development mode
./dev.sh start docker     # Start with Docker
./dev.sh stop docker      # Stop Docker containers
./dev.sh install          # Install dependencies
./dev.sh build            # Build Docker image
./dev.sh logs             # Show Docker logs

# Using Make
make dev                   # Start in development mode (from src)
make dev-root             # Start in development mode (from root)
make docker-up            # Start Docker services
make docker-down          # Stop Docker services
make install-deps         # Install dependencies
```

### Docker Development

To run the entire stack with Docker:

```bash
# Build and start all services
docker-compose up -d

# View logs
docker-compose logs -f app

# Stop services
docker-compose down
```

The Docker setup includes:
- **app**: FastAPI backend service
- **mongo**: MongoDB database
- **postgres**: PostgreSQL database  
- **nats**: NATS messaging system

## Security Model

### Authentication
The service uses JWT-based authentication with the following features:

1. **Token Validation**
   - All API endpoints (except public ones) require a valid JWT token
   - Tokens are validated using the `TokenIntrospector` class
   - Token validation checks:
     - Signature verification using HS256 algorithm
     - Token expiration
     - Valid issuer ("fndtn")

2. **User Context**
   - Each request includes user information from the JWT token
   - User data includes:
     - User ID (sub)
     - Organization membership
     - Token expiration

### Authorization

1. **Organization-Based Access Control**
   - Users are associated with organizations through the PostgreSQL database
   - Data access is restricted to the user's organizations
   - Organization membership is checked for all data operations
   - Users can only access dashboards and tiles from their organizations

2. **Dashboard Access Control**
   - Dashboards can be marked as public or private
   - Public dashboards are accessible to all authenticated users
   - Private dashboards require organization membership
   - Access is checked at both dashboard and tile level

3. **API Endpoints Security**
   - Public endpoints (no auth required):
     - Health check
     - Documentation
   - Protected endpoints (auth required):
     - Dashboard data
     - User management
     - Feedback submission
     - Data operations

### Feedback System

The feedback system uses Zendesk for ticket management:

1. **Feedback Submission**
   - Users can submit feedback with:
     - Rating (thumbs up/down)
     - Comments
     - Screenshots (optional)
   - Feedback is sent directly to Zendesk
   - No local storage of feedback data

2. **File Attachments**
   - Screenshots are uploaded to Zendesk
   - Files are processed in two steps:
     1. Upload to get a token
     2. Attach token to the ticket

## API Documentation

Once the server is running, you can access:
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

## Development Guidelines

1. **Code Style**
   - Follow PEP 8 guidelines
   - Use type hints
   - Document all public functions and classes

2. **Testing**
   - Write unit tests for new features
   - Run tests with: `pytest`

3. **Security**
   - Never commit sensitive data
   - Use environment variables for configuration
   - Validate all user input
   - Follow the principle of least privilege
