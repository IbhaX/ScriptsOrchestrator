# Script Scheduler

Production-ready Distributed Script Orchestration, Execution, and Centralized Logging Platform.

## 🚀 Production-Ready Features

- **Security**: Rate limiting, CORS, security headers, input validation, RBAC
- **Monitoring**: Comprehensive health checks, metrics, and logging with Loki
- **Scalability**: Horizontal scaling with Celery workers and Docker containers
- **Reliability**: Graceful shutdown, error handling, and automatic retries
- **Performance**: Caching, connection pooling, and optimized Docker images
- **Observability**: Structured JSON logging, performance metrics, and Flower monitoring

## Architecture

- FastAPI backend (API + Admin + Dashboard APIs)
- Celery workers with Redis broker for async execution
- Docker Engine for isolated script execution
- PostgreSQL for metadata
- Loki v2 for centralized log aggregation (90-day retention)
- JWT + RBAC auth and audit logging

## 🏗️ Quick Start

### Development

```bash
# Clone and cd into repo
git clone https://github.com/IbhaX/ScriptsOrchestrator.git
cd ScriptsOrchestrator

# Copy env file and edit secrets
cp deploy/env.example .env
# Edit .env with your development values

# Install dependencies
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Run migrations
alembic upgrade head

# Run API
uvicorn run:app --reload

# Run worker
celery -A app.workers.start_worker start_worker

# Run beat
celery -A app.workers.start_beat start_beat
```

### Production Deployment

```bash
# Make deployment script executable
chmod +x deploy/deploy.sh

# Deploy to production
./deploy/deploy.sh production

# Deploy to staging
./deploy/deploy.sh staging

# Rollback if needed
./deploy/deploy.sh production rollback
```

For detailed deployment instructions, see [DEPLOYMENT.md](DEPLOYMENT.md).

## 📊 Monitoring and Health

### Health Endpoints

- **Basic Health**: `GET /health`
- **Detailed Health**: `GET /health/detailed`
- **Service-Specific**: `GET /health/{service}` (database, redis, celery, loki, docker)
- **Metrics**: `GET /health/metrics`

### Monitoring Dashboard

- **Flower (Celery Monitoring)**: `http://localhost:5555`
- **API Documentation**: `http://localhost:8000/docs` (dev/staging only)
- **Loki Logs**: `http://localhost:3100`

## 🔧 Configuration

### Environment-Specific Settings

The application supports three environments with automatic configuration:

- **Development** (`dev`): Debug mode, relaxed security, detailed logs
- **Staging** (`staging`): Production-like settings with monitoring enabled
- **Production** (`prod`): Full security, rate limiting, structured JSON logging

### Key Configuration Files

- `deploy/env.example` - Development template
- `deploy/env.staging` - Staging configuration
- `deploy/env.production` - Production configuration
- `deploy/docker-compose.yml` - Production-ready Docker setup

## 🛡️ Security Features

- **Authentication**: JWT tokens with configurable expiration
- **Authorization**: Role-based access control (admin, operator, viewer)
- **Rate Limiting**: Configurable per-IP rate limits in production
- **Security Headers**: HSTS, XSS protection, content security policy
- **Input Validation**: Comprehensive request validation and sanitization
- **Secrets Management**: Encrypted environment variables, no plaintext secrets

## 📈 Performance Optimizations

- **Caching**: Redis-based response caching with TTL
- **Connection Pooling**: Optimized database connection management
- **Resource Limits**: Docker container resource constraints
- **Monitoring**: Real-time performance metrics and slow request tracking
- **Async Processing**: Non-blocking I/O with FastAPI and Celery

## 🔄 API Endpoints

### Authentication
- `POST /auth/login` - User login
- `POST /auth/register` - User registration  
- `GET /auth/me` - Current user info

### Scripts
- `GET /scripts` - List scripts
- `POST /scripts` - Create script
- `GET /scripts/{id}` - Get script details
- `PUT /scripts/{id}` - Update script
- `DELETE /scripts/{id}` - Delete script
- `POST /scripts/{id}/trigger` - Execute script

### Runs
- `GET /scripts/{id}/runs` - List script runs
- `GET /runs/{run_id}` - Get run details
- `GET /runs` - List all runs

### Logs
- `GET /logs/{run_id}` - Get execution logs
- `WS /logs/{run_id}/live` - Live log streaming

### Admin
- `GET /admin/metrics/overview` - System metrics
- `GET /admin/scripts/health` - Script health status
- `GET /admin/errors` - Recent errors

## 🧪 Testing

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=app --cov-report=html

# Run specific test categories
pytest tests/test_api_*.py
pytest tests/test_integration_*.py
pytest tests/test_load_*.py
```

## 📦 Docker Images

The application uses multi-stage Docker builds for production:

- **Optimized Size**: Minimal runtime images with build dependencies removed
- **Security**: Non-root user execution
- **Health Checks**: Built-in health monitoring
- **Resource Limits**: Configurable CPU and memory constraints

## 🔍 Logging and Observability

### Structured Logging

- **Development**: Human-readable format with colors
- **Production**: JSON structured logs for parsing
- **Log Levels**: Configurable per environment
- **Log Rotation**: Automatic log file rotation

### Security Logging

- Authentication attempts and failures
- Permission denied events
- Suspicious activity detection
- Script execution audit trail

### Performance Monitoring

- Request timing and throughput
- Database query performance
- Celery task metrics
- Resource utilization tracking

## 🛠️ Operational Guidance

### Scaling

- **Horizontal Scaling**: Add more API servers and workers
- **Database Scaling**: Connection pooling and read replicas
- **Redis Scaling**: Redis Cluster for high availability

### Maintenance

- **Backups**: Automated database and volume backups
- **Updates**: Rolling updates with zero downtime
- **Monitoring**: Health checks and alerting
- **Cleanup**: Automatic log rotation and resource cleanup

### Troubleshooting

- **Health Checks**: Use `/health/detailed` for comprehensive status
- **Logs**: Query logs via Loki or container logs
- **Metrics**: Monitor performance via Flower and health endpoints
- **Debug**: Enable debug mode in development for detailed tracing

## 📚 Additional Documentation

- [DEPLOYMENT.md](DEPLOYMENT.md) - Comprehensive deployment guide
- [API Documentation](http://localhost:8000/docs) - Interactive API docs
- [Monitoring Guide](docs/monitoring.md) - Monitoring and alerting setup
- [Security Guide](docs/security.md) - Security best practices

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests for new functionality
5. Ensure all tests pass
6. Submit a pull request

## 📄 License

MIT License - see [LICENSE](LICENSE) file for details.
