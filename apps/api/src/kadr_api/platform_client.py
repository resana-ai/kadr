from kadr_api.settings import Settings
from kadr_common.platform import PlatformClient


def build_platform(settings: Settings) -> PlatformClient:
    return PlatformClient(
        settings.platform_api_url,
        client_id=settings.platform_client_id,
        client_secret=settings.platform_client_secret.get_secret_value(),
        token_url=settings.platform_token_url,
        ai_timeout=settings.platform_ai_timeout,
    )
