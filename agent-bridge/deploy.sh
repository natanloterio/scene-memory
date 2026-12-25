#!/usr/bin/env bash
# Deploy the bridge to Cloud Run with Firestore. Safe to run again: existing resources are kept.
# Usage: PROJECT=my-project GOOGLE_CLIENT_ID=... ./deploy.sh
# Optional: REGION, AGENTS="xara,claude", OWNER (default: your gcloud account), and
# INVOKER_CHECK=off when an organization policy forbids allUsers and you may make an exception.
# The Google client secret must be in the secret agent-bridge-google-secret.
set -euo pipefail
cd "$(dirname "$0")"
: "${PROJECT:?set PROJECT}"
REGION=${REGION:-europe-west1}
: "${GOOGLE_CLIENT_ID:?set GOOGLE_CLIENT_ID (see README)}"
AGENTS=${AGENTS:-xara,claude}
OWNER=${OWNER:-$(gcloud config get-value account 2>/dev/null)}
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

g firestore fields ttls update expires_at --database=$NAME --collection-group=auth \
  --enable-ttl --async >/dev/null

SECRET=$NAME-google-secret
g secrets describe $SECRET >/dev/null 2>&1 || g secrets create $SECRET
retry g secrets add-iam-policy-binding $SECRET --member="serviceAccount:$RUNNER" \
  --role=roles/secretmanager.secretAccessor
if ! g secrets versions describe latest --secret=$SECRET >/dev/null 2>&1; then
  echo "Add the Google client secret as a version of $SECRET, then run this again." >&2
  exit 1
fi

NUMBER=$(g projects describe "$PROJECT" --format='value(projectNumber)')
URL=https://$NAME-$NUMBER.$REGION.run.app

# Open at the network level on purpose: the server itself asks for an OAuth token.
access=--allow-unauthenticated
[ "${INVOKER_CHECK:-on}" = off ] && access=--no-invoker-iam-check
# ^|^ makes | the separator, because AGENTS has commas.
g run deploy $NAME --source . --region "$REGION" $access \
  --service-account "$RUNNER" \
  --build-service-account "projects/$PROJECT/serviceAccounts/$BUILDER" \
  --set-env-vars "^|^AGENT_BRIDGE_FIRESTORE=$NAME|GOOGLE_CLOUD_PROJECT=$PROJECT|\
AGENT_BRIDGE_URL=$URL|AGENT_BRIDGE_OWNER=$OWNER|AGENT_BRIDGE_AGENTS=$AGENTS|\
GOOGLE_CLIENT_ID=$GOOGLE_CLIENT_ID" \
  --set-secrets "GOOGLE_CLIENT_SECRET=$SECRET:latest" \
  --min-instances 0 --max-instances 2 --memory 512Mi --timeout 120

echo "MCP: $URL/mcp"
