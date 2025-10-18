# Water Audit – AI‑lite (Streamlit)

This repository contains a Streamlit web app for water auditing with simple rule‑based tips and IsolationForest anomaly detection.

## Quick start (local)
```bash
pip install -r requirements.txt
streamlit run water_audit_app.py
```

## Deploy to Render.com (recommended)
1. Push this folder to a **new GitHub repo**.
2. On Render → **New** → **Web Service** → connect your repo.
3. Set:
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `streamlit run water_audit_app.py --server.address=0.0.0.0 --server.port=$PORT`
4. Wait for the deploy to finish. You’ll get a public URL like `https://YOUR-SERVICE.onrender.com`.
5. To use your own domain (from Hostinger, etc.): add a **Custom Domain** on Render and follow the DNS instructions (usually a CNAME for `www`, and optionally ALIAS/ANAME for root). Enable HTTPS.

## Deploy to a VPS (Ubuntu) – summary
```bash
sudo apt update && sudo apt install -y python3-venv nginx
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
# test
streamlit run water_audit_app.py --server.address=0.0.0.0 --server.port=8501
```
Nginx reverse proxy to `127.0.0.1:8501`, then issue Let’s Encrypt with `certbot`.

## Notes
- Make sure your main file is named **water_audit_app.py**.
- Excel template is generated in‑app via the **Download Template** button.
