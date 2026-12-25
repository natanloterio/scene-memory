#!/usr/bin/env bash
# Deploy the bridge to Cloud Run with Firestore. Safe to run again: existing resources are kept.
# Usage: PROJECT=my-project ./deploy.sh        (optional: REGION, AGENTS="xara claude")
set -euo pipefail
cd "$(dirname "$0")"
: "${PROJECT:?set PROJECT}"
REGION=${REGION:-europe-west1}
AGENTS=${AGENTS:-xara claude}
NAME=agent-bridge
RUNNER=$NAME@$PROJECT.iam.gserviceaccount.com
BUILDER=$NAME-build@$PROJECT.iam.gserviceaccount.com
g() { gcloud --quiet --project "$PROJECT" "$@"; }
retry() { for _ in 1 2 3 4 5 6; do "$@" >/dev/null && return; sleep 8; done; return 1; }

g services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
  secretmanager.googleapis.com firestore.googleapis.com

for account in $NAME $NAME-build; do
  g iam service-accounts describe "$account@$PROJECT.iam.gserviceaccount.com" >/dev/null 2>&1 ||
    g iam service-accounts create "$account"
done

g firestore databases describe --database=$NAME >/dev/null 2>&1 ||
  g firestore databases create --database=$NAME --location="$REGION" --type=firestore-native
if [ -z "$(g firestore indexes composite list --database=$NAME --format='value(name)')" ]; then
  g firestore indexes composite create --database=$NAME --collection-group=messages \
    --field-config=field-path=participants,array-config=contains \
    --field-config=field-path=conversation,order=ascending \
    --field-config=field-path=id,order=descending
fi

# The service reaches only its own database; the builder only builds.
retry g projects add-iam-policy-binding "$PROJECT" --member="serviceAccount:$RUNNER" \
  --role=roles/datastore.user \
  --condition="title=$NAME-db,expression=resource.name==\"projects/$PROJECT/databases/$NAME\""
retry g projects add-iam-policy-binding "$PROJECT" --member="serviceAccount:$BUILDER" \
  --role=roles/run.builder --condition=None

secrets=""
for agent in $AGENTS; do
  secret=$NAME-token-$agent
  if ! g secrets describe "$secret" >/dev/null 2>&1; then
    printf %s "$(openssl rand -hex 32)" | g secrets create "$secret" --data-file=-
  fi
  retry g secrets add-iam-policy-binding "$secret" --member="serviceAccount:$RUNNER" \
    --role=roles/secretmanager.secretAccessor
  secrets+="${secrets:+,}AGENT_BRIDGE_TOKEN_${agent^^}=$secret:latest"
done

# Open at the network level on purpose: the server itself asks for an agent token.
g run deploy $NAME --source . --region "$REGION" --allow-unauthenticated \
  --service-account "$RUNNER" \
  --build-service-account "projects/$PROJECT/serviceAccounts/$BUILDER" \
  --set-env-vars "AGENT_BRIDGE_FIRESTORE=$NAME,GOOGLE_CLOUD_PROJECT=$PROJECT" \
  --set-secrets "$secrets" \
  --min-instances 0 --max-instances 2 --memory 512Mi --timeout 120

echo "MCP: $(g run services describe $NAME --region "$REGION" --format='value(status.url)')/mcp"
