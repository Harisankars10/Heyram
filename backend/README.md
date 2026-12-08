# Car Marketplace Backend

A comprehensive backend system for a car marketplace platform built with FastAPI, PostgreSQL, and SQLAlchemy.

## 🚀 Features

- **User Management**: Seller, Buyer, and Admin roles
- **Vehicle Listings**: Complete CRUD operations with status management
- **Financial Management**: Seller advance payments, monthly charges, refund processing
- **Buyer Subscriptions**: Contact-access purchase system
- **Payment Integration**: Razorpay payment gateway (Test Mode)
- **AI Integration**: Document verification and vehicle assessment interfaces
- **Admin Dashboard**: Complete administrative control
- **Security**: JWT authentication, password hashing, role-based access control
- **API Documentation**: Automatic Swagger UI and ReDoc

## 📋 Prerequisites

- Python 3.12 or higher
- PostgreSQL 14 or higher
- pip or poetry package manager

## 🛠️ Installation

### 1. Clone the Repository

```bash
git clone <repository-url>
cd backend
```

### 2. Create Virtual Environment

```bash
# Create virtual environment
python -m venv venv

# Activate virtual environment
# On Windows:
venv\Scripts\activate
# On macOS/Linux:
source venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Set Up Environment Variables

```bash
# Copy example environment file
cp .env.example .env

# Edit .env with your configuration
# Important: Set DATABASE_URL, SECRET_KEY, JWT_SECRET_KEY
```

### 5. Set Up Database

```bash
# Create PostgreSQL database
createdb car_marketplace

# Or using psql:
psql -U postgres
CREATE DATABASE car_marketplace;
\q
```

### 6. Run Database Migrations (Phase 2+)

```bash
# Initialize Alembic (if not done)
alembic init alembic

# Run migrations
alembic upgrade head
```

## 🏃 Running the Application

### Development Mode

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

The API will be available at:
- **API Base**: http://localhost:8000
- **Swagger UI**: http://localhost:8000/api/v1/docs
- **ReDoc**: http://localhost:8000/api/v1/redoc
- **Health Check**: http://localhost:8000/api/v1/health

### Production Mode

```bash
# Using uvicorn with workers
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4

# Or using gunicorn
gunicorn app.main:app -w 4 -k uvicorn.workers.UvicornWorker -b 0.0.0.0:8000
```

## 🧪 Testing

### Run All Tests

```bash
pytest
```

### Run Specific Test File

```bash
pytest tests/test_main.py
```

### Run with Coverage Report

```bash
pytest --cov=app --cov-report=html
```

Coverage report will be available in `htmlcov/index.html`

### Run Specific Test Categories

```bash
# Run only unit tests
pytest -m unit

# Run only integration tests
pytest -m integration

# Run only authentication tests
pytest -m auth
```

## 📁 Project Structure

```
backend/
├── app/
│   ├── __init__.py
│   ├── main.py                      # FastAPI application entry point
│   ├── core/                        # Core configuration
│   │   ├── config.py                # Settings and configuration
│   │   ├── database.py              # Database connection
│   │   ├── security.py              # Authentication utilities
│   │   └── dependencies.py          # FastAPI dependencies
│   ├── models/                      # SQLAlchemy models
│   ├── schemas/                     # Pydantic schemas
│   ├── routers/                     # API endpoints
│   ├── services/                    # Business logic
│   ├── utils/                       # Utility functions
│   └── middleware/                  # Custom middleware
├── tests/                           # Test suite
├── alembic/                         # Database migrations
├── uploads/                         # File uploads
├── requirements.txt                 # Python dependencies
├── .env.example                     # Example environment variables
└── README.md                        # This file
```

## 🔧 Configuration

### Environment Variables

Key environment variables (see `.env.example` for complete list):

```bash
# Application
APP_NAME=Car Marketplace API
APP_ENV=development
DEBUG=True

# Database
DATABASE_URL=postgresql://user:password@localhost:5432/car_marketplace

# Security
SECRET_KEY=your-secret-key-min-32-chars
JWT_SECRET_KEY=your-jwt-secret-key
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=30

# Business Rules
SELLER_ADVANCE_PERCENTAGE=10
MONTHLY_CHARGE_PERCENTAGE=1
CLOSING_CHARGE_PERCENTAGE=3
SUBSCRIPTION_AMOUNT=1000

