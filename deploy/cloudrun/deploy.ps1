# Build and deploy the online demo to Google Cloud Run (see README.md in this folder).
# Idempotent: re-run it to ship a new version. Needs the gcloud CLI, signed in
# (gcloud auth login), and the four secrets described in README.md.
#
#   .\deploy\cloudrun\deploy.ps1 -Project my-gcp-project
param(
    [Parameter(Mandatory = $true)][string]$Project,
    [string]$Region = "asia-southeast1",
    [string]$Service = "v2t-demo",
    [string]$Repo = "v2t",
    # OpenAI-compatible SLM endpoint and model, and the ASR API model: the KPI benchmark pick
    # (eval/results/2026-12-08-kpi-benchmark.md, ADR 0011)
    [string]$SlmBaseUrl = "https://api.openai.com/v1",
    [string]$SlmModel = "gpt-6-luna",
    [string]$SlmReasoningEffort = "low",
    [string]$AsrCloudModel = "scribe_v2_medical",
    # Google Form (or any page) where testers leave feedback; empty hides the button
    [string]$FeedbackUrl = "",
    [switch]$SkipBuild
)
$ErrorActionPreference = "Stop"

function Invoke-Gcloud {
    & gcloud @args
    if ($LASTEXITCODE -ne 0) { throw "gcloud $($args -join ' ') failed ($LASTEXITCODE)" }
}

$secrets = @{
    "V2T_SLM_API_KEY"  = "v2t-slm-api-key"
    "V2T_ASR_CLOUD_API_KEY" = "v2t-asr-cloud-api-key"
    "V2T_DATABASE_URL" = "v2t-database-url"
    "V2T_SIGNUP_CODE"  = "v2t-signup-code"
}

Invoke-Gcloud config set project $Project --quiet
Invoke-Gcloud services enable run.googleapis.com artifactregistry.googleapis.com `
    cloudbuild.googleapis.com secretmanager.googleapis.com --quiet

foreach ($name in $secrets.Values) {
    & gcloud secrets describe $name --format "value(name)" *> $null
    if ($LASTEXITCODE -ne 0) {
        throw "Secret $name is missing; create it first (deploy/cloudrun/README.md, step 3)"
    }
}

& gcloud artifacts repositories describe $Repo --location $Region *> $null
if ($LASTEXITCODE -ne 0) {
    Invoke-Gcloud artifacts repositories create $Repo --repository-format docker `
        --location $Region --description "Voice2TI-RADS demo images" --quiet
}

$tag = (git rev-parse --short HEAD).Trim()
if ((git status --porcelain).Length -gt 0) { $tag = "$tag-dirty" }
$image = "$Region-docker.pkg.dev/$Project/$Repo/${Service}:$tag"

if (-not $SkipBuild) {
    Invoke-Gcloud builds submit --config deploy/cloudrun/cloudbuild.yaml `
        --substitutions "_IMAGE=$image" .
}

# the service runs as the default compute service account; it only needs to read the secrets
$number = (& gcloud projects describe $Project --format "value(projectNumber)").Trim()
$account = "$number-compute@developer.gserviceaccount.com"
foreach ($name in $secrets.Values) {
    Invoke-Gcloud secrets add-iam-policy-binding $name --member "serviceAccount:$account" `
        --role roles/secretmanager.secretAccessor --quiet *> $null
}

$envVars = @(
    "V2T_ENV=prod",
    "V2T_AUTH_COOKIE_SECURE=true",
    "V2T_SLM_BACKEND=openai",
    "V2T_SLM_BASE_URL=$SlmBaseUrl",
    "V2T_SLM_MODEL=$SlmModel",
    "V2T_SLM_REASONING_EFFORT=$SlmReasoningEffort",
    "V2T_SLM_TIMEOUT_S=60",
    "V2T_ASR_MODES=fast,accurate",
    "V2T_ASR_DEFAULT_ENGINE=accurate",
    "V2T_ASR_CLOUD_MODEL=$AsrCloudModel",
    "V2T_SEED_DEMO=true",
    "V2T_PATIENT_REGISTRATION=true",
    "V2T_DEMO_MODE=true",
    "V2T_CONSENT_NOTICE=cloud_demo",
    "V2T_FEEDBACK_URL=$FeedbackUrl"
) -join "@"
$secretRefs = ($secrets.GetEnumerator() | ForEach-Object { "$($_.Key)=$($_.Value):latest" }) -join ","

# One instance at most: login throttling, the SLM queue and dictation sessions live in memory.
# No CPU throttling: the model preload and the SLM reading run outside requests.
# Scales to zero when idle, so an unused week costs nothing.
Invoke-Gcloud run deploy $Service --image $image --region $Region --allow-unauthenticated `
    --cpu 2 --memory 4Gi --min-instances 0 --max-instances 1 --concurrency 40 `
    --timeout 3600 --no-cpu-throttling --cpu-boost --session-affinity `
    --execution-environment gen2 `
    --set-env-vars "^@^$envVars" --set-secrets $secretRefs --quiet

Invoke-Gcloud run services describe $Service --region $Region --format "value(status.url)"
