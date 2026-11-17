"""
=============================================================================
WEALTHBRIDGE MULTIPURPOSE COOPERATIVE SOCIETY LIMITED (WMC)
CLOUD HOSTING & ASGI ENTRYPOINT (app.py)
-----------------------------------------------------------------------------
Exposes the FastAPI application instance for Render, Heroku, Railway,
and standard cloud web servers.

Valid Start Commands:
  - Recommended: uvicorn app:app --host 0.0.0.0 --port $PORT
  - Native file:  uvicorn wbmf_api:app --host 0.0.0.0 --port $PORT
  - Gunicorn:     gunicorn app:app -w 2 -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:$PORT
=============================================================================
"""

import os
from wbmf_api import app

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8088))
    uvicorn.run("app:app", host="0.0.0.0", port=port, reload=False)