# Razorpay (Test Mode)
RAZORPAY_KEY_ID=your_test_key_id
RAZORPAY_KEY_SECRET=your_test_key_secret
```

## 🔐 Authentication

### Registration

```bash
POST /api/v1/auth/register
{
  "email": "user@example.com",
  "password": "SecurePassword123!",
  "role": "BUYER"
}
```

### Login

```bash
POST /api/v1/auth/login
{
  "email": "user@example.com",
  "password": "SecurePassword123!"
}

Response:
{
  "access_token": "eyJhbGc...",
  "token_type": "bearer"
}
```

### Using Protected Endpoints

```bash
GET /api/v1/protected-endpoint
Authorization: Bearer eyJhbGc...
```

## 📚 API Documentation

### Interactive Documentation (Swagger UI)

Visit http://localhost:8000/api/v1/docs

Features:
- Try out API endpoints directly
- View request/response schemas
- Test authentication
- See all available endpoints

### Alternative Documentation (ReDoc)

Visit http://localhost:8000/api/v1/redoc

Features:
- Clean, readable documentation
- Better for reading than testing
- Complete API reference

## 🗃️ Database

### PostgreSQL Setup

```sql
-- Create database
CREATE DATABASE car_marketplace;

-- Create user (optional)
CREATE USER car_marketplace_user WITH PASSWORD 'your_password';

-- Grant privileges
GRANT ALL PRIVILEGES ON DATABASE car_marketplace TO car_marketplace_user;
```

### Database Migrations

```bash
# Create a new migration
alembic revision --autogenerate -m "Description of changes"

# Apply migrations
alembic upgrade head

# Rollback one migration
alembic downgrade -1

# View migration history
alembic history
```

## 🚦 Health Check

The application provides a health check endpoint for monitoring:

```bash
GET /api/v1/health

Response:
{
  "status": "healthy",
  "application": "running",
  "database": "connected",
  "environment": "development"
}
```

Use this endpoint for:
- Load balancer health checks
- Monitoring systems
- Deployment verification
- Kubernetes liveness/readiness probes

## 🐛 Debugging

### Enable Debug Mode

Set in `.env`:
```bash
DEBUG=True
LOG_LEVEL=DEBUG
```

### View Logs

```bash
# Application logs
tail -f logs/app.log

# SQL queries (set in .env)
DATABASE_ECHO=True
```

## 🔒 Security Best Practices

1. **Never commit `.env` file** - Contains secrets
2. **Use strong SECRET_KEY** - Minimum 32 characters
3. **Change default passwords** - In production
4. **Enable HTTPS** - In production
5. **Regular security updates** - Keep dependencies updated
6. **Rate limiting** - Configure for production
7. **Input validation** - Automatic via Pydantic

## 📈 Performance

### Database Connection Pooling

Configured in `config.py`:
```python
DATABASE_POOL_SIZE=5
DATABASE_MAX_OVERFLOW=10
```

### Caching (Future Enhancement)

Consider adding Redis for:
- Session management
- API response caching
- Rate limiting

## 🤝 Contributing

1. Create a feature branch
2. Make your changes
3. Write tests
4. Ensure all tests pass
5. Submit pull request

## 📝 Development Phases

- [x] **Phase 1**: Project Setup (Current)
- [ ] **Phase 2**: Database Design
- [ ] **Phase 3**: Authentication
- [ ] **Phase 4**: User Management
- [ ] **Phase 5**: Vehicle Management
- [ ] **Phase 6**: Documents & Images
- [ ] **Phase 7**: Search & Discovery
- [ ] **Phase 8**: Financial Management
- [ ] **Phase 9**: Buyer Subscriptions
- [ ] **Phase 10**: AI Integration
- [ ] **Phase 11**: Sold Vehicles & Refunds
- [ ] **Phase 12**: Admin & Notifications
- [ ] **Phase 13**: Razorpay Integration
- [ ] **Phase 14**: Final Testing & Deployment

## 🆘 Troubleshooting

### Database Connection Error

```bash
# Check PostgreSQL is running
pg_ctl status

# Check connection
psql -U postgres -d car_marketplace
```

### Module Import Errors

```bash
# Ensure virtual environment is activated
# Reinstall dependencies
pip install -r requirements.txt --force-reinstall
```

### Port Already in Use

```bash
# Find process using port 8000
lsof -i :8000  # macOS/Linux
netstat -ano | findstr :8000  # Windows

# Kill process and restart
```

## 📞 Support

For issues or questions, please refer to:
- Project documentation
- API documentation at `/api/v1/docs`
- Implementation plan in `BACKEND_IMPLEMENTATION_PLAN.md`

## 📄 License

This project is part of a college placement assignment.

---

**Version**: 1.0.0  
**Last Updated**: December 8, 2026  
**Status**: Phase 1 Complete
