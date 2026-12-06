# Production Deployment & Operations Guide

This guide details the procedure for deploying, configuring, securing, and maintaining the Intelligent Exam Planner in a production environment.

---

## 1. Production Architecture Overview

In production, client requests terminate at an **Nginx** reverse proxy handling SSL/TLS termination, HTTP/2, and static file caching. Requests to `/api/` are forwarded to a high-performance WSGI server:
- **Linux**: **Gunicorn** with multiple worker processes.
- **Windows Server**: **Waitress** WSGI server.
- **Database**: **MySQL 8.0+** with connection pooling and InnoDB optimizations.

```
 Internet (HTTPS 443)
          |
          v
 [ Nginx Reverse Proxy ]
     /             \
    /               \  (Static Assets)
   v                 v
[ Gunicorn / Waitress ]   [ /frontend/ (HTML/CSS/JS) ]
(Flask App :5000)
   |
   v
[ MySQL 8.0 InnoDB ] (:3306)
```

---

## 2. Linux (Ubuntu 22.04 / 24.04 LTS) Deployment

### Step 1: System Packages & MySQL Setup
```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3 python3-pip python3-venv mysql-server nginx certbot python3-certbot-nginx
```

Configure MySQL:
```sql
CREATE DATABASE intelligent_exam_planner CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'examplanner_user'@'localhost' IDENTIFIED BY 'StrongProductionPasswordHere!';
GRANT ALL PRIVILEGES ON intelligent_exam_planner.* TO 'examplanner_user'@'localhost';
FLUSH PRIVILEGES;
```

### Step 2: Application Clone & Virtual Environment
```bash
cd /var/www
sudo git clone <repo_url> intelligent-exam-planner
cd intelligent-exam-planner
sudo chown -R www-data:www-data .

sudo -u www-data python3 -m venv venv
sudo -u www-data venv/bin/pip install --upgrade pip
sudo -u www-data venv/bin/pip install -r requirements.txt
sudo -u www-data venv/bin/pip install gunicorn
```

### Step 3: Production Environment File (`.env`)
Create `/var/www/intelligent-exam-planner/.env`:
```ini
FLASK_ENV=production
SECRET_KEY=generate-with-python-secrets-token-hex-64
DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=examplanner_user
DB_PASSWORD=StrongProductionPasswordHere!
DB_NAME=intelligent_exam_planner

GEMINI_API_KEY=your_optional_gemini_key
OPENAI_API_KEY=your_optional_openai_key
```
Lock file permissions:
```bash
sudo chmod 600 /var/www/intelligent-exam-planner/.env
sudo chown www-data:www-data /var/www/intelligent-exam-planner/.env
```

### Step 4: Run Database Migrations
```bash
sudo -u www-data venv/bin/python backend/database/migrate_007.py
```

### Step 5: Systemd Service Configuration
Create `/etc/systemd/system/examplanner.service`:
```ini
[Unit]
Description=Intelligent Exam Planner Gunicorn Service
After=network.target mysql.service

[Service]
User=www-data
Group=www-data
WorkingDirectory=/var/www/intelligent-exam-planner
EnvironmentFile=/var/www/intelligent-exam-planner/.env
ExecStart=/var/www/intelligent-exam-planner/venv/bin/gunicorn \
    --workers 4 \
    --bind 127.0.0.1:5000 \
    --timeout 120 \
    --access-logfile /var/log/examplanner/access.log \
    --error-logfile /var/log/examplanner/error.log \
    backend.app:app

Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Enable and start the service:
```bash
sudo mkdir -p /var/log/examplanner
sudo chown -R www-data:www-data /var/log/examplanner
sudo systemctl daemon-reload
sudo systemctl enable examplanner
sudo systemctl start examplanner
```

### Step 6: Nginx Reverse Proxy Configuration
Create `/etc/nginx/sites-available/examplanner.conf`:
```nginx
server {
    listen 80;
    server_name examplanner.yourdomain.com;

    # Redirect all HTTP to HTTPS
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    server_name examplanner.yourdomain.com;

    # SSL Certificates (managed via Certbot)
    ssl_certificate /etc/letsencrypt/live/examplanner.yourdomain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/examplanner.yourdomain.com/privkey.pem;

    # Gzip Compression
    gzip on;
    gzip_types text/plain text/css application/json application/javascript text/xml application/xml;

    # Static Frontend
    root /var/www/intelligent-exam-planner/frontend;
    index index.html dashboard.html;

    location / {
        try_files $uri $uri/ /index.html;
        expires 1h;
        add_header Cache-Control "public, no-transform";
    }

    # Reverse Proxy API requests to Gunicorn
    location /api/ {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 90;
    }

    # Uploads limit
    client_max_body_size 16M;
}
```

Activate site and verify:
```bash
sudo ln -s /etc/nginx/sites-available/examplanner.conf /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl restart nginx
```

Obtain Let's Encrypt SSL certificate:
```bash
sudo certbot --nginx -d examplanner.yourdomain.com
```

---

## 3. Windows Server Deployment (Waitress)

1. **Install Python 3.10+ & MySQL Server 8.0**.
2. **Install Waitress**:
   ```cmd
   pip install waitress
   ```
3. **Run using Waitress**:
   ```cmd
   waitress-serve --listen=127.0.0.1:5000 backend.app:app
   ```
4. Configure **IIS** as a reverse proxy using the URL Rewrite and ARR (Application Request Routing) modules pointing to `127.0.0.1:5000`.

---

## 4. Production Database Tuning (my.cnf)
Recommended settings for MySQL 8.0 in production:
```ini
[mysqld]
# Allocate 60-70% of available server RAM to InnoDB buffer pool
innodb_buffer_pool_size = 4G
innodb_log_file_size = 512M
innodb_flush_log_at_trx_commit = 2
innodb_flush_method = O_DIRECT

# Connections
max_connections = 250
wait_timeout = 600
interactive_timeout = 600

# Charset
character-set-server = utf8mb4
collation-server = utf8mb4_unicode_ci
```

---

## 5. Automated Backup Script (`backup_db.sh`)
Create `/usr/local/bin/backup_examplanner.sh`:
```bash
#!/bin/bash
BACKUP_DIR="/var/backups/examplanner"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
mkdir -p "$BACKUP_DIR"

mysqldump --single-transaction --quick -u examplanner_user -p'StrongProductionPasswordHere!' intelligent_exam_planner | gzip > "$BACKUP_DIR/db_backup_$TIMESTAMP.sql.gz"

# Retain backups for 30 days
find "$BACKUP_DIR" -type f -name "db_backup_*.sql.gz" -mtime +30 -delete
```

Add to crontab for daily execution at 2:00 AM:
```cron
0 2 * * * /usr/local/bin/backup_examplanner.sh > /dev/null 2>&1
```
