#!/bin/sh
# stampa 배포: gcloud 전역 기본 프로젝트와 무관하게 항상 이 대상으로 배포
set -e
cd "$(dirname "$0")"
exec gcloud run deploy stampa --source . --project stampa-517312 --region us-central1 "$@"
