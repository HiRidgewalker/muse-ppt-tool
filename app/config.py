from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "mysql+pymysql://ppt:ppt@localhost:3306/ppt_tool?charset=utf8mb4"
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str | None = None

    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "ppt-files"
    minio_secure: bool = False

    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    llm_mock: bool = True

    execution_mode: str = "inline"  # inline | celery
    storage_backend: str = "s3"  # s3 | memory | local
    local_storage_dir: str = "./local_storage"
    material_brief_threshold: int = 6000

    @property
    def broker_url(self) -> str:
        return self.celery_broker_url or self.redis_url


settings = Settings()
