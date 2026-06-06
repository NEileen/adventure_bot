from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com/v1"
    deepseek_model: str = "deepseek-chat"
    host: str = "127.0.0.1"
    port: int = 8080
    signup_timeout: int = 30
    max_rounds_history: int = 12

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


config = Config()
