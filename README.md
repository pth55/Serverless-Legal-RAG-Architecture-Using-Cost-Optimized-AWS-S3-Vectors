# LegalMind AI

A conversational AI web app for querying Indian legal case documents using **AWS Bedrock Knowledge Base** and **Claude Opus 4.5**. Ask natural-language questions and get cited, grounded answers pulled directly from your legal document corpus — no hallucinations, every answer backed by a source.

**Stack:** FastAPI · Uvicorn · AWS Bedrock (RAG) · Vanilla JS (zero build step) · EC2

---

## Table of Contents

1. [Architecture](#architecture)
2. [Prerequisites](#prerequisites)
3. [Step 1 — Create the IAM Role for EC2](#step-1--create-the-iam-role-for-ec2)
4. [Step 2 — Launch and Configure EC2](#step-2--launch-and-configure-ec2)
5. [Step 3 — Attach the IAM Role to EC2](#step-3--attach-the-iam-role-to-ec2)
6. [Step 4 — Deploy Code from GitHub](#step-4--deploy-code-from-github)
7. [Step 5 — Install Dependencies](#step-5--install-dependencies)
8. [Step 6 — Configure Environment](#step-6--configure-environment)
9. [Step 7 — Run the App](#step-7--run-the-app)
10. [Step 8 — Keep It Running (systemd)](#step-8--keep-it-running-systemd)
11. [API Reference](#api-reference)
12. [Configuration Reference](#configuration-reference)

---

## Architecture

```
Browser
  │
  ▼
EC2 (FastAPI + Uvicorn :8000)
  │   IAM Role (no hardcoded keys)
  ▼
AWS Bedrock — RetrieveAndGenerate API
  │
  ├── Knowledge Base (GAZQASBIDP)  ◄── S3 (legal PDFs / case documents)
  └── Claude Opus 4.5 Foundation Model
```

- The EC2 instance uses an **IAM instance role** — no AWS access keys are ever stored on the server.
- `boto3` picks up credentials automatically via the instance metadata endpoint.
- All config lives in `.env` — swap KB ID or model ARN there, restart, done.

---

## Prerequisites

| What | Details |
|------|---------|
| AWS account | With Bedrock enabled in `us-east-1` |
| Bedrock Knowledge Base | Already created and synced with your documents |
| EC2 key pair | `.pem` file for SSH access |
| GitHub repo | This project pushed to your repo |
| Python | 3.10+ on the EC2 instance |

---

## Step 1 — Create the IAM Role for EC2

This role lets the EC2 instance call Bedrock without any hardcoded credentials.

### 1.1 Open IAM

1. Go to **AWS Console → IAM → Roles → Create role**
2. **Trusted entity type:** AWS service
3. **Use case:** EC2
4. Click **Next**

### 1.2 Attach Permissions

Search for and attach these policies:

| Policy | Why |
|--------|-----|
| `AmazonBedrockFullAccess` | Required to call `RetrieveAndGenerate` on the Knowledge Base |

> **Minimum permissions alternative** — if you want least-privilege, create a custom inline policy instead:
>
> ```json
> {
>   "Version": "2012-10-17",
>   "Statement": [
>     {
>       "Effect": "Allow",
>       "Action": [
>         "bedrock:RetrieveAndGenerate",
>         "bedrock:Retrieve",
>         "bedrock:InvokeModel"
>       ],
>       "Resource": "*"
>     }
>   ]
> }
> ```

### 1.3 Name and Create

- **Role name:** `LegalMindEC2Role` (or any name you'll remember)
- Click **Create role**

---

## Step 2 — Launch and Configure EC2

### 2.1 Launch Instance

1. Go to **EC2 → Instances → Launch instances**
2. Choose settings:

| Setting | Recommended value |
|---------|------------------|
| AMI | **Amazon Linux 2023** (or Ubuntu 22.04 LTS) |
| Instance type | `t3.small` (minimum) · `t3.medium` for production |
| Key pair | Select your existing `.pem` key pair |
| Storage | 20 GB gp3 (default is fine) |

### 2.2 Configure Security Group

Under **Network settings → Edit**, add these inbound rules:

| Type | Protocol | Port | Source |
|------|----------|------|--------|
| SSH | TCP | 22 | Your IP (My IP) |
| Custom TCP | TCP | 8000 | `0.0.0.0/0` (or your IP for restricted access) |

> If you plan to put a load balancer or Nginx in front, port 80/443 instead of 8000.

3. Click **Launch instance**

---

## Step 3 — Attach the IAM Role to EC2

You can do this during launch or after:

**During launch:**
- Under **Advanced details → IAM instance profile**, select `LegalMindEC2Role`

**After launch (existing instance):**
1. Go to **EC2 → Instances**, select your instance
2. Click **Actions → Security → Modify IAM role**
3. Select `LegalMindEC2Role`
4. Click **Update IAM role**

> The role takes effect immediately — no restart needed.

**Verify the role is attached (from inside EC2):**
```bash
curl http://169.254.169.254/latest/meta-data/iam/security-credentials/
# Should print your role name: LegalMindEC2Role
```

---

## Step 4 — Deploy Code from GitHub

### 4.1 SSH into EC2

```bash
# Replace with your actual key path and EC2 public IP
ssh -i "your-key.pem" ec2-user@<EC2_PUBLIC_IP>

# For Ubuntu AMI use: ubuntu@<EC2_PUBLIC_IP>
```

### 4.2 Install Git

```bash
# Amazon Linux 2023
sudo dnf install git -y

# Ubuntu
sudo apt update && sudo apt install git -y
```

### 4.3 Clone Your Repository

```bash
cd ~
git clone https://github.com/<your-username>/<your-repo-name>.git
cd <your-repo-name>
```

> If your repo is private, either use a GitHub Personal Access Token or set up an SSH deploy key.
>
> **With PAT:**
> ```bash
> git clone https://<your-pat>@github.com/<username>/<repo>.git
> ```

---

## Step 5 — Install Dependencies

### 5.1 Install Python 3

```bash
# Amazon Linux 2023 (Python 3.11 comes pre-installed, verify with:)
python3 --version

# If missing:
sudo dnf install python3 python3-pip -y

# Ubuntu
sudo apt install python3 python3-pip python3-venv -y
```

### 5.2 Create a Virtual Environment

```bash
cd ~/legal_rag        # or your repo folder name
python3 -m venv venv
source venv/bin/activate
```

### 5.3 Install Python Packages

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

This installs:
- `fastapi` — web framework
- `uvicorn[standard]` — ASGI server
- `boto3` — AWS SDK (Bedrock calls)
- `pydantic` — request validation
- `python-dotenv` — `.env` file loading

---

## Step 6 — Configure Environment

```bash
cp .env.example .env
nano .env          # or: vim .env
```

Update the values:

```env
AWS_REGION=us-east-1

KB_ID=GAZQASBIDP
KB_DATA_SOURCE_ID=R3EFMN1I2M

MODEL_ARN=arn:aws:bedrock:us-east-1::foundation-model/anthropic.claude-opus-4-5-20251101-v1:0

NUM_RESULTS=5

HOST=0.0.0.0
PORT=8000

APP_NAME=LegalMind AI
```

> Since the EC2 instance role handles AWS auth, you do **not** need `AWS_ACCESS_KEY_ID` or `AWS_SECRET_ACCESS_KEY` here.

---

## Step 7 — Run the App

### Quick test run

```bash
source venv/bin/activate   # if not already active
uvicorn app:app --host 0.0.0.0 --port 8000
```

Open in browser: `http://<EC2_PUBLIC_IP>:8000`

Health check: `http://<EC2_PUBLIC_IP>:8000/health`

---

## Step 8 — Keep It Running (systemd)

Running in a terminal dies when you disconnect. Use systemd to run as a background service that auto-restarts on reboot.

### 8.1 Create the service file

```bash
sudo nano /etc/systemd/system/legalmind.service
```

Paste this (update paths if your username or folder name differs):

```ini
[Unit]
Description=LegalMind AI — FastAPI server
After=network.target

[Service]
User=ec2-user
WorkingDirectory=/home/ec2-user/legal_rag
ExecStart=/home/ec2-user/legal_rag/venv/bin/uvicorn app:app --host 0.0.0.0 --port 8000
Restart=always
RestartSec=5
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
```

> For Ubuntu, change `User=ec2-user` to `User=ubuntu` and update paths accordingly.

### 8.2 Enable and start

```bash
sudo systemctl daemon-reload
sudo systemctl enable legalmind
sudo systemctl start legalmind
```

### 8.3 Check status

```bash
sudo systemctl status legalmind

# View live logs
sudo journalctl -u legalmind -f
```

### Useful service commands

```bash
sudo systemctl stop legalmind       # stop
sudo systemctl restart legalmind    # restart after code/config changes
sudo systemctl disable legalmind    # remove from autostart
```

---

## Updating the Code

When you push changes to GitHub and want to pull them onto EC2:

```bash
ssh -i "your-key.pem" ec2-user@<EC2_PUBLIC_IP>
cd ~/legal_rag
git pull origin main
source venv/bin/activate
pip install -r requirements.txt     # only needed if requirements changed
sudo systemctl restart legalmind
```

---

## API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/` | Serves the chat UI |
| `GET` | `/health` | Health check — returns region, KB ID, status |
| `GET` | `/api/config` | Non-sensitive config for the frontend |
| `POST` | `/api/chat` | Query the Bedrock Knowledge Base |

### POST /api/chat

**Request body:**
```json
{
  "query": "What is the judgment in the Kesavananda Bharati case?",
  "session_id": "optional-session-id-for-multi-turn"
}
```

**Response:**
```json
{
  "answer": "...",
  "citations": [
    {
      "source_name": "Kesavananda Bharati Case",
      "source_file": "kesavananda-bharati.pdf",
      "source_uri": "s3://your-bucket/kesavananda-bharati.pdf",
      "excerpt": "...",
      "metadata": {}
    }
  ],
  "session_id": "abc-123",
  "total_citations": 1
}
```

---

## Configuration Reference

All settings live in `.env` (copied from `.env.example`):

| Variable | Default | Description |
|----------|---------|-------------|
| `AWS_REGION` | `us-east-1` | AWS region for Bedrock |
| `KB_ID` | `GAZQASBIDP` | Bedrock Knowledge Base ID |
| `KB_DATA_SOURCE_ID` | `R3EFMN1I2M` | Knowledge Base data source ID |
| `MODEL_ARN` | Claude Opus 4.5 ARN | Full ARN of the foundation model |
| `NUM_RESULTS` | `5` | Number of source docs retrieved per query (1–20) |
| `HOST` | `0.0.0.0` | Server bind address |
| `PORT` | `8000` | Server port |
| `APP_NAME` | `LegalMind AI` | Display name in UI and API responses |

**To switch to a different KB or model:** edit `KB_ID` and `MODEL_ARN` in `.env`, then `sudo systemctl restart legalmind`. No code changes needed.

---

## Project Structure

```
legal_rag/
├── app.py              # FastAPI app — all routes and Bedrock integration
├── config.py           # Loads settings from .env
├── requirements.txt    # Python dependencies
├── .env.example        # Template — copy to .env and fill in values
└── static/
    └── index.html      # Single-file chat UI (vanilla JS, no build step)
```

---

## Troubleshooting

| Error | Likely cause | Fix |
|-------|-------------|-----|
| `AccessDeniedException` | IAM role not attached or missing Bedrock permission | Verify role is attached (Step 3) and has `bedrock:RetrieveAndGenerate` |
| `ResourceNotFoundException` | Wrong `KB_ID` or `MODEL_ARN` | Double-check `.env` against AWS Console |
| `ValidationException` | MODEL_ARN format is wrong | Must be full ARN: `arn:aws:bedrock:REGION::foundation-model/MODEL_ID` |
| Port 8000 not reachable | Security group missing inbound rule | Add TCP 8000 inbound in EC2 Security Group |
| App stops on SSH disconnect | Not using systemd | Follow Step 8 |
