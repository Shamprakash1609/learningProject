from fastapi import FastAPI
from database.connection import db_manager
from controllers.user_controller import router as user_router

db_manager.init_db()

app = FastAPI(
    title="Employee Timesheet Management System",
    description="Backend API for managing employee weekly timesheets and approvals.",
    version="0.1.0",
)

app.include_router(user_router)


@app.get("/")
def health_check() -> dict[str, str]:
    return {
        "status": "ok",
        "message": "Employee Timesheet Management API is running",
    }
