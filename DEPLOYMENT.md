# Production Deployment Guide

This guide provides comprehensive instructions for deploying the Script Scheduler platform to production environments.

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [Environment Configuration](#environment-configuration)
3. [Deployment Methods](#deployment-methods)
4. [Monitoring and Maintenance](#monitoring-and-maintenance)
5. [Security Considerations](#security-considerations)
6. [Troubleshooting](#troubleshooting)
7. [Scaling and Performance](#scaling-and-performance)

## Prerequisites

### System Requirements

- **Operating System**: Linux (Ubuntu 20.04+ recommended) or Docker-compatible environment
- **CPU**: Minimum 4 cores, recommended 8+ cores for production
- **Memory**: Minimum 8GB RAM, recommended 16GB+ for production
- **Storage**: Minimum 100GB SSD, recommended 500GB+ for log retention
- **Network**: Stable internet connection for external service access

### Software Dependencies

- Docker Engine 20.10+
- Docker Compose 2.0+
- Git
- OpenSSL (for generating secrets)

### Infrastructure Requirements

- **PostgreSQL Database**: External managed database recommended for production
- **Redis**: External managed Redis service recommended
- **Object Storage**: For script artifacts and backups (optional)
- **Load Balancer**: Nginx, HAProxy, or cloud load balancer
- **SSL Certificate**: Valid SSL certificate for HTTPS

## Environment Configuration

### 1. Generate Secure Secrets

```bash
# Generate JWT secret key (minimum 32 characters)
openssl rand -hex 32

# Generate Fernet encryption key (44 characters)
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### 2. Configure Environment Files

Copy the appropriate environment template and update the values:

```bash
# For production
cp deploy/env.production .env

# For staging
cp deploy/env.staging .env
```

**Critical Security Settings:**
- `SECRET_KEY`: JWT signing key (minimum 32 characters)
- `ENCRYPTION_KEY`: Fernet key for encrypting secrets (44 characters)
- `ALLOWED_HOSTS`: Comma-separated list of allowed domains
- `DATABASE_URL`: Secure database connection string
- `FLOWER_BASIC_AUTH`: Monitoring dashboard credentials

### 3. Database Configuration

Update database connection settings with production values:

```bash
# Example PostgreSQL connection string
DATABASE_URL=postgresql://username:password@hostname:5432/database
```

### 4. Network Configuration

Configure firewall rules to allow traffic on required ports:

- `8000`: API server
- `5555`: Flower monitoring (optional)
- `3100`: Loki logs (internal)
- `6379`: Redis (internal)
- `5432`: PostgreSQL (internal)

## Deployment Methods

### Method 1: Automated Deployment Script

The recommended method for production deployments:

```bash
# Make the script executable
chmod +x deploy/deploy.sh

# Deploy to production
./deploy/deploy.sh production

# Deploy to staging
./deploy/deploy.sh staging

# Rollback to previous version
./deploy/deploy.sh production rollback
```

### Method 2: Manual Docker Compose

For manual deployments or development:

```bash
# Copy environment configuration
cp deploy/env.production .env

# Build and start services
docker-compose -f deploy/docker-compose.yml up --build -d

# Run database migrations
docker-compose -f deploy/docker-compose.yml exec api alembic upgrade head

# Check service status
docker-compose -f deploy/docker-compose.yml ps
```

### Method 3: CI/CD Pipeline

Integrate with your CI/CD platform:

```yaml
# Example GitHub Actions workflow
name: Deploy to Production
on:
  push:
    branches: [main]

jobs:
  deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - name: Deploy to production
        run: ./deploy/deploy.sh production
        env:
          SECRET_KEY: ${{ secrets.SECRET_KEY }}
          ENCRYPTION_KEY: ${{ secrets.ENCRYPTION_KEY }}
```

## Monitoring and Maintenance

### Health Checks

Monitor service health using the built-in endpoints:

```bash
# Basic health check
curl http://localhost:8000/health

# Detailed health check
curl http://localhost:8000/health/detailed

# Service-specific health check
curl http://localhost:8000/health/database
curl http://localhost:8000/health/celery
curl http://localhost:8000/health/redis
```

### Monitoring Dashboard

Access the Flower monitoring dashboard:

- URL: `http://localhost:5555`
- Credentials: Configure via `FLOWER_BASIC_AUTH` environment variable

### Log Management

Logs are automatically sent to Loki and can be queried:

```bash
# View recent logs
curl "http://localhost:3100/loki/api/v1/query_range?query={job=\"script-scheduler\"}&limit=100"

# Query specific error logs
curl "http://localhost:3100/loki/api/v1/query_range?query={job=\"script-scheduler\"} |= \"ERROR\""
```

### Backup Strategy

The deployment script automatically creates backups. For manual backups:

```bash
# Backup database
docker-compose exec db pg_dump -U scripts_user scripts > backup.sql

# Backup Docker volumes
docker run --rm -v script-scheduler_db_data:/data -v $(pwd):/backup alpine tar czf /backup/db_data.tar.gz -C /data .
```

### Maintenance Tasks

Regular maintenance tasks:

```bash
# Update Docker images
docker-compose -f deploy/docker-compose.yml pull
docker-compose -f deploy/docker-compose.yml up -d

# Clean up unused Docker resources
docker system prune -f
docker volume prune -f

# Rotate logs (configure via log rotation)
logrotate /etc/logrotate.d/script-scheduler
```

## Security Considerations

### Network Security

1. **Firewall Configuration**: Only expose necessary ports
2. **VPN/Private Networks**: Use private networks for inter-service communication
3. **SSL/TLS**: Terminate SSL at load balancer
4. **DDoS Protection**: Implement rate limiting and DDoS protection

### Application Security

1. **Secrets Management**: Use environment variables or secret management systems
2. **Database Security**: Use strong passwords and SSL connections
3. **Container Security**: Run containers as non-root users
4. **Regular Updates**: Keep Docker images and dependencies updated

### Access Control

1. **RBAC**: Configure role-based access control
2. **API Keys**: Use API keys for service-to-service communication
3. **Audit Logging**: Monitor and audit all access attempts
4. **Session Management**: Configure appropriate session timeouts

## Troubleshooting

### Common Issues

#### Service Won't Start

```bash
# Check service logs
docker-compose -f deploy/docker-compose.yml logs api
docker-compose -f deploy/docker-compose.yml logs worker

# Check resource usage
docker stats

# Check port conflicts
netstat -tulpn | grep :8000
```

#### Database Connection Issues

```bash
# Test database connectivity
docker-compose -f deploy/docker-compose.yml exec api python -c "
from app.db.session import engine
try:
    with engine.connect() as conn:
        print('Database connection successful')
except Exception as e:
    print(f'Database error: {e}')
"
```

#### Celery Worker Issues

```bash
# Check Celery worker status
docker-compose -f deploy/docker-compose.yml exec worker celery -A app.workers.celery_app inspect active

# Check queue status
docker-compose -f deploy/docker-compose.yml exec worker celery -A app.workers.celery_app inspect reserved
```

### Performance Issues

```bash
# Monitor resource usage
docker stats --no-stream

# Check database performance
docker-compose -f deploy/docker-compose.yml exec db psql -U scripts_user -d scripts -c "
SELECT * FROM pg_stat_activity WHERE state = 'active';
"

# Analyze slow queries
docker-compose -f deploy/docker-compose.yml exec db psql -U scripts_user -d scripts -c "
SELECT query, mean_time, calls FROM pg_stat_statements ORDER BY mean_time DESC LIMIT 10;
"
```

### Emergency Procedures

#### Full System Restart

```bash
# Graceful shutdown
docker-compose -f deploy/docker-compose.yml down

# Start services
docker-compose -f deploy/docker-compose.yml up -d

# Verify health
curl http://localhost:8000/health/detailed
```

#### Emergency Rollback

```bash
# Rollback to previous backup
./deploy/deploy.sh production rollback

# Or manual rollback
docker-compose -f deploy/docker-compose.yml down
# Restore from backup and restart
```

## Scaling and Performance

### Horizontal Scaling

```bash
# Scale API servers
docker-compose -f deploy/docker-compose.yml up -d --scale api=3

# Scale workers
docker-compose -f deploy/docker-compose.yml up -d --scale worker=5
```

### Performance Optimization

1. **Database Optimization**:
   - Configure connection pooling
   - Add appropriate indexes
   - Enable query caching

2. **Redis Optimization**:
   - Configure memory limits
   - Enable persistence
   - Use Redis Cluster for high availability

3. **Application Optimization**:
   - Configure worker concurrency
   - Enable request caching
   - Optimize Docker resource limits

### Load Balancing

Configure Nginx as a load balancer:

```nginx
upstream script_scheduler_api {
    server localhost:8000;
    # Add more servers for horizontal scaling
}

server {
    listen 443 ssl;
    server_name your-domain.com;
    
    ssl_certificate /path/to/cert.pem;
    ssl_certificate_key /path/to/key.pem;
    
    location / {
        proxy_pass http://script_scheduler_api;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

## Support and Maintenance

For production support:

1. **Monitoring**: Set up alerts for health check failures
2. **Logging**: Configure centralized log aggregation
3. **Backup**: Regular automated backups with verification
4. **Updates**: Schedule regular maintenance windows for updates
5. **Documentation**: Keep deployment and configuration documentation updated

## Additional Resources

- [API Documentation](http://localhost:8000/docs)
- [Flower Monitoring](http://localhost:5555)
- [Loki Log Query](http://localhost:3100)
- [Docker Compose Reference](https://docs.docker.com/compose/)
- [FastAPI Deployment Guide](https://fastapi.tiangolo.com/deployment/)
