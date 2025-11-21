"""Security audit service for monitoring and logging security events."""

import hashlib
import json
import logging
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List
from sqlalchemy.orm import Session
from app.db.models.audit_log import AuditLog
from app.db.models.user import User

logger = logging.getLogger(__name__)


class SecurityAuditService:
    """Service for security auditing and threat detection."""
    
    # Suspicious patterns
    SUSPICIOUS_PATTERNS = {
        'sql_injection': [
            'SELECT', 'INSERT', 'UPDATE', 'DELETE', 'DROP', 'UNION',
            'OR 1=1', 'AND 1=1', '--', '#', '/*', '*/',
            'WAITFOR DELAY', 'SLEEP(', 'BENCHMARK('
        ],
        'xss': [
            '<script', 'javascript:', 'onerror=', 'onload=',
            'alert(', 'document.cookie', 'window.location'
        ],
        'path_traversal': [
            '../', '..\\', '%2e%2e', '%2e%2e%2f', '....//'
        ],
        'command_injection': [
            ';', '|', '&', '`', '$(', '${', 'curl ', 'wget ',
            'nc ', 'netcat ', 'ssh ', 'rm ', 'cat '
        ]
    }
    
    # Rate limiting thresholds
    FAILED_LOGIN_THRESHOLD = 5
    FAILED_REQUEST_THRESHOLD = 20
    TIME_WINDOW_MINUTES = 15
    
    def __init__(self, db: Session):
        self.db = db
    
    def log_security_event(self, 
                          event_type: str,
                          severity: str,
                          user_id: Optional[str] = None,
                          ip_address: Optional[str] = None,
                          user_agent: Optional[str] = None,
                          details: Optional[Dict[str, Any]] = None) -> AuditLog:
        """Log a security event to the audit log."""
        
        audit_log = AuditLog(
            actor_user_id=user_id,
            action=f"security.{event_type}",
            resource_type="security_event",
            details={
                "severity": severity,
                "ip_address": ip_address,
                "user_agent": user_agent,
                "event_details": details or {},
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
        )
        
        self.db.add(audit_log)
        self.db.commit()
        
        # Log to security logger
        logger.warning(
            f"Security event: {event_type} | Severity: {severity} | "
            f"User: {user_id} | IP: {ip_address} | Details: {details}"
        )
        
        return audit_log
    
    def detect_suspicious_input(self, 
                               input_data: str,
                               context: str,
                               user_id: Optional[str] = None,
                               ip_address: Optional[str] = None) -> bool:
        """Detect suspicious input patterns."""
        
        if not input_data:
            return False
        
        input_lower = input_data.lower()
        detected_threats = []
        
        # Check for various injection patterns
        for threat_type, patterns in self.SUSPICIOUS_PATTERNS.items():
            for pattern in patterns:
                if pattern.lower() in input_lower:
                    detected_threats.append(threat_type)
                    break
        
        if detected_threats:
            self.log_security_event(
                event_type="suspicious_input",
                severity="high",
                user_id=user_id,
                ip_address=ip_address,
                details={
                    "context": context,
                    "input_length": len(input_data),
                    "detected_threats": detected_threats,
                    "input_hash": hashlib.sha256(input_data.encode()).hexdigest()[:16]
                }
            )
            return True
        
        return False
    
    def check_brute_force(self, 
                         ip_address: str,
                         user_id: Optional[str] = None) -> bool:
        """Check for brute force attack patterns."""
        
        # Check failed login attempts
        failed_logins = self.db.query(AuditLog).filter(
            AuditLog.action == "auth.login_failed",
            AuditLog.details["ip_address"].as_string() == ip_address
        ).filter(
            AuditLog.created_at >= datetime.now(timezone.utc).replace(
                minute=0, second=0, microsecond=0
            )
        ).count()
        
        if failed_logins >= self.FAILED_LOGIN_THRESHOLD:
            self.log_security_event(
                event_type="brute_force_detected",
                severity="critical",
                user_id=user_id,
                ip_address=ip_address,
                details={
                    "failed_attempts": failed_logins,
                    "time_window_minutes": self.TIME_WINDOW_MINUTES
                }
            )
            return True
        
        return False
    
    def check_unusual_access_patterns(self, 
                                    user_id: str,
                                    ip_address: str,
                                    user_agent: str) -> bool:
        """Check for unusual access patterns for a user."""
        
        # Get recent access logs for this user
        recent_logs = self.db.query(AuditLog).filter(
            AuditLog.actor_user_id == user_id,
            AuditLog.created_at >= datetime.now(timezone.utc).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
        ).all()
        
        # Analyze IP addresses
        ip_addresses = set()
        user_agents = set()
        
        for log in recent_logs:
            if log.details and isinstance(log.details, dict):
                ip = log.details.get("ip_address")
                ua = log.details.get("user_agent")
                if ip:
                    ip_addresses.add(ip)
                if ua:
                    user_agents.add(ua)
        
        # Check for multiple IPs or user agents
        if len(ip_addresses) > 5:  # More than 5 different IPs in a day
            self.log_security_event(
                event_type="unusual_access_pattern",
                severity="medium",
                user_id=user_id,
                ip_address=ip_address,
                details={
                    "unique_ips": len(ip_addresses),
                    "unique_user_agents": len(user_agents),
                    "current_ip": ip_address
                }
            )
            return True
        
        return False
    
    def check_privilege_escalation_attempt(self,
                                          user_id: str,
                                          attempted_role: str,
                                          current_role: str,
                                          ip_address: str) -> bool:
        """Check for privilege escalation attempts."""
        
        if attempted_role != current_role:
            self.log_security_event(
                event_type="privilege_escalation_attempt",
                severity="high",
                user_id=user_id,
                ip_address=ip_address,
                details={
                    "current_role": current_role,
                    "attempted_role": attempted_role
                }
            )
            return True
        
        return False
    
    def audit_script_execution(self,
                              script_id: str,
                              user_id: str,
                              ip_address: str,
                              execution_result: str) -> None:
        """Audit script execution for security monitoring."""
        
        severity = "info"
        if execution_result == "failed":
            severity = "warning"
        elif "timeout" in execution_result.lower():
            severity = "medium"
        
        self.log_security_event(
            event_type="script_execution",
            severity=severity,
            user_id=user_id,
            ip_address=ip_address,
            details={
                "script_id": script_id,
                "execution_result": execution_result
            }
        )
    
    def get_security_summary(self, 
                            hours: int = 24) -> Dict[str, Any]:
        """Get security summary for the last N hours."""
        
        from datetime import timedelta
        
        cutoff_time = datetime.now(timezone.utc) - timedelta(hours=hours)
        
        # Get security events
        security_events = self.db.query(AuditLog).filter(
            AuditLog.action.like("security.%"),
            AuditLog.created_at >= cutoff_time
        ).all()
        
        # Categorize events
        summary = {
            "total_events": len(security_events),
            "critical_events": 0,
            "high_events": 0,
            "medium_events": 0,
            "low_events": 0,
            "event_types": {},
            "top_ips": {},
            "top_users": {}
        }
        
        for event in security_events:
            if event.details and isinstance(event.details, dict):
                severity = event.details.get("severity", "low")
                
                # Count by severity
                if severity == "critical":
                    summary["critical_events"] += 1
                elif severity == "high":
                    summary["high_events"] += 1
                elif severity == "medium":
                    summary["medium_events"] += 1
                else:
                    summary["low_events"] += 1
                
                # Count by event type
                event_type = event.action.replace("security.", "")
                summary["event_types"][event_type] = summary["event_types"].get(event_type, 0) + 1
                
                # Count by IP
                ip = event.details.get("ip_address", "unknown")
                summary["top_ips"][ip] = summary["top_ips"].get(ip, 0) + 1
                
                # Count by user
                if event.actor_user_id:
                    user = self.db.query(User).filter(User.id == event.actor_user_id).first()
                    user_identifier = user.email if user else event.actor_user_id
                    summary["top_users"][user_identifier] = summary["top_users"].get(user_identifier, 0) + 1
        
        # Sort top items
        summary["top_ips"] = dict(sorted(summary["top_ips"].items(), key=lambda x: x[1], reverse=True)[:10])
        summary["top_users"] = dict(sorted(summary["top_users"].items(), key=lambda x: x[1], reverse=True)[:10])
        
        return summary
    
    def cleanup_old_audit_logs(self, days: int = 90) -> int:
        """Clean up audit logs older than specified days."""
        
        from datetime import timedelta
        
        cutoff_date = datetime.now(timezone.utc) - timedelta(days=days)
        
        deleted_count = self.db.query(AuditLog).filter(
            AuditLog.created_at < cutoff_date
        ).delete()
        
        self.db.commit()
        
        logger.info(f"Cleaned up {deleted_count} old audit logs older than {days} days")
        
        return deleted_count
