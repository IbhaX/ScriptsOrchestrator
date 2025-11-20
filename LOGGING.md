# Comprehensive Logging Setup for Script Scheduler

This document describes the complete logging architecture that captures ALL logs from the application and Docker containers and sends them to Loki for centralized storage and querying.

## Architecture Overview

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Application   │    │   Docker        │    │   Fluent Bit    │    │      Loki       │
│   (FastAPI,     │    │   Containers    │    │   Collector     │    │   Aggregator    │
│    Celery)      │───▶│   (Script       │───▶│   (Sidecar)     │───▶│   (Storage)     │
│                 │    │    Execution)   │    │                 │    │                 │
└─────────────────┘    └─────────────────┘    └─────────────────┘    └─────────────────┘
        │                       │                       │                       │
        │                       │                       │                       │
        ▼                       ▼                       ▼                       ▼
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│ Structured Logs │    │ Container Logs  │    │ Parsed &        │    │ Centralized     │
│ (JSON Format)   │    │ (stdout/stderr) │    │ Enriched Logs   │    │ Log Storage     │
│                 │    │                 │    │                 │    │                 │
└─────────────────┘    └─────────────────┘    └─────────────────┘    └─────────────────┘
```

## Components

### 1. Application Logging (Python)

**Location**: `app/middleware/logging.py`, `app/middleware/loki_handler.py`

All application logs are automatically sent to Loki through:

- **Structured JSON Logging**: Production logs use JSON format for better parsing
- **Loki Handler**: Custom logging handler that sends logs directly to Loki
- **Buffered Sending**: Logs are batched and sent periodically for performance
- **Component-Specific Logging**: Different log types (security, performance, celery, etc.)

**Log Types Captured**:
- Application events (start/stop, configuration changes)
- Security events (authentication, authorization, suspicious activity)
- Performance metrics (request times, resource usage)
- Celery task events (worker start/stop, task success/failure)
- Script execution events (start, progress, completion, errors)
- Error logs with full stack traces

### 2. Docker Container Logging

**Location**: All Docker containers configured in `docker-compose.yml`

Every container's stdout/stderr is captured:

- **API Server**: FastAPI application logs, request/response logs
- **Celery Workers**: Task execution logs, worker status
- **Celery Beat**: Scheduler logs, task dispatch events
- **Redis**: Database operations, connection events
- **PostgreSQL**: Query logs, connection management
- **Loki**: Log aggregation service logs
- **Fluent Bit**: Log collector status and metrics

### 3. Fluent Bit Log Collection

**Location**: `deploy/fluent-bit/etc/fluent-bit.conf`

Fluent Bit acts as a log shipper that:

- **Collects Container Logs**: Reads from `/var/lib/docker/containers/*/*.log`
- **Parses Docker Format**: Extracts timestamps, streams, and messages
- **Enriches Metadata**: Adds host, environment, and component information
- **Filters and Routes**: Separates logs by type (script-execution, application, other)
- **Sends to Loki**: Batches and forwards all logs to Loki

### 4. Script Execution Logging

**Location**: `app/services/docker_exec.py`, `app/services/loki.py`

Script execution logs are captured in real-time:

- **Real-time Streaming**: Container logs are streamed as they're generated
- **Enhanced Metadata**: Includes script ID, run ID, container information
- **Stream Separation**: Distinguishes between stdout and stderr
- **Error Detection**: Automatically identifies and flags error messages
- **Completion Events**: Logs script start, timeout, success, and failure events

## Configuration

### Environment Variables

```bash
# Loki Configuration
LOKI_PUSH_URL=http://loki:3100/loki/api/v1/push
LOKI_QUERY_URL=http://loki:3100/loki/api/v1/query_range
LOKI_BATCH_SIZE=100
LOKI_TIMEOUT=10

# Logging Configuration
LOG_LEVEL=INFO                    # DEBUG, INFO, WARNING, ERROR, CRITICAL
LOG_FORMAT=json                   # json or text
LOG_FILE=/app/logs/app.log        # Optional file logging
```

### Docker Compose Services

The `docker-compose.yml` includes:

- **fluent-bit**: Log collection service
- **loki**: Log aggregation and storage
- **loki-db**: PostgreSQL backend for Loki persistence
- All services configured with JSON file logging

## Log Querying with Loki

### Basic Queries

```bash
# Get all logs from script-scheduler
{job="fluent-bit"}

# Get script execution logs
{component="script-execution"}

# Get application logs
{component="application"}

# Get error logs
{level="ERROR"}

# Get logs for specific script
{run_id="12345678-1234-1234-1234-123456789012"}

# Get logs from specific container
{container_name="script-run-123456"}
```

### Advanced Queries

```bash
# Get failed script executions
{component="script-execution"} |= "ERROR" or |= "FAILED"

# Get performance metrics
{component="performance"}

# Get security events
{component="security"}

# Get Celery task logs
{component="celery"}

# Get logs from specific time range
{job="fluent-bit"}[1h]

# Count errors by component
sum by (component) (count_over_time({level="ERROR"}[1h]))
```

## Log Retention and Management

### Retention Policies

- **Default Retention**: 90 days (configurable in Loki)
- **Script Execution Logs**: 90 days
- **Application Logs**: 90 days
- **System Logs**: 30 days
- **Debug Logs**: 7 days (in development)

### Log Rotation

- **Container Logs**: 10MB max size, 3 files retained
- **Application Logs**: 10MB max size, 5 files retained
- **Loki Storage**: Configurable retention periods per log stream

### Cleanup

```bash
# Clean old logs from Loki (via API)
curl -X POST "http://loki:3100/loki/api/v1/delete" \
  -H "Content-Type: application/json" \
  -d '{
    "matchers": "{job=\"fluent-bit\"}",
    "start": "2023-01-01T00:00:00Z",
    "end": "2023-03-01T00:00:00Z"
  }'
```

## Monitoring and Alerting

### Health Checks

All logging components have health checks:

- **Fluent Bit**: HTTP endpoint `http://localhost:2020/api/v1/health`
- **Loki**: Ready endpoint `http://localhost:3100/ready`
- **Log Volumes**: Disk space monitoring

### Metrics

Fluent Bit exposes metrics at `http://localhost:2020/api/v1/metrics`:

- Input bytes/records processed
- Output bytes/records sent
- Error rates
- Buffer utilization

### Alerting Examples

```bash
# Alert on Loki ingestion failures
rate(loki_distributor_failed_requests_total[5m]) > 0.1

# Alert on Fluent Bit errors
rate(fluentbit_output_errors_total[5m]) > 0.05

# Alert on high error log rate
rate({level="ERROR"}[5m]) > 10

# Alert on script execution failures
rate({component="script-execution"} |= "FAILED"[5m]) > 0.1
```

## Troubleshooting

### Common Issues

1. **Logs not appearing in Loki**
   - Check Fluent Bit status: `curl http://localhost:2020/api/v1/health`
   - Verify Loki connectivity: `curl http://loki:3100/ready`
   - Check Fluent Bit logs: `docker logs script-scheduler-fluent-bit`

2. **High memory usage**
   - Reduce buffer size in Fluent Bit configuration
   - Adjust flush interval
   - Monitor log volume and adjust retention

3. **Parse errors**
   - Check Docker log format compatibility
   - Verify parser configuration in `parsers.conf`
   - Check for malformed JSON in container logs

### Debug Commands

```bash
# Check Fluent Bit configuration
docker exec script-scheduler-fluent-bit fluent-bit --config=/fluent-bit/etc/fluent-bit.conf --dry-run

# Test Loki connection
curl -X POST "http://loki:3100/loki/api/v1/push" \
  -H "Content-Type: application/json" \
  -d '{"streams": [{"stream": {"test": "test"}, "values": [["'$(date +%s)000000000'", "test message"]]}]}'

# Query recent logs
curl "http://loki:3100/loki/api/v1/query_range?query={job=\"fluent-bit\"}&limit=100"

# Check log volumes
docker exec script-scheduler-fluent-bit df -h
```

## Performance Optimization

### Buffer Configuration

```yaml
# In fluent-bit.conf
[INPUT]
    Mem_Buf_Limit     50MB
    Chunk_Size        1MB
    Flush_Wait        5
```

### Batch Settings

```yaml
# In loki service
[OUTPUT]
    Batch_Size        100
    Batch_Wait        10
```

### Resource Limits

```yaml
# In docker-compose.yml
fluent-bit:
  deploy:
    resources:
      limits:
        cpus: '0.2'
        memory: 256M
```

## Security Considerations

- **Log Encryption**: Enable TLS for Loki communication
- **Access Control**: Configure Loki authentication
- **Sensitive Data**: Ensure secrets are not logged (use environment variables)
- **Network Security**: Restrict Loki access to authorized services

## Integration with Monitoring

### Grafana Dashboards

Create dashboards to visualize:

- Log volume over time
- Error rates by component
- Script execution success/failure rates
- Performance metrics from logs
- Security event trends

### Prometheus Integration

Fluent Bit can export metrics to Prometheus:

```yaml
[OUTPUT]
    Name  prometheus_exporter
    Match *
    Host  0.0.0.0
    Port  2021
```

This comprehensive logging setup ensures that ALL logs from the script scheduler platform are captured, enriched, and stored centrally in Loki for easy querying, monitoring, and troubleshooting.
