from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routes.chat import router as chat_router
from app.routes.auth import router as auth_router
from app.routes.history import router as history_router
from app.routes.dashboard import router as dashboard_router
from contextlib import asynccontextmanager
import asyncio
import os
import time

async def cleanup_excel_files():
    """Background task to delete exports older than 24 hours."""
    export_dir = "exports"
    while True:
        try:
            if os.path.exists(export_dir):
                now = time.time()
                for filename in os.listdir(export_dir):
                    if filename.endswith(".xlsx"):
                        file_path = os.path.join(export_dir, filename)
                        if os.path.isfile(file_path):
                            # If file is older than 24 hours (86400 seconds)
                            if os.stat(file_path).st_mtime < now - 86400:
                                os.remove(file_path)
                                print(f"Deleted old file: {filename}")
        except Exception as e:
            # In production use proper logging
            print(f"Error in cleanup task: {e}")
        
        # Sleep for 1 hour before checking again
        await asyncio.sleep(3600)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Start cleanup task
    task = asyncio.create_task(cleanup_excel_files())
    yield
    # Shutdown: cancel task
    task.cancel()

app = FastAPI(
    title="Mining Chatbot API",
    version="1.0",
    lifespan=lifespan
)

# Allow Angular dev server to call the backend
# In production, this should be restricted to the actual production domain
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # Tighten this for production if needed
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(chat_router)
app.include_router(history_router)
app.include_router(dashboard_router)

@app.get("/")
def health():
    return {
        "status": "running",
        "service": "Mining Chatbot Backend"
    }
