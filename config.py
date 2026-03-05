from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Shopify
    shopify_shop_name: str = ""
    shopify_access_token: str = ""
    shopify_location_id: str = ""

    # Holded
    holded_api_key: str = ""
    holded_warehouse_id: str = ""

    # Google Sheets
    google_service_account_file: str = "./credentials.json"
    google_spreadsheet_id: str = ""
    google_sheet_name: str = "Inventario"
    google_sku_column: int = 0
    google_qty_column: int = 2
    google_header_rows: int = 1

    # Email
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    alert_recipients: str = ""  # comma-separated

    # Analysis
    sync_cron_hour: int = 3
    sync_cron_minute: int = 0
    discrepancy_threshold: float = 0.0

    # App
    app_secret_key: str = "dev-secret-key"

    @property
    def alert_recipients_list(self) -> List[str]:
        return [r.strip() for r in self.alert_recipients.split(",") if r.strip()]

    @property
    def email_configured(self) -> bool:
        return bool(self.smtp_user and self.smtp_password and self.alert_recipients)

    @property
    def shopify_configured(self) -> bool:
        return bool(self.shopify_shop_name and self.shopify_access_token)

    @property
    def holded_configured(self) -> bool:
        return bool(self.holded_api_key)

    @property
    def gsheets_configured(self) -> bool:
        return bool(self.google_spreadsheet_id)


settings = Settings()
