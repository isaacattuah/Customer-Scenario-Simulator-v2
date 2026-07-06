#!/usr/bin/env bash
# deploy.sh — provision BigQuery + deploy the app to Cloud Run.
# Usage: ./infra/deploy.sh
# Requires: gcloud + bq authenticated with roles for Run, BigQuery, and Vertex AI.
set -euo pipefail

PROJECT_ID="${PROJECT_ID:-css-genai-capstone}"
REGION="${REGION:-us-east5}"
MODEL_ID="${MODEL_ID:-claude-sonnet-4-5@20250929}"
BQ_DATASET="${BQ_DATASET:-scenario_simulator}"
SERVICE="${SERVICE:-scenario-simulator}"
# Cloud Run region (Claude inference region can differ from the serving region).
RUN_REGION="${RUN_REGION:-us-central1}"

echo "==> Project: $PROJECT_ID | Run region: $RUN_REGION | Model region: $REGION"

echo "==> Enabling required APIs"
gcloud services enable run.googleapis.com bigquery.googleapis.com \
  aiplatform.googleapis.com cloudbuild.googleapis.com --project "$PROJECT_ID"

echo "==> Creating BigQuery dataset + tables + leaderboard view"
sed -e "s/\${PROJECT_ID}/$PROJECT_ID/g" -e "s/\${BQ_DATASET}/$BQ_DATASET/g" \
  infra/schema.sql | bq query --project_id="$PROJECT_ID" --use_legacy_sql=false

echo "==> Deploying to Cloud Run (source-based build)"
gcloud run deploy "$SERVICE" \
  --source . \
  --project "$PROJECT_ID" \
  --region "$RUN_REGION" \
  --allow-unauthenticated \
  --min-instances 0 \
  --memory 512Mi \
  --set-env-vars "PROJECT_ID=$PROJECT_ID,REGION=$REGION,MODEL_ID=$MODEL_ID,BQ_DATASET=$BQ_DATASET,BQ_ENABLED=true"

echo "==> Done. Service URL:"
gcloud run services describe "$SERVICE" --project "$PROJECT_ID" --region "$RUN_REGION" \
  --format 'value(status.url)'
