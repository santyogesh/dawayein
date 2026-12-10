#!/usr/bin/env bash
# Nightly logical backup to S3-compatible storage. Run from cron or a scheduled ECS task.
# Managed Postgres (RDS) should ALSO have automated snapshots + PITR (7-35 days) enabled.
set -euo pipefail
: "${DATABASE_URL:?postgres://...}" "${BACKUP_BUCKET:?s3://bucket/prefix}"
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
pg_dump --format=custom --no-owner "$DATABASE_URL" | gzip > "/tmp/dawayein-$STAMP.dump.gz"
aws s3 cp "/tmp/dawayein-$STAMP.dump.gz" "$BACKUP_BUCKET/dawayein-$STAMP.dump.gz" --sse AES256
rm "/tmp/dawayein-$STAMP.dump.gz"
# Restore drill (monthly): gunzip -c file | pg_restore --clean --no-owner -d "$RESTORE_URL"
