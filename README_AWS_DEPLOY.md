# SlideCraft AI — AWS + Docker Deployment

## 1. Run locally with Docker

1. Copy `.env.example` to `.env`.
2. Fill in:
   - `DJANGO_SECRET_KEY`
   - `GOOGLE_API_KEY`
   - `GOOGLE_CLIENT_ID`
   - `GOOGLE_CLIENT_SECRET`
   - `GOOGLE_REDIRECT_URI=http://127.0.0.1:8000/auth/google/callback/`
3. Build:

```bash
docker build -t slidecraft-ai .
```

4. Run:

```bash
docker run --name slidecraft-ai \
  --env-file .env \
  -p 8000:8000 \
  -v slidecraft_data:/app \
  slidecraft-ai
```

Open `http://127.0.0.1:8000/`.

> For a real production deployment, use a persistent database volume or PostgreSQL/RDS. The simple volume above is intended for a small single-container deployment.

## 2. Google Sign-In setup

In Google Cloud Console:

1. Create/select a Google Cloud project.
2. Configure the OAuth consent screen.
3. Create an OAuth Client ID of type **Web application**.
4. Add the local redirect URI:
   `http://127.0.0.1:8000/auth/google/callback/`
5. For AWS, add the production redirect URI:
   `https://YOUR_DOMAIN/auth/google/callback/`
6. Put the client ID and client secret into environment variables. Never commit them to Git.

After successful Google authentication, the user is logged into Django and redirected to `/home/`.

## 3. Build and test the production container

The Dockerfile uses Gunicorn instead of Django's development server.

```bash
docker build -t slidecraft-ai .
docker run --name slidecraft-ai \
  --env-file .env \
  -p 8000:8000 \
  -e GUNICORN_WORKERS=2 \
  -e GUNICORN_THREADS=2 \
  slidecraft-ai
```

The container automatically runs:

```text
python manage.py migrate
python manage.py collectstatic --noinput
gunicorn aislides.wsgi:application
```

## 4. AWS EC2 deployment

Recommended first deployment for learning:

- EC2 Ubuntu 24.04
- 2 vCPU / 4 GB RAM is a reasonable starting point
- Security Group: allow SSH (22) only from your IP; allow HTTP (80) and HTTPS (443)
- Keep Django/Gunicorn port 8000 private; do not expose it publicly.

### Install Docker on EC2

```bash
sudo apt update
sudo apt install -y docker.io
sudo systemctl enable --now docker
sudo usermod -aG docker $USER
newgrp docker
```

### Option A: Copy project directly to EC2

From your computer:

```bash
scp -i YOUR_KEY.pem aislides_text_slides_updated.zip ubuntu@YOUR_EC2_IP:/home/ubuntu/
```

On EC2:

```bash
unzip aislides_text_slides_updated.zip
cd aislides_text_slides_updated
cp .env.example .env
nano .env
```

Set production values:

```text
DJANGO_SECRET_KEY=<long-random-secret>
ALLOWED_HOSTS=YOUR_DOMAIN,YOUR_EC2_IP
GOOGLE_API_KEY=<your-gemini-key>
GOOGLE_CLIENT_ID=<your-google-client-id>
GOOGLE_CLIENT_SECRET=<your-google-client-secret>
GOOGLE_REDIRECT_URI=https://YOUR_DOMAIN/auth/google/callback/
GUNICORN_WORKERS=2
GUNICORN_THREADS=2
GUNICORN_TIMEOUT=120
```

Build and run:

```bash
docker build -t slidecraft-ai .
docker run -d \
  --name slidecraft-ai \
  --restart unless-stopped \
  --env-file .env \
  -p 127.0.0.1:8000:8000 \
  -v slidecraft_db:/app \
  slidecraft-ai
```

## 5. Put Nginx in front

Install:

```bash
sudo apt install -y nginx
```

Create:

```bash
sudo nano /etc/nginx/sites-available/slidecraft
```

Use:

```nginx
server {
    listen 80;
    server_name YOUR_DOMAIN;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

Enable:

```bash
sudo ln -s /etc/nginx/sites-available/slidecraft /etc/nginx/sites-enabled/slidecraft
sudo nginx -t
sudo systemctl reload nginx
```

Point your domain's DNS A record to the EC2 public IP.

## 6. HTTPS

Install Certbot:

```bash
sudo apt install -y certbot python3-certbot-nginx
```

Run:

```bash
sudo certbot --nginx -d YOUR_DOMAIN
```

Choose the redirect-to-HTTPS option.

Then change the Google OAuth production redirect URI to:

```text
https://YOUR_DOMAIN/auth/google/callback/
```

## 7. AWS ECR instead of copying the ZIP

For a more normal DevOps workflow:

```bash
aws ecr create-repository --repository-name slidecraft-ai
```

Authenticate Docker to ECR:

```bash
aws ecr get-login-password --region YOUR_REGION | \
docker login --username AWS --password-stdin YOUR_ACCOUNT_ID.dkr.ecr.YOUR_REGION.amazonaws.com
```

Build/tag:

```bash
docker build -t slidecraft-ai .
docker tag slidecraft-ai:latest YOUR_ACCOUNT_ID.dkr.ecr.YOUR_REGION.amazonaws.com/slidecraft-ai:latest
```

Push:

```bash
docker push YOUR_ACCOUNT_ID.dkr.ecr.YOUR_REGION.amazonaws.com/slidecraft-ai:latest
```

On EC2:

```bash
docker pull YOUR_ACCOUNT_ID.dkr.ecr.YOUR_REGION.amazonaws.com/slidecraft-ai:latest
```

Then run the container with the same environment variables.

## 8. API capacity

There is no fixed "users per second" number.

Your slide-generation endpoint calls Gemini, so its throughput depends heavily on:

- Gemini model latency
- Gemini API quota/rate limits
- EC2 CPU/RAM
- Gunicorn workers/threads
- Database performance
- Network latency

With the default container configuration:

```text
2 Gunicorn workers × 2 threads = about 4 concurrent request slots
```

If one slide-generation request takes about 5 seconds, a rough upper bound from those slots is:

```text
4 / 5 ≈ 0.8 requests/second
```

If it takes 10 seconds:

```text
4 / 10 ≈ 0.4 requests/second
```

This is only a rough concurrency calculation, not a guaranteed Gemini quota. The Gemini API may become the bottleneck first.

For real scaling:

```text
Users
  ↓
ALB
  ↓
Multiple containers
  ↓
Django/Gunicorn
  ↓
RDS PostgreSQL
  ↓
Gemini API
```

Move from SQLite to PostgreSQL/RDS before running multiple application containers. SQLite is suitable for a small single-instance deployment but is not the right database for horizontally scaled production traffic.

## 9. Load testing

After deployment, measure your actual capacity rather than guessing.

Example with ApacheBench:

```bash
ab -n 50 -c 5 https://YOUR_DOMAIN/
```

For the generation endpoint, use a proper authenticated load-testing tool such as k6 or Locust because it is a POST endpoint and requires authentication.

Do not load-test the Gemini endpoint aggressively: API quotas and costs can be affected.

## 10. Security checklist

- Never put `GOOGLE_API_KEY`, Google OAuth secrets, or Django `SECRET_KEY` in source code.
- Do not commit `.env`.
- Use HTTPS in production.
- Keep port 8000 private.
- Restrict SSH to your own IP.
- Use PostgreSQL/RDS for a serious multi-user deployment.
- Rotate the Google/Gemini credentials if they were previously exposed.
