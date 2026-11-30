from collections.abc import Callable
from typing import Any, TypeVar

from src.core.api import ApiUnavailable, GuapishApi
from src.features.movies.movie_request import UNREADABLE, MovieRequest, Roll, UserRequests


T = TypeVar('T')


class UnreadableRoll(ApiUnavailable):
	"""The API rolled, but its answer couldn't be read, so the pick can't be announced."""

	def __init__(self, message: str, request_id: int | None):
		super().__init__(message)
		self.request_id = request_id


class MovieRequestsApi:
	"""The API's movie request endpoints for the bot. The API owns every rule; this only calls them."""

	def __init__(self, api: GuapishApi):
		self.api = api

	async def save_user_name(self, user_id: str, user_name: str, *, timeout: float | None = None) -> None:
		await self.api.call('PUT', f'/api/bot/users/{user_id}', json={'discordUserName': user_name}, timeout=timeout)

	async def add_request(self, user_id: str, user_name: str, title: str, year: int, *, timeout: float | None = None) -> MovieRequest:
		data = await self.api.call(
			'POST',
			'/api/bot/requests',
			json={'discordUserId': user_id, 'discordUserName': user_name, 'title': title, 'year': year},
			timeout=timeout,
		)
		return _read('POST /api/bot/requests', MovieRequest.from_json, data)

	async def get_requests(self, sort: str, *, timeout: float | None = None) -> list[MovieRequest]:
		data = await self.api.call('GET', '/api/bot/requests', params={'sort': sort}, timeout=timeout)
		return _read('GET /api/bot/requests', lambda items: [MovieRequest.from_json(item) for item in items], data)

	async def get_user_requests(self, user_id: str, *, exclude_last_winner: bool, timeout: float | None = None) -> UserRequests:
		data = await self.api.call(
			'GET',
			f'/api/bot/users/{user_id}/requests',
			params={'excludeLastWinner': 'true' if exclude_last_winner else 'false'},
			timeout=timeout,
		)
		return _read(f'GET /api/bot/users/{user_id}/requests', UserRequests.from_json, data)

	async def roll(self, roller_id: str, roller_name: str) -> Roll:
		data = await self.api.call('POST', '/api/bot/roll', json={'discordUserId': roller_id, 'discordUserName': roller_name})
		try:
			return Roll.from_json(data)
		except UNREADABLE as error:
			raise UnreadableRoll(f'POST /api/bot/roll answered something unreadable: {error!r}', _picked_id(data)) from error

	async def undo_roll(self, request_id: int) -> None:
		await self.api.call('DELETE', f'/api/bot/roll/{request_id}')


def _read(call: str, parse: Callable[[Any], T], data: Any) -> T:
	try:
		return parse(data)
	except UNREADABLE as error:
		raise ApiUnavailable(f'{call} answered something unreadable: {error!r}') from error


def _picked_id(data: Any) -> int | None:
	request = data.get('request') if isinstance(data, dict) else None
	picked_id = request.get('id') if isinstance(request, dict) else None
	return picked_id if isinstance(picked_id, int) and not isinstance(picked_id, bool) else None
