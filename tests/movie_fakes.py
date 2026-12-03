"""Fakes for the movie commands: a slash command context, the cog, and the API's JSON."""
import types

import respx

from src.core.api import GuapishApi
from src.features.movies.cog import MoviesCog
from src.features.movies.requests_api import MovieRequestsApi


API_URL = 'http://api.test'
API_TOKEN = 'test-token'
PATREON_ROLE = '42'
ROLLER_ID = 1


class FakeApi:
	"""A GuapishApi whose calls go to a respx router instead of the network."""

	def __init__(self):
		self.router = respx.mock(base_url=API_URL, assert_all_called=False, assert_all_mocked=True)
		self.client = GuapishApi(API_URL, API_TOKEN)

	def calls(self) -> list[str]:
		return [f'{call.request.method} {call.request.url.path}' for call in self.router.calls]


class MovieContext:
	def __init__(
		self,
		*,
		user_id: int = 5,
		name: str = 'sam',
		roles: tuple[str, ...] = (PATREON_ROLE,),
		events: list[str] | None = None,
		defer_fails: bool = False,
		respond_fails: bool = False,
	):
		self.author = types.SimpleNamespace(id=user_id, name=name, roles=[types.SimpleNamespace(id=int(role)) for role in roles])
		self.events = events if events is not None else []
		self.sent: list[dict] = []
		self.interaction = types.SimpleNamespace(original_response=self._original_response)
		self._defer_fails = defer_fails
		self._respond_fails = respond_fails

	async def defer(self, *args, **kwargs):
		if self._defer_fails:
			raise RuntimeError('404 Not Found (error code: 10062): Unknown interaction')
		self.events.append('defer')

	async def respond(self, content=None, *, embed=None, ephemeral=False, view=None):
		if self._respond_fails:
			raise RuntimeError('discord unavailable')
		self.sent.append({'content': content, 'embed': embed, 'ephemeral': ephemeral, 'view': view})

	async def _original_response(self):
		return object()

	@property
	def contents(self) -> list[str | None]:
		return [message['content'] for message in self.sent]


def make_cog(api: FakeApi) -> MoviesCog:
	cog = MoviesCog.__new__(MoviesCog)
	cog.bot = types.SimpleNamespace(
		api=api.client,
		app_config=types.SimpleNamespace(patreon_role=PATREON_ROLE, allowed_rollers=[str(ROLLER_ID)]),
	)
	cog.requests_api = MovieRequestsApi(api.client)
	return cog


def request_json(
	request_id: int = 1,
	*,
	user_id: str = '5',
	name: str = 'sam',
	title: str = 'Heat',
	year: int = 1995,
	date: str = '2026-03-04T03:30:00.1234567Z',
	picked: str | None = None,
) -> dict:
	return {
		'id': request_id,
		'discordUserId': user_id,
		'discordUserName': name,
		'title': title,
		'year': year,
		'dateRequested': date,
		'datePicked': picked,
	}


def chance_json(request: dict, *, months: int = 0, entries: int = 1, odds: float = 100.0) -> dict:
	return {'request': request, 'months': months, 'entries': entries, 'odds': odds}


def roll_json(request: dict | None = None, *, months=0, entries=1, odds=100.0, total_entries=1, request_count=1) -> dict:
	return {
		**chance_json(request or request_json(), months=months, entries=entries, odds=odds),
		'totalEntries': total_entries,
		'requestCount': request_count,
	}
