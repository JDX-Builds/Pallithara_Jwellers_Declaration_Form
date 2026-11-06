from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    outlet_id: int
    outlet_name: str
    database_path: str = "data/local.db"
    admin_email: str
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_username: str
    smtp_password: str
    report_frequency: str = "weekly"
        # Background scan tasks
    ocr_workers: int = 1                 # parallel OCR jobs per API process
    scan_max_active_tasks: int = 10      # reject new scans (503) beyond this
    scan_task_ttl_minutes: int = 30      # results + task rows deleted after this
    scan_task_timeout_seconds: int = 180 # a "processing" task older than this is failed
    class Config:
        env_file = ".env"

settings = Settings()