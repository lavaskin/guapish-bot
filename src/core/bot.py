from src.core.api import GuapishApi
from src.core.config import AppConfig

import discord


class GuapishBot(discord.Bot):
	def __init__(self, app_config: AppConfig, api: GuapishApi):
		super().__init__(intents=discord.Intents.default())
		self.app_config = app_config
		self.api = api

	async def close(self) -> None:
		try:
			await super().close()
		finally:
			await self.api.close()


def create_bot() -> GuapishBot:
	config = AppConfig()
	api = GuapishApi(config.api_url, config.api_token)
	return GuapishBot(config, api)
