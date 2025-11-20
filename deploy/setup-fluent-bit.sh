#!/bin/bash
# Fluent Bit configuration for collecting all Docker container logs and sending to Loki
# This script sets up Fluent Bit as a sidecar or standalone service

# Create fluent-bit configuration directory
mkdir -p /fluent-bit/etc

# Create main fluent-bit configuration
cat > /fluent-bit/etc/fluent-bit.conf << 'EOF'
[SERVICE]
    Flush         5
    Log_Level     info
    Daemon        off
    Parsers_File  parsers.conf
    HTTP_Server   On
    HTTP_Listen   0.0.0.0
    HTTP_Port     2020

[INPUT]
    Name              tail
    Path              /var/lib/docker/containers/*/*.log
    Parser            docker
    Tag               docker.*
    Refresh_Interval  5
    Mem_Buf_Limit     50MB
    Skip_Long_Lines   On

[INPUT]
    Name              systemd
    Tag               systemd.*
    Systemd_Filter    _SYSTEMD_UNIT=docker.service
    Systemd_Filter    _SYSTEMD_UNIT=kubelet.service

[FILTER]
    Name                modify
    Match               docker.*
    Add                 host ${HOSTNAME}
    Add                 environment script-scheduler

[FILTER]
    Name                parser
    Match               docker.*
    Key_Name            log
    Parser              docker
    Reserve_Data        On

[FILTER]
    Name                kubernetes
    Match               docker.*
    Kube_URL            https://kubernetes.default.svc:443
    Kube_CA_File        /var/run/secrets/kubernetes.io/serviceaccount/ca.crt
    Kube_Token_File     /var/run/secrets/kubernetes.io/serviceaccount/token
    Kube_Tag_Prefix     docker.var.log.containers.
    Merge_Log           On
    Keep_Log            Off
    K8S-Logging.Parser  On
    K8S-Logging.Exclude On

[OUTPUT]
    Name  loki
    Match *
    Host  loki
    Port  3100
    Labels job=fluent-bit,environment=${ENVIRONMENT:-production}
    Remove_keys log,stream
    Line_format json
    Tenant_id script-scheduler
EOF

# Create parser configuration
cat > /fluent-bit/etc/parsers.conf << 'EOF'
[PARSER]
    Name        docker
    Format      json
    Time_Key    time
    Time_Format %Y-%m-%dT%H:%M:%S.%L
    Time_Keep   On
    # Docker logs come in a format like:
    # {"log":"message","stream":"stdout","time":"2023-01-01T12:00:00.000000000Z"}

[PARSER]
    Name        syslog
    Format      regex
    Regex       ^(?<time>[^ ]* [^ ]* [^ ]*) (?<host>[^ ]*) (?<ident>[a-zA-Z0-9_\/\.\-]*)(?:\[(?<pid>[0-9]+)\])?(?:[^\:]*\:)? *(?<message>.*)$
    Time_Key    time
    Time_Format %b %d %H:%M:%S
    Time_Keep   On
EOF

echo "Fluent Bit configuration created successfully"
echo "To start Fluent Bit, run:"
echo "fluent-bit -c /fluent-bit/etc/fluent-bit.conf"

# Example Docker Compose service for Fluent Bit
cat << 'EOF2'

# Add this service to your docker-compose.yml to collect all container logs:

  fluent-bit:
    image: fluent/fluent-bit:2.2
    container_name: script-scheduler-fluent-bit
    privileged: true
    volumes:
      - /var/lib/docker/containers:/var/lib/docker/containers:ro
      - /var/log:/var/log:ro
      - ./fluent-bit/etc:/fluent-bit/etc:ro
    environment:
      - HOSTNAME=${HOSTNAME:-localhost}
      - ENVIRONMENT=${APP_ENV:-production}
    ports:
      - "2020:2020"
    depends_on:
      - loki
    networks:
      - script-scheduler-network
    restart: unless-stopped
    labels:
      - "com.docker.compose.project=script-scheduler"
      - "component=logging"

EOF2
