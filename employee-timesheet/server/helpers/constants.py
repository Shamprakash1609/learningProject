from enum import Enum


class UserRole(str, Enum):
    EMPLOYEE = "EMPLOYEE"
    PROJECT_MANAGER = "PROJECT_MANAGER"
    ADMIN = "ADMIN"


class TimesheetStatus(str, Enum):
    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class ApprovalAction(str, Enum):
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class ProjectType(str, Enum):
    DEVELOPMENT = "Development"
    SUPPORT = "Support"
    TESTING = "Testing"
    OTHER = "Other"


MAX_DAILY_HOURS = 24.0
MAX_WEEKLY_HOURS = 84.0
