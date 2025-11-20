#!/bin/bash
# Production deployment script for Script Scheduler
# This script automates the deployment process with proper error handling and rollback capabilities

set -euo pipefail

# Configuration
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
ENVIRONMENT="${1:-production}"
BACKUP_DIR="/tmp/script-scheduler-backups"
LOG_FILE="/tmp/script-scheduler-deploy-$(date +%Y%m%d-%H%M%S).log"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Logging functions
log() {
    echo -e "${BLUE}[$(date +'%Y-%m-%d %H:%M:%S')]${NC} $1" | tee -a "$LOG_FILE"
}

log_success() {
    echo -e "${GREEN}[$(date +'%Y-%m-%d %H:%M:%S')] SUCCESS:${NC} $1" | tee -a "$LOG_FILE"
}

log_warning() {
    echo -e "${YELLOW}[$(date +'%Y-%m-%d %H:%M:%S')] WARNING:${NC} $1" | tee -a "$LOG_FILE"
}

log_error() {
    echo -e "${RED}[$(date +'%Y-%m-%d %H:%M:%S')] ERROR:${NC} $1" | tee -a "$LOG_FILE"
}

# Error handling
error_exit() {
    log_error "$1"
    log_error "Deployment failed. Check log file: $LOG_FILE"
    exit 1
}

# Check prerequisites
check_prerequisites() {
    log "Checking prerequisites..."
    
    # Check if Docker is running
    if ! docker info > /dev/null 2>&1; then
        error_exit "Docker is not running or not accessible"
    fi
    
    # Check if Docker Compose is available
    if ! command -v docker-compose > /dev/null 2>&1; then
        error_exit "Docker Compose is not installed"
    fi
    
    # Check if environment file exists
    local env_file="$PROJECT_ROOT/deploy/env.$ENVIRONMENT"
    if [[ ! -f "$env_file" ]]; then
        error_exit "Environment file not found: $env_file"
    fi
    
    # Check if required ports are available
    local ports=(8000 6379 5432 3100 5555)
    for port in "${ports[@]}"; do
        if lsof -i :"$port" > /dev/null 2>&1; then
            error_exit "Port $port is already in use"
        fi
    done
    
    log_success "Prerequisites check passed"
}

# Backup current deployment
backup_deployment() {
    log "Creating backup of current deployment..."
    
    mkdir -p "$BACKUP_DIR"
    local backup_name="backup-$(date +%Y%m%d-%H%M%S)"
    local backup_path="$BACKUP_DIR/$backup_name"
    
    # Backup database
    if docker-compose -f "$PROJECT_ROOT/deploy/docker-compose.yml" ps db | grep -q "Up"; then
        log "Backing up database..."
        docker-compose -f "$PROJECT_ROOT/deploy/docker-compose.yml" exec -T db pg_dump -U scripts_user scripts > "$backup_path/database.sql" || error_exit "Database backup failed"
    fi
    
    # Backup environment files
    cp "$PROJECT_ROOT/.env" "$backup_path/.env" 2>/dev/null || true
    
    # Backup volumes
    log "Backing up Docker volumes..."
    docker run --rm -v script-scheduler_db_data:/data -v "$backup_path":/backup alpine tar czf /backup/db_data.tar.gz -C /data . || error_exit "Volume backup failed"
    docker run --rm -v script-scheduler_loki_data:/data -v "$backup_path":/backup alpine tar czf /backup/loki_data.tar.gz -C /data . || error_exit "Volume backup failed"
    
    echo "$backup_name" > "$BACKUP_DIR/latest_backup.txt"
    log_success "Backup created: $backup_path"
}

# Deploy application
deploy_application() {
    log "Deploying application to $ENVIRONMENT environment..."
    
    cd "$PROJECT_ROOT"
    
    # Copy environment file
    cp "deploy/env.$ENVIRONMENT" .env
    
    # Pull latest images
    log "Pulling latest Docker images..."
    docker-compose -f deploy/docker-compose.yml pull || error_exit "Failed to pull images"
    
    # Build application images
    log "Building application images..."
    docker-compose -f deploy/docker-compose.yml build --no-cache || error_exit "Failed to build images"
    
    # Stop existing services
    log "Stopping existing services..."
    docker-compose -f deploy/docker-compose.yml down || error_exit "Failed to stop services"
    
    # Start services
    log "Starting services..."
    docker-compose -f deploy/docker-compose.yml up -d || error_exit "Failed to start services"
    
    log_success "Application deployed successfully"
}

