# Security Audit and Monitoring Guide

This document outlines the security features, monitoring capabilities, and audit procedures implemented in the script-scheduler application.

## Security Features Overview

### 1. Input Validation and Sanitization
- **Comprehensive Input Validation**: All user inputs are validated against injection patterns
- **SQL Injection Prevention**: Parameterized queries and input sanitization
- **XSS Protection**: HTML encoding and Content Security Policy headers
- **Command Injection Prevention**: Environment variable validation and container sandboxing

### 2. Authentication and Authorization
- **JWT-based Authentication**: Secure token-based authentication with expiration
- **Role-based Access Control (RBAC)**: Admin, Operator, and Viewer roles
- **API Key Support**: Programmatic access with hashed API keys
- **Session Management**: Secure session handling with timeout

### 3. Container Security
- **Sandboxed Execution**: Scripts run in isolated Docker containers
- **Non-root User**: Containers execute as non-privileged user
- **Read-only Filesystem**: Containers run with read-only root filesystem
- **Resource Limits**: CPU and memory limits enforced
- **Network Isolation**: Network can be disabled for sensitive scripts
- **Capability Dropping**: All Linux capabilities dropped except essential ones

### 4. Security Monitoring
- **Real-time Threat Detection**: Automated detection of suspicious patterns
- **Audit Logging**: Comprehensive audit trail of all security events
- **Security Event Classification**: Events categorized by severity (low, medium, high, critical)
- **Anomaly Detection**: Unusual access pattern monitoring

## Security Middleware

### Input Validation Middleware
```python
# Location: app/middleware/input_validation.py
- Detects SQL injection patterns
- Identifies XSS attempts
- Blocks command injection
- Prevents path traversal attacks
```

### Enhanced Security Headers
```python
# Location: app/middleware/security_headers.py
- Content Security Policy (CSP)
- HTTP Strict Transport Security (HSTS)
- X-Frame-Options, X-Content-Type-Options
- Permissions Policy
```

### Rate Limiting
```python
# Redis-backed distributed rate limiting
- Sliding window algorithm
- IP-based and user-based limits
- Configurable thresholds
- Brute force protection
```

## Security Audit Service

### Event Types Monitored
1. **Authentication Events**
   - Login success/failure
   - Brute force attempts
   - Unusual access patterns

2. **Authorization Events**
   - Privilege escalation attempts
   - Permission violations
   - Role changes

3. **Input Security Events**
   - SQL injection attempts
   - XSS detection
   - Command injection attempts
   - Path traversal attempts

4. **Script Execution Security**
   - Container security violations
   - Resource limit breaches
   - Suspicious script output

5. **System Security Events**
   - Configuration changes
   - Security policy violations
   - Anomalous behavior

### Security Event Severity Levels
- **Critical**: Immediate threat requiring action
- **High**: Serious security concern
- **Medium**: Potential security issue
- **Low**: Minor security event
- **Info**: Normal security event

## Container Security Features

### Execution Environment
- **User Isolation**: Scripts run as 'nobody' user
- **Filesystem Security**: Read-only root filesystem with limited tmpfs
- **Network Control**: Configurable network isolation
- **Resource Constraints**: CPU, memory, and disk limits

### Security Monitoring in Containers
- **Output Analysis**: Real-time analysis of script output for security violations
- **Resource Monitoring**: Memory and CPU usage tracking
- **Timeout Protection**: Automatic termination of long-running scripts
- **Cleanup Procedures**: Secure container cleanup after execution

### Security Violation Patterns
```python
# Monitored patterns in script output:
- Password/secret exposure
- Network tool usage (curl, wget, nc)
- System manipulation commands
- File system access attempts
- Code execution patterns
```

## Security API Endpoints

### Monitoring Endpoints
```bash
GET /api/security/security-summary?hours=24
# Returns security events summary for specified time period

GET /api/security/threat-indicators?hours=24&severity=high
# Returns detailed threat indicators and patterns

GET /api/security/security-metrics?days=7
# Returns security metrics and trends

POST /api/security/cleanup-audit-logs?days=90
# Cleans up old audit logs (admin only)
```

### Access Requirements
- All security endpoints require **Admin role**
- Audit log cleanup requires explicit admin confirmation
- Security metrics are rate-limited to prevent abuse

## Security Configuration

