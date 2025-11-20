"""Production-ready application entry point."""

import uvicorn
from app.main import create_app
from app.config import settings

app = create_app()

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.APP_ENV == "dev",
        workers=1 if settings.APP_ENV == "dev" else 4,
        access_log=True,
        log_level="info" if settings.APP_ENV == "prod" else "debug"
    )
