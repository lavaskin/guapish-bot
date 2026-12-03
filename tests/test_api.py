"""The API client: the bot token, which answers are shown to users, and the startup check."""
import asyncio
import types

import httpx
import pytest

from movie_fakes import API_TOKEN, API_URL
from src.core.api import ApiError, ApiUnavailable, GuapishApi
from src.core.events import CoreCog


async def test_every_call_sends_the_bot_token(api):
	route = api.router.get('/api/bot/check').respond(204)

	assert await api.client.call('GET', '/api/bot/check') is None
	assert route.calls.last.request.headers['Authorization'] == f'Bearer {API_TOKEN}'


async def test_a_trailing_slash_on_the_url_is_ignored():
	client = GuapishApi(API_URL + '/', API_TOKEN)

	assert client.base_url == API_URL
	await client.close()


@pytest.mark.parametrize('status', [400, 404, 409])
async def test_the_apis_error_messages_are_kept_for_the_user(api, status):
	api.router.post('/api/bot/requests').respond(status, json={'error': 'Enter the movie\'s title.'})

	with pytest.raises(ApiError) as raised:
		await api.client.call('POST', '/api/bot/requests', json={})

	assert (raised.value.status, raised.value.message) == (status, 'Enter the movie\'s title.')


@pytest.mark.parametrize('response', [
	httpx.Response(401, json={'error': "That isn't the bot token."}),
	httpx.Response(403, json={'error': 'Nope.'}),
	httpx.Response(500, json={'error': 'Something went wrong.'}),
	httpx.Response(502, text='Bad Gateway'),
	httpx.Response(404, text='Not Found'),
	httpx.Response(200, text='not json'),
	httpx.ConnectError('refused'),
	httpx.ReadTimeout('slow'),
])
async def test_anything_else_is_unavailable(api, response):
	api.router.get('/api/bot/requests').mock(side_effect=[response])

	with pytest.raises(ApiUnavailable):
		await api.client.call('GET', '/api/bot/requests')


async def test_a_call_is_cut_off_at_its_timeout_however_the_time_is_spent(api):
	async def stall(request):
		await asyncio.sleep(5)
		return httpx.Response(204)

	api.router.get('/api/bot/requests').mock(side_effect=stall)

	with pytest.raises(ApiUnavailable, match='took longer than 0.05s'):
		await api.client.call('GET', '/api/bot/requests', timeout=0.05)


async def test_a_failure_outside_httpxs_errors_is_unavailable(api):
	# e.g. an out-of-range port in API_URL fails inside the connection with an OverflowError, wrapped in an ExceptionGroup.
	api.router.get('/api/bot/requests').mock(side_effect=OverflowError('port out of range'))

	with pytest.raises(ApiUnavailable):
		await api.client.call('GET', '/api/bot/requests')


async def test_a_malformed_url_leaves_the_bot_running_without_the_api():
	client = GuapishApi('http://[::1', API_TOKEN)

	assert (await client.check()).startswith(" ERR > API_URL 'http://[::1' is not a valid URL")
	with pytest.raises(ApiUnavailable, match='was not sent'):
		await client.call('GET', '/api/bot/requests')
	await client.close()


async def test_startup_check_reports_a_working_api(api):
	api.router.get('/api/bot/check').respond(204)

	assert await api.client.check() == f'LOG > The API at {API_URL} is reachable and accepts the bot token'


async def test_startup_check_reports_a_refused_token(api):
	api.router.get('/api/bot/check').respond(401, json={'error': "That isn't the bot token."})

	assert await api.client.check() == f" ERR > The API at {API_URL} refused the bot token: GET /api/bot/check answered 401: \"That isn't the bot token.\""


async def test_startup_check_reports_a_forbidden_token_as_refused(api):
	api.router.get('/api/bot/check').respond(403)

	assert (await api.client.check()).startswith(f' ERR > The API at {API_URL} refused the bot token: ')


async def test_startup_check_reports_an_unreachable_api(api):
	api.router.get('/api/bot/check').mock(side_effect=httpx.ConnectError('refused'))

	assert (await api.client.check()).startswith(f' ERR > The API at {API_URL} is not usable: GET /api/bot/check failed')


async def test_startup_check_without_a_url():
	client = GuapishApi('', API_TOKEN)

	assert await client.check() == ' ERR > API_URL is not set, so the movie commands are unavailable'
	await client.close()


async def test_the_api_is_checked_once_when_the_bot_first_connects(api, capsys):
	route = api.router.get('/api/bot/check').respond(204)
	cog = CoreCog.__new__(CoreCog)
	cog.bot = types.SimpleNamespace(api=api.client)
	cog.api_checked = False

	await CoreCog.on_ready(cog)
	await CoreCog.on_ready(cog)

	assert route.call_count == 1
	assert 'accepts the bot token' in capsys.readouterr().out
