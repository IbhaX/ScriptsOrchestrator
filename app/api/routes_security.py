"""Security monitoring and audit API endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from typing import List, Optional, Dict, Any
from app.db.session import get_db
from app.db.models.user import User
from app.auth.deps import get_current_user
from app.auth.rbac import Role, require_role
from app.services.security_audit import SecurityAuditService
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/security-summary")
def get_security_summary(
    hours: int = Query(24, ge=1, le=168),  # 1 hour to 1 week
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(Role.admin)),
) -> Dict[str, Any]:
    """Get security events summary for monitoring dashboard."""
    try:
        security_service = SecurityAuditService(db)
        summary = security_service.get_security_summary(hours)
        
        return {
            "success": True,
            "data": summary,
            "meta": {
                "hours_analyzed": hours,
                "generated_at": datetime.utcnow().isoformat(),
                "generated_by": current_user.email
            }
        }
    except Exception as e:
        logger.error(f"Failed to generate security summary: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate security summary"
        )


@router.get("/threat-indicators")
def get_threat_indicators(
    hours: int = Query(24, ge=1, le=168),
    severity: Optional[str] = Query(None, regex="^(low|medium|high|critical)$"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(Role.admin)),
) -> Dict[str, Any]:
    """Get detailed threat indicators and patterns."""
    try:
        from app.db.models.audit_log import AuditLog
        
        # Build query for security events
        query = db.query(AuditLog).filter(
            AuditLog.action.like("security.%"),
            AuditLog.created_at >= datetime.utcnow() - timedelta(hours=hours)
        )
        
        # Filter by severity if specified
        if severity:
            query = query.filter(
                AuditLog.details["severity"].as_string() == severity
            )
        
        # Get recent events
        events = query.order_by(AuditLog.created_at.desc()).limit(100).all()
        
        # Analyze patterns
        threat_data = {
            "total_events": len(events),
            "severity_distribution": {},
            "event_types": {},
            "top_source_ips": {},
            "affected_users": {},
            "recent_events": []
        }
        
        for event in events:
            if event.details and isinstance(event.details, dict):
                # Severity distribution
                event_severity = event.details.get("severity", "unknown")
                threat_data["severity_distribution"][event_severity] = threat_data["severity_distribution"].get(event_severity, 0) + 1
                
                # Event types
                event_type = event.action.replace("security.", "")
                threat_data["event_types"][event_type] = threat_data["event_types"].get(event_type, 0) + 1
                
                # Source IPs
                ip = event.details.get("ip_address", "unknown")
                threat_data["top_source_ips"][ip] = threat_data["top_source_ips"].get(ip, 0) + 1
                
                # Affected users
                if event.actor_user_id:
                    user = db.query(User).filter(User.id == event.actor_user_id).first()
                    user_id = user.email if user else event.actor_user_id
                    threat_data["affected_users"][user_id] = threat_data["affected_users"].get(user_id, 0) + 1
                
                # Recent events (last 20)
                if len(threat_data["recent_events"]) < 20:
                    threat_data["recent_events"].append({
                        "timestamp": event.created_at.isoformat(),
                        "event_type": event_type,
                        "severity": event_severity,
                        "ip_address": ip,
                        "user_id": str(event.actor_user_id) if event.actor_user_id else None,
                        "details": event.details.get("event_details", {})
                    })
        
        # Sort and limit results
        threat_data["top_source_ips"] = dict(sorted(threat_data["top_source_ips"].items(), key=lambda x: x[1], reverse=True)[:10])
        threat_data["affected_users"] = dict(sorted(threat_data["affected_users"].items(), key=lambda x: x[1], reverse=True)[:10])
        
        return {
            "success": True,
            "data": threat_data,
            "meta": {
                "hours_analyzed": hours,
                "severity_filter": severity,
                "generated_at": datetime.utcnow().isoformat()
            }
        }
        
    except Exception as e:
        logger.error(f"Failed to get threat indicators: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve threat indicators"
        )


@router.post("/cleanup-audit-logs")
def cleanup_audit_logs(
    days: int = Query(90, ge=30, le=365),  # 30 days to 1 year
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(Role.admin)),
) -> Dict[str, Any]:
    """Clean up old audit logs (admin only)."""
    try:
        security_service = SecurityAuditService(db)
        deleted_count = security_service.cleanup_old_audit_logs(days)
        
        logger.info(f"Audit log cleanup initiated by {current_user.email}: {deleted_count} logs deleted")
        
        return {
            "success": True,
            "data": {
                "deleted_count": deleted_count,
                "retention_days": days,
                "cleanup_date": datetime.utcnow().isoformat(),
                "initiated_by": current_user.email
            }
        }
        
    except Exception as e:
        logger.error(f"Failed to cleanup audit logs: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to cleanup audit logs"
        )


@router.get("/security-metrics")
def get_security_metrics(
    days: int = Query(7, ge=1, le=30),  # 1 day to 30 days
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(Role.admin)),
) -> Dict[str, Any]:
    """Get detailed security metrics for analysis."""
    try:
        from app.db.models.audit_log import AuditLog
        from sqlalchemy import func
        
        cutoff_date = datetime.utcnow() - timedelta(days=days)
        
        # Get daily security event counts
        daily_counts = db.query(
            func.date(AuditLog.created_at).label('date'),
            func.count(AuditLog.id).label('count')
        ).filter(
            AuditLog.action.like("security.%"),
            AuditLog.created_at >= cutoff_date
        ).group_by(
            func.date(AuditLog.created_at)
        ).order_by('date').all()
        
        # Get severity breakdown
        severity_breakdown = db.query(
            AuditLog.details["severity"].as_string().label('severity'),
            func.count(AuditLog.id).label('count')
        ).filter(
            AuditLog.action.like("security.%"),
            AuditLog.created_at >= cutoff_date
        ).group_by(
            AuditLog.details["severity"].as_string()
        ).all()
        
        # Get top event types
        top_events = db.query(
            func.replace(AuditLog.action, 'security.', '').label('event_type'),
            func.count(AuditLog.id).label('count')
        ).filter(
            AuditLog.action.like("security.%"),
            AuditLog.created_at >= cutoff_date
        ).group_by(
            func.replace(AuditLog.action, 'security.', '')
        ).order_by(
            func.count(AuditLog.id).desc()
        ).limit(10).all()
        
        metrics = {
            "daily_trends": [
                {"date": str(date), "count": count} 
                for date, count in daily_counts
            ],
            "severity_breakdown": [
                {"severity": severity, "count": count} 
                for severity, count in severity_breakdown
            ],
            "top_event_types": [
                {"event_type": event_type, "count": count} 
                for event_type, count in top_events
            ],
            "analysis_period": {
                "start_date": cutoff_date.isoformat(),
                "end_date": datetime.utcnow().isoformat(),
                "days": days
            }
        }
        
        return {
            "success": True,
            "data": metrics,
            "meta": {
                "generated_at": datetime.utcnow().isoformat(),
                "generated_by": current_user.email
            }
        }
        
    except Exception as e:
        logger.error(f"Failed to get security metrics: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve security metrics"
        )
