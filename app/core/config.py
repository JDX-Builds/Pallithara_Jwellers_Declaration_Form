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

    class Config:
        env_file = ".env"

settings = Settings()