# Run database migrations
run_migrations() {
    log "Running database migrations..."
    
    # Wait for database to be ready
    local max_attempts=30
    local attempt=1
    while [[ $attempt -le $max_attempts ]]; do
        if docker-compose -f "$PROJECT_ROOT/deploy/docker-compose.yml" exec -T db pg_isready -U scripts_user -d scripts > /dev/null 2>&1; then
            break
        fi
        log "Waiting for database to be ready... (attempt $attempt/$max_attempts)"
        sleep 2
        ((attempt++))
    done
    
    if [[ $attempt -gt $max_attempts ]]; then
        error_exit "Database did not become ready within expected time"
    fi
    
    # Run migrations
    docker-compose -f "$PROJECT_ROOT/deploy/docker-compose.yml" exec -T api alembic upgrade head || error_exit "Database migration failed"
    
    log_success "Database migrations completed"
}

# Health checks
health_checks() {
    log "Performing health checks..."
    
    local services=("api" "worker" "beat" "redis" "db" "loki")
    local max_attempts=30
    
    for service in "${services[@]}"; do
        local attempt=1
        while [[ $attempt -le $max_attempts ]]; do
            local health_status
            health_status=$(docker-compose -f "$PROJECT_ROOT/deploy/docker-compose.yml" ps -q "$service" | xargs docker inspect --format='{{.State.Health.Status}}' 2>/dev/null || echo "unknown")
            
            if [[ "$health_status" == "healthy" ]]; then
                log_success "$service is healthy"
                break
            elif [[ "$health_status" == "starting" || "$health_status" == "unknown" ]]; then
                log "Waiting for $service to be healthy... (attempt $attempt/$max_attempts)"
                sleep 2
                ((attempt++))
            else
                error_exit "$service failed health check with status: $health_status"
            fi
        done
        
        if [[ $attempt -gt $max_attempts ]]; then
            error_exit "$service did not become healthy within expected time"
        fi
    done
    
    # Additional API health check
    local api_health
    api_health=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:8000/health || echo "000")
    if [[ "$api_health" != "200" ]]; then
        error_exit "API health check failed with HTTP status: $api_health"
    fi
    
    log_success "All health checks passed"
}

# Cleanup old backups
cleanup_backups() {
    log "Cleaning up old backups..."
    
    # Keep only last 5 backups
    find "$BACKUP_DIR" -name "backup-*" -type d | sort -r | tail -n +6 | xargs rm -rf || log_warning "Failed to cleanup old backups"
    
    log_success "Backup cleanup completed"
}

# Rollback function
rollback() {
    log_error "Initiating rollback..."
    
    local latest_backup
    latest_backup=$(cat "$BACKUP_DIR/latest_backup.txt" 2>/dev/null || echo "")
    
    if [[ -z "$latest_backup" ]]; then
        log_error "No backup found for rollback"
        exit 1
    fi
    
    local backup_path="$BACKUP_DIR/$latest_backup"
    
    log "Rolling back to backup: $latest_backup"
    
    # Stop current services
    docker-compose -f "$PROJECT_ROOT/deploy/docker-compose.yml" down || log_warning "Failed to stop services during rollback"
    
    # Restore volumes
    if [[ -f "$backup_path/db_data.tar.gz" ]]; then
        docker run --rm -v script-scheduler_db_data:/data -v "$backup_path":/backup alpine tar xzf /backup/db_data.tar.gz -C /data || log_warning "Failed to restore database volume"
    fi
    
    if [[ -f "$backup_path/loki_data.tar.gz" ]]; then
        docker run --rm -v script-scheduler_loki_data:/data -v "$backup_path":/backup alpine tar xzf /backup/loki_data.tar.gz -C /data || log_warning "Failed to restore loki volume"
    fi
    
    # Restore environment file
    if [[ -f "$backup_path/.env" ]]; then
        cp "$backup_path/.env" "$PROJECT_ROOT/.env" || log_warning "Failed to restore environment file"
    fi
    
    # Start services
    docker-compose -f "$PROJECT_ROOT/deploy/docker-compose.yml" up -d || error_exit "Failed to start services during rollback"
    
    log_success "Rollback completed"
}

# Main deployment flow
main() {
    log "Starting Script Scheduler deployment to $ENVIRONMENT environment"
    log "Deployment log: $LOG_FILE"
    
    # Check if rollback is requested
    if [[ "${2:-}" == "rollback" ]]; then
        rollback
        exit 0
    fi
    
    # Execute deployment steps
    check_prerequisites
    backup_deployment
    deploy_application
    run_migrations
    health_checks
    cleanup_backups
    
    log_success "Deployment to $ENVIRONMENT completed successfully!"
    log "API is available at: http://localhost:8000"
    log "Flower monitoring is available at: http://localhost:5555"
    log "Health checks are available at: http://localhost:8000/health/detailed"
}

# Trap errors and cleanup
trap 'error_exit "Deployment interrupted"' INT TERM

# Execute main function
main "$@"
