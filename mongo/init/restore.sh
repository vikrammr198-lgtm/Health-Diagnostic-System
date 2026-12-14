#!/bin/bash
set -euo pipefail

if [ -d /mongo-dump/health_system ]; then
  mongorestore --db "${MONGO_INITDB_DATABASE:-health_system}" /mongo-dump/health_system
fi
