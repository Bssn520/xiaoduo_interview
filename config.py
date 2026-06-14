from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # LLM
    OPENAI_BASE_URL: str
    OPENAI_MODEL_ID: str
    OPENAI_API_KEY: str


config = Settings()