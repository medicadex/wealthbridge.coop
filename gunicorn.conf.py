"""
Gunicorn configuration for Wealthbridge Web App on Render / Linux Cloud.
Automatically applies Uvicorn ASGI worker class and dynamic PORT binding.
"""
import os

port = os.environ.get("PORT", "8088")
bind = f"0.0.0.0:{port}"
workers = int(os.environ.get("WEB_CONCURRENCY", 1))
worker_class = "uvicorn.workers.UvicornWorker"
timeout = 120
keepalive = 5
