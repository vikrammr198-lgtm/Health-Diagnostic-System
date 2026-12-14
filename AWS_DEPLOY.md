# Deploying Health Diagnostic System on AWS EC2 (Docker Compose)

This guide deploys the full stack (`nginx` + `flask` with Gunicorn + `mysql:9.6` + `mongo:8`) on a single AWS EC2 instance.

## Architecture Overview

- **Nginx (`nginx:1.27-alpine`)**: Listens on port `80` and reverse-proxies requests to `flask:5000`.
- **Flask (`Dockerfile`)**: Runs with Gunicorn (`2` workers, `4` threads) as non-root `appuser`, with `wkhtmltopdf` and DejaVu fonts for PDF bills and a `/health` endpoint.
- **MySQL (`mysql:9.6`)** & **MongoDB (`mongo:8`)**: Run on an internal Docker network only (ports `3306` and `27017` are **not** exposed publicly) with persistent Docker volumes (`mysql_data`, `mongo_data`) and automatic initial seed loading.

---

## 1. Launch an AWS EC2 Instance

1. Open **EC2 Console -> Launch instance**.
2. **AMI:** Ubuntu Server 24.04 LTS (`x86_64`).
3. **Instance type:**
   - Recommended: `t3.small` (2 vCPU, 2 GB RAM) — runs MySQL 9.6, MongoDB 8, Gunicorn, and `wkhtmltopdf` comfortably.
   - Free-Tier option (`t3.micro` / `t2.micro`, 1 GB RAM): add a 2 GB swap file in Step 2 so MySQL + MongoDB do not OOM.
4. **Storage:** `20 GiB` `gp3` root EBS volume.
5. **Security Group (Inbound rules):**
   - `SSH (22)` — Source: **My IP**
   - `HTTP (80)` — Source: `0.0.0.0/0`
   - `HTTPS (443)` — Source: `0.0.0.0/0` *(optional, if adding a domain + SSL)*
   - Do **not** open `3306`, `27017`, or `5000`.

---

## 2. Prepare the EC2 Server

SSH into your instance:
```bash
ssh -i /path/to/your-key.pem ubuntu@<EC2_PUBLIC_IP>
```

### Optional (required only on 1 GB RAM Free-Tier instances): Add 2 GB swap
```bash
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

### Install Docker & Docker Compose Plugin
```bash
sudo apt-get update
sudo apt-get install -y ca-certificates curl git
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc

echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu \
  $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
  sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker $USER
newgrp docker
```

---

## 3. Deploy the Project

1. Copy or clone the repository onto the EC2 instance:
   ```bash
   git clone <YOUR_REPO_URL> HealthDiagnosticSystem
   cd HealthDiagnosticSystem
   ```
   *(Or upload the folder with `scp -r`.)*

2. Create `.env` from `.env.example` and replace all placeholder secrets:
   ```bash
   cp .env.example .env
   nano .env
   ```
   Generate a strong `SECRET_KEY` with:
   ```bash
   openssl rand -hex 32
   ```
   Keep `SESSION_COOKIE_SECURE=false` while testing over `http://<EC2_PUBLIC_IP>`; set it to `true` after enabling HTTPS.

3. Build and start all services:
   ```bash
   docker compose up -d --build
   ```

4. Wait ~20–30 seconds for MySQL/MongoDB initialization, then verify health:
   ```bash
   docker compose ps
   curl -i http://localhost/health
   ```
   Expected response (`HTTP/1.1 200 OK`):
   ```json
   {"mongodb":"ok","mysql":"ok","status":"ok"}
   ```

5. Open `http://<EC2_PUBLIC_IP>` in your browser and sign in with the `ADMIN_USERNAME` and `ADMIN_PASSWORD` from `.env`.

---

## 4. Operations & Updates

- **View logs:** `docker compose logs -f flask`
- **Redeploy after code changes:**
  ```bash
  git pull
  docker compose up -d --build
  ```
- **Stop containers (keeps database data):**
  ```bash
  docker compose down
  ```
- **Full reset (wipes MySQL & MongoDB volumes):**
  ```bash
  docker compose down -v
  docker compose up -d --build
  ```

---

## 5. Adding HTTPS (Recommended for Production)

If you attach a domain name (e.g., via Route 53 or DuckDNS pointing to your EC2 Elastic IP):
- **Option A (AWS ALB + ACM):** Keep EC2 listening on port `80` behind an Application Load Balancer with a free AWS Certificate Manager (ACM) TLS certificate (restrict EC2 port `80` Security Group to the ALB Security Group), and set `SESSION_COOKIE_SECURE=true` in `.env`.
- **Option B (On-instance TLS):** Put a host Nginx/Caddy reverse proxy with Let's Encrypt in front of `APP_PORT=127.0.0.1:8080` and set `SESSION_COOKIE_SECURE=true` in `.env`.
