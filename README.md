# DAI Backend

A microservice for handling data operations and user feedback.

## Local Development Setup

### Prerequisites
- Python 3.13+
- MongoDB
- PostgreSQL
- Trino (for data queries)

### Environment Variables
Create a `.env` file in the project root with the following variables:

```env
# Database
MONGODB_URL=mongodb://localhost:27017
POSTGRES_URL={oh that's secret}
TRINO_HOST=localhost
TRINO_PORT=8080
TRINO_USER=admin
TRINO_CATALOG=hive
TRINO_SCHEMA=default

# Security
SECRET_KEY=your-secret-key-here
AUTH0_DOMAIN=your-tenant.auth0.com
AUTH0_CLIENT_ID=your-client-id
AUTH0_CLIENT_SECRET=your-client-secret
AUTH0_AUDIENCE=your-api-identifier

# Zendesk (for feedback)
ZENDESK_BASE_URL=https://your-domain.zendesk.com
ZENDESK_API_TOKEN=your-api-token
ZENDESK_EMAIL=your-email@domain.com

# S3 (optional, for file storage)
S3_BUCKET_NAME=your-bucket
S3_REGION=your-region
AWS_ACCESS_KEY_ID=your-access-key
AWS_SECRET_ACCESS_KEY=your-secret-key
```

### Installation

1. Install dependencies:
```bash
uv sync
```

2. Start the development server:
```bash
uvicorn src.main:app --reload
```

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
