# Thumbnail Signal — AWS Execution (`mmdcv2` via profile `mmdc`) & Local App Setup

> **Archived.** This one-off AWS execution plan is complete and is not the
> current deployment guide. Use `../../../DEPLOY.md`.

Definitive execution plan for **Thumbnail Signal** (Spec v3.2) using a temporary AWS EC2 instance named `mmdcv2` via AWS profile `mmdc`, full catalog dataset (~50k–70k videos), local artifact syncing, and zero-cost resource termination.

---

## 📌 Key Configuration & Saved Location

- **AWS Profile**: `mmdc` (`Account: 349762920349`)
- **EC2 Instance Tag Name**: `mmdcv2`
- **YouTube API Key**: Configured in local `.env` (`youtube_api_key`)
- **Dataset Target**: **Full Target Catalog (~50,000 to 70,000 videos across 750 channels as per Spec §2.4)**
- **Plan File Location**: Archived here after the one-off run completed.

---

## 💰 Transparent AWS Cost Breakdown (No Hidden Costs)

| Item | Details | Estimated Cost |
|---|---|---|
| **EC2 Compute** | `c6i.xlarge` or `t3.xlarge` (4 vCPU, 16 GB RAM) for ~2–3 hours | ~$0.50 |
| **EBS Storage** | 60 GB `gp3` SSD volume for ~3 hours (deleted on termination) | ~$0.02 |
| **Data Ingress (Inbound)** | Downloading YouTube thumbnails & HF model weights into EC2 | **$0.00 (FREE)** |
| **Data Egress (Outbound)** | Syncing ~1-2 GB trained models & reports back to your Mac | **$0.00** (covered by AWS 100 GB/mo free egress) or max ~$0.18 |
| **Total Estimated Cost** | Complete full-dataset run | **~$0.50 – $0.70 total** |

---

## 🏗️ Architecture & Workflow

```
1. Local Mac                  2. AWS EC2 (`mmdcv2` via `mmdc`)   3. Local Mac
+------------------------+   +------------------------------+   +--------------------------+
| Read `.env` API Key    |-->| Launch `mmdcv2` EC2 instance |-->| Sync back `artifacts/`   |
| Prepare project files  |   | Run `make autonomous` pipeline|   | & `.state/run.db`        |
+------------------------+   | Full catalog (~50k-70k vids) |   | Run app on localhost:3000|
                             +------------------------------+   | Terminate EC2 ($0 bill)  |
                                                                +--------------------------+
```

---

## 🛠️ Step-by-Step Execution Plan

### Step 1: AWS EC2 (`mmdcv2`) Provisioning via `mmdc` Profile
- Launch EC2 instance with `aws --profile mmdc`:
  - **Profile**: `mmdc`
  - **Name Tag**: `mmdcv2`
  - **Type**: `t3.xlarge` or `c6i.xlarge` (4 vCPU, 16 GB RAM)
  - **Storage**: 60 GB `gp3` EBS volume (auto-delete on termination)
  - **OS**: Ubuntu 24.04 LTS

### Step 2: Code Upload & Environment Initialization
- Sync codebase and `.env` to EC2.
- Set up Python 3.12, Node.js 22, pnpm, uv, Docker.

### Step 3: Pipeline Execution
- Run `make doctor` -> `make bootstrap` -> `make autonomous`.
- Target: Full catalog targets (750 channels, ~50,000–70,000 videos).
- Extract CLIP vision & E5 text embeddings, train models, and run release gates.

### Step 4: Artifact Sync & EC2 Termination
- Sync `artifacts/` (trained models, reports, metrics) and `.state/run.db` back to local Mac.
- Terminate EC2 instance `mmdcv2` with `aws --profile mmdc terminate-instances` and delete attached EBS volume ($0 ongoing bill).

### Step 5: Local Execution
- Launch FastAPI service and Next.js web application locally on `http://localhost:3000`.
