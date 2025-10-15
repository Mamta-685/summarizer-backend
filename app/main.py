from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routes import router
import shutil
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
# GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")

app = FastAPI()

# CORS: allow the React dev server
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root():
    return {"message": "Backend is running!"}


@app.get("/diagnostics")
async def diagnostics():
    """
    Return disk usage for the system drive and project folders and simple suggestions.
    Useful to quickly detect ENOSPC (no space left on device) issues from the frontend/backend machine.
    """
    project_base = Path(r"c:\Users\Dell\OneDrive\Desktop\VS\summarizer")
    paths = {
        "system_drive": Path(project_base.anchor),  # e.g. "C:\\
        "project_root": project_base,
        "frontend": project_base / "frontend",
        "backend": project_base / "backend",
    }

    def hr(bytes_val):
        # human readable short helper
        for unit in ["B", "KB", "MB", "GB", "TB"]:
            if bytes_val < 1024.0:
                return f"{bytes_val:3.1f}{unit}"
            bytes_val /= 1024.0
        return f"{bytes_val:.1f}PB"

    result = {}
    suggestions = []

    for name, p in paths.items():
        try:
            if p.exists():
                usage = shutil.disk_usage(str(p))
                free = usage.free
                total = usage.total
                used = usage.used
                result[name] = {
                    "path": str(p),
                    "exists": True,
                    "total_bytes": total,
                    "used_bytes": used,
                    "free_bytes": free,
                    "total_human": hr(total),
                    "used_human": hr(used),
                    "free_human": hr(free),
                }
            else:
                result[name] = {"path": str(p), "exists": False}
        except Exception as e:
            result[name] = {"path": str(p), "error": str(e)}

    # Make simple suggestions based on free space on system drive
    sys_free = result.get("system_drive", {}).get("free_bytes")
    if isinstance(sys_free, int):
        if sys_free < 100 * 1024 * 1024:  # <100 MB
            suggestions.append("Critical: system drive has <100MB free. Free space immediately (remove large files, clean temp, uninstall unused apps).")
        elif sys_free < 1 * 1024 * 1024 * 1024:  # <1 GB
            suggestions.append("Low space: system drive has <1GB free. Consider cleaning npm cache, deleting node_modules, or removing large unused files.")
        else:
            suggestions.append("Sufficient free space on system drive.")

    # Project-specific tips
    if paths["frontend"].exists():
        suggestions.append("To save space for frontend build: try 'npm cache clean --force', remove node_modules and reinstall, or run 'npm ci' after freeing space.")
    else:
        suggestions.append("Frontend folder not found at expected path.")

    # Add OneDrive hint (common cause on Windows when syncing)
    suggestions.append("If your project is on OneDrive, consider moving it outside OneDrive or pausing OneDrive sync while installing packages to avoid file-lock/sync issues.")

    return {"diagnostics": result, "suggestions": suggestions}


# Mount all API routes at the root (no prefix)
app.include_router(router)