### Environment Variables
```bash
# Security Settings
SECRET_KEY=your-256-bit-secret-key
ENCRYPTION_KEY=your-fernet-encryption-key
RATE_LIMIT_ENABLED=true
RATE_LIMIT_CALLS=100
RATE_LIMIT_PERIOD=60

# Container Security
DEFAULT_NETWORK_DISABLED=true
DEFAULT_CPU_LIMIT=0.5
DEFAULT_MEMORY_LIMIT=512m
```

### Security Headers Configuration
```python
# Production CSP Configuration
Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'
Strict-Transport-Security: max-age=31536000; includeSubDomains; preload
X-Frame-Options: DENY
X-Content-Type-Options: nosniff
```

## Security Best Practices

### For Administrators
1. **Regular Security Reviews**: Review security dashboard weekly
2. **Audit Log Management**: Regular cleanup of old audit logs
3. **User Access Reviews**: Periodic review of user roles and permissions
4. **Container Image Security**: Use trusted base images only
5. **Secret Management**: Regular rotation of encryption keys

### For Developers
1. **Input Validation**: Always validate and sanitize user input
2. **Least Privilege**: Use minimum required permissions
3. **Security Logging**: Log all security-relevant events
4. **Error Handling**: Don't expose sensitive information in errors
5. **Dependency Security**: Keep dependencies updated

### For Users
1. **Strong Passwords**: Use complex passwords for authentication
2. **API Key Security**: Protect API keys and rotate regularly
3. **Script Security**: Avoid embedding secrets in scripts
4. **Network Security**: Use network isolation for sensitive scripts

## Security Monitoring Procedures

### Daily Security Checklist
- [ ] Review security summary dashboard
- [ ] Check for critical/high severity events
- [ ] Monitor failed login attempts
- [ ] Verify container execution anomalies

### Weekly Security Review
- [ ] Analyze security trends and patterns
- [ ] Review threat indicators
- [ ] Check for unusual access patterns
- [ ] Validate user role assignments

### Monthly Security Audit
- [ ] Full audit log review
- [ ] Security metrics analysis
- [ ] Container security assessment
- [ ] Dependency vulnerability scan

## Incident Response

### Security Incident Classification
1. **Critical**: System compromise, data breach
2. **High**: Privilege escalation, persistent attacks
3. **Medium**: Single security violation, suspicious activity
4. **Low**: Policy violation, minor security issue

### Response Procedures
1. **Detection**: Automated monitoring alerts
2. **Assessment**: Security team evaluates threat level
3. **Containment**: Isolate affected systems/users
4. **Investigation**: Analyze logs and patterns
5. **Resolution**: Address security issues
6. **Documentation**: Record incident details

## Security Compliance

### Data Protection
- **Encryption**: All secrets encrypted at rest
- **Audit Trail**: Complete audit log of all actions
- **Data Retention**: Configurable data retention policies
- **Access Control**: Role-based access to sensitive data

### Industry Standards
- **OWASP Top 10**: Protection against common vulnerabilities
- **CIS Controls**: Implementation of security controls
- **NIST Framework**: Security guidelines alignment
- **GDPR Compliance**: Data protection regulations

## Security Troubleshooting

### Common Security Issues
1. **Failed Login Attempts**: Check for brute force attacks
2. **Container Security Violations**: Review script output patterns
3. **Permission Errors**: Verify role assignments
4. **Rate Limiting**: Adjust thresholds for legitimate usage

### Debugging Security Events
```python
# Enable debug logging for security events
import logging
logging.getLogger('app.services.security_audit').setLevel(logging.DEBUG)

# Check specific security events
security_service = SecurityAuditService(db)
summary = security_service.get_security_summary(hours=24)
```

## Security Updates and Maintenance

### Regular Security Tasks
- **Monthly**: Review and update security patterns
- **Quarterly**: Security audit and penetration testing
- **Annually**: Comprehensive security assessment

### Keeping Security Current
- Update dependency packages regularly
- Monitor security advisories
- Review and update security configurations
- Maintain security documentation

## Contact and Support

For security-related issues:
- **Security Team**: security@yourcompany.com
- **Incident Response**: incident@yourcompany.com
- **Vulnerability Reporting**: security@yourcompany.com

For urgent security matters, use the emergency contact procedures documented in your organization's incident response plan.
