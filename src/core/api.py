import asyncio
from typing import Any

import httpx


DEFAULT_TIMEOUT = 10.0


class ApiFailure(Exception):
	"""A call that didn't get the bot what it asked for: either an ApiError or ApiUnavailable."""

	def __init__(self, message: str, status: int | None = None):
		super().__init__(message)
		self.status = status


class ApiError(ApiFailure):
	"""The API refused the call, with a message for the user (`{ "error" }`)."""

	def __init__(self, status: int, message: str):
		super().__init__(message, status)
		self.message = message


class ApiUnavailable(ApiFailure):
	"""The API is down, too slow, refused the bot's token, or answered something the bot can't read."""


class GuapishApi:
	def __init__(self, base_url: str | None, token: str | None, *, transport: httpx.AsyncBaseTransport | None = None):
		self.base_url = (base_url or '').rstrip('/')
		# A malformed URL makes the movie commands unavailable rather than stopping the bot from starting.
		self.url_error: str | None = None
		try:
			httpx.URL(self.base_url)
		except httpx.InvalidURL as error:
			self.url_error = f'API_URL {self.base_url!r} is not a valid URL: {error}'

		self.client = httpx.AsyncClient(
			base_url='' if self.url_error else self.base_url,
			headers={'Authorization': f'Bearer {token or ""}'},
			timeout=DEFAULT_TIMEOUT,
			transport=transport,
		)

	async def close(self) -> None:
		await self.client.aclose()

	async def check(self) -> str:
		"""Whether the API is reachable and takes the bot's token, as a line for the log."""
		if not self.base_url:
			return ' ERR > API_URL is not set, so the movie commands are unavailable'
		if self.url_error:
			return f' ERR > {self.url_error}, so the movie commands are unavailable'

		try:
			await self.call('GET', '/api/bot/check')
		except ApiFailure as error:
			if error.status in (401, 403):
				return f' ERR > The API at {self.base_url} refused the bot token: {error}'
			return f' ERR > The API at {self.base_url} is not usable: {error}'
		return f'LOG > The API at {self.base_url} is reachable and accepts the bot token'

	async def call(
		self,
		method: str,
		path: str,
		*,
		json: Any = None,
		params: dict[str, str] | None = None,
		timeout: float | None = None,
	) -> Any:
		"""Send one call, taking at most `timeout` seconds in all, and return its JSON body, or None for an empty one."""
		if self.url_error:
			raise ApiUnavailable(f'{method} {path} was not sent: {self.url_error}')

		timeout = timeout if timeout is not None else DEFAULT_TIMEOUT
		try:
			# httpx's timeout limits connecting, sending and each read separately; wait_for limits the whole call.
			response = await asyncio.wait_for(
				self.client.request(method, path, json=json, params=params, timeout=timeout),
				timeout,
			)
		except asyncio.TimeoutError as error:
			raise ApiUnavailable(f'{method} {path} took longer than {timeout}s') from error
		except Exception as error:
			# Not only httpx.HTTPError: some bad URLs and network failures surface as other exceptions.
			raise ApiUnavailable(f'{method} {path} failed: {error!r}') from error

		if response.is_success:
			if not response.content:
				return None
			try:
				return response.json()
			except ValueError as error:
				raise ApiUnavailable(f'{method} {path} answered {response.status_code} with a body that is not JSON', response.status_code) from error

		status = response.status_code
		message = _error_message(response)
		# The token being refused is the bot's problem, not something to show the user.
		if message is not None and 400 <= status < 500 and status not in (401, 403):
			raise ApiError(status, message)
		raise ApiUnavailable(f'{method} {path} answered {status}: {message or response.text[:200]!r}', status)


def _error_message(response: httpx.Response) -> str | None:
	try:
		body = response.json()
	except ValueError:
		return None
	message = body.get('error') if isinstance(body, dict) else None
	return message if isinstance(message, str) and message else None
