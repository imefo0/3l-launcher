import os
import requests
from logger import logger

# здесь НЕТ github токена >:)
# there is NO github token >:)

def github_get(url, timeout=15, **kwargs):
    token = os.getenv("GITHUB_TOKEN")

    headers = kwargs.pop("headers", {})

    if token:
        headers["Authorization"] = f"Bearer {token}"

    logger.debug(f"github: токен {"" if bool(token) else "не "}найден")
    logger.debug(f"github: {"" if bool(headers.get("Authorization")) else "не"}авторизован")

    return requests.get(
        url,
        headers=headers,
        timeout=timeout,
        **kwargs
    )