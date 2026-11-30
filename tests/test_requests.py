"""/request, /requests and /myrequests: the API owns the rules, the bot shows what it answers."""
import asyncio
import json

import httpx
import pytest

from movie_fakes import MovieContext, chance_json, make_cog, request_json
from src.features.movies import cog as movies_cog


UNREACHABLE = "The request list isn't reachable right now, try again in a bit."

UNREACHABLE_ANSWERS = [
	httpx.ConnectError('refused'),
	httpx.ReadTimeout('slow'),
	httpx.Response(500),
	httpx.Response(401, json={'error': "That isn't the bot token."}),
	httpx.Response(200, text='<html>'),
	httpx.Response(200, json={'unexpected': True}),
]


async def request(api, ctx, title='Heat', year=1995):
	await movies_cog.MoviesCog.request.callback(make_cog(api), ctx, title, year)


async def all_requests(api, ctx, sort='desc'):
	await movies_cog.MoviesCog.all_requests.callback(make_cog(api), ctx, sort)


async def my_requests(api, ctx, factor_in_weekly_odds='false'):
	await movies_cog.MoviesCog.my_requests.callback(make_cog(api), ctx, factor_in_weekly_odds)


def body(route) -> dict:
	return json.loads(route.calls.last.request.content)


# /request

async def test_a_request_is_sent_with_the_users_id_and_name(api):
	route = api.router.post('/api/bot/requests').respond(201, json=request_json(title='Heat', year=1995))
	ctx = MovieContext(user_id=5, name='sam')

	await request(api, ctx, ' Heat ', 1995)

	assert body(route) == {'discordUserId': '5', 'discordUserName': 'sam', 'title': ' Heat ', 'year': 1995}
	assert ctx.sent == [{'content': ':up_arrow: Requested **Heat (1995)**!', 'embed': None, 'ephemeral': False, 'view': None}]


async def test_only_patreon_subscribers_can_request(api):
	ctx = MovieContext(roles=('1',))

	await request(api, ctx)

	assert ctx.contents[0].startswith('You must be a Patreon sub')
	assert ctx.sent[0]['ephemeral'] is True
	assert api.calls() == []


@pytest.mark.parametrize('status, message', [
	(409, 'You already have a request for November: *Heat (1995)*. Please wait until next month to request again.'),
	(400, 'Invalid year: **1700**. Please enter one between 1890 and now.'),
	(400, 'Enter the movie\'s title.'),
])
async def test_the_apis_refusals_are_shown_as_they_are(api, status, message):
	api.router.post('/api/bot/requests').respond(status, json={'error': message})
	ctx = MovieContext()

	await request(api, ctx, year=1700)

	assert ctx.sent == [{'content': message, 'embed': None, 'ephemeral': True, 'view': None}]


@pytest.mark.parametrize('answer', UNREACHABLE_ANSWERS)
async def test_request_tells_the_user_when_the_api_is_unreachable(api, capsys, answer):
	api.router.post('/api/bot/requests').mock(side_effect=[answer])
	ctx = MovieContext()

	await request(api, ctx)

	assert ctx.sent == [{'content': UNREACHABLE, 'embed': None, 'ephemeral': True, 'view': None}]
	assert ' ERR (request) > ' in capsys.readouterr().out


async def test_request_gives_up_on_a_slow_api_before_discord_does(api):
	route = api.router.post('/api/bot/requests').respond(201, json=request_json())

	await request(api, MovieContext())

	assert route.calls.last.request.extensions['timeout']['read'] == movies_cog.RESPOND_TIMEOUT


# /requests

async def test_requests_saves_the_users_name_then_lists_the_requests(api):
	see = api.router.put('/api/bot/users/5').respond(204)
	listed = api.router.get('/api/bot/requests', params={'sort': 'asc'}).respond(200, json=[
		request_json(1, title='Heat', year=1995),
		request_json(2, title='Alien', year=1979),
	])
	ctx = MovieContext(user_id=5, name='sam')

	await all_requests(api, ctx, 'asc')

	assert api.calls() == ['PUT /api/bot/users/5', 'GET /api/bot/requests']
	assert body(see) == {'discordUserName': 'sam'}
	assert listed.called
	assert ctx.sent[0]['ephemeral'] is True
	assert ctx.contents[0] == '**Current Raffle Requests (1/1)**\n1. Heat (1995)\n2. Alien (1979)'


async def test_requests_with_none_in_the_raffle(api):
	api.router.put('/api/bot/users/5').respond(204)
	api.router.get('/api/bot/requests').respond(200, json=[])
	ctx = MovieContext()

	await all_requests(api, ctx)

	assert ctx.sent == [{'content': 'There are no current requests in the raffle.', 'embed': None, 'ephemeral': True, 'view': None}]


async def test_requests_gives_up_on_a_stalled_api_in_time_to_say_so(api, monkeypatch):
	async def stall(request):
		await asyncio.sleep(5)
		return httpx.Response(204)

	monkeypatch.setattr(movies_cog, 'RESPOND_TIMEOUT', 0.05)
	api.router.put('/api/bot/users/5').mock(side_effect=stall)
	ctx = MovieContext()

	await asyncio.wait_for(all_requests(api, ctx), 1)

	assert ctx.contents == [UNREACHABLE]


@pytest.mark.parametrize('failing', ['PUT', 'GET'])
@pytest.mark.parametrize('answer', UNREACHABLE_ANSWERS[:4])
async def test_requests_tells_the_user_when_the_api_is_unreachable(api, failing, answer):
	api.router.put('/api/bot/users/5').mock(side_effect=[answer if failing == 'PUT' else httpx.Response(204)])
	api.router.get('/api/bot/requests').mock(side_effect=[answer if failing == 'GET' else httpx.Response(200, json=[])])
	ctx = MovieContext()

	await all_requests(api, ctx)

	assert ctx.contents == [UNREACHABLE]


# /myrequests

def user_requests_json(*chances, combined_odds=100.0, excluded_last_winner=False) -> dict:
	return {'requests': list(chances), 'combinedOdds': combined_odds, 'excludedLastWinner': excluded_last_winner}


async def test_myrequests_saves_the_users_name_then_lists_their_odds(api):
	see = api.router.put('/api/bot/users/5').respond(204)
	api.router.get('/api/bot/users/5/requests', params={'excludeLastWinner': 'false'}).respond(200, json=user_requests_json(
		chance_json(request_json(1, title='Alien', year=1979), months=3, entries=4, odds=12.5),
		chance_json(request_json(2, title='Heat', year=1995), months=0, entries=1, odds=3.1),
		combined_odds=15.6,
	))
	ctx = MovieContext(user_id=5, name='sam')

	await my_requests(api, ctx)

	assert api.calls() == ['PUT /api/bot/users/5', 'GET /api/bot/users/5/requests']
	assert body(see) == {'discordUserName': 'sam'}
	assert ctx.sent == [{
		'content': '1. Alien (1979) [12.5%, 3 months]\n1. Heat (1995) [3.1%, 0 months]\n**Combined Chance**: 15.6%',
		'embed': None,
		'ephemeral': False,
		'view': None,
	}]


async def test_myrequests_says_it_factored_in_weekly_odds_only_when_the_api_left_the_last_winner_out(api):
	api.router.put('/api/bot/users/5').respond(204)
	route = api.router.get('/api/bot/users/5/requests', params={'excludeLastWinner': 'true'}).mock(side_effect=[
		httpx.Response(200, json=user_requests_json(chance_json(request_json()), excluded_last_winner=True)),
		httpx.Response(200, json=user_requests_json(chance_json(request_json()), excluded_last_winner=False)),
	])

	left_out, winner = MovieContext(), MovieContext()
	await my_requests(api, left_out, 'true')
	await my_requests(api, winner, 'true')

	assert route.call_count == 2
	assert left_out.contents[0].endswith('**Combined Chance**: 100.0% *(Factoring in Weekly Odds)*')
	assert winner.contents[0].endswith('**Combined Chance**: 100.0%')


async def test_myrequests_with_no_requests(api):
	api.router.put('/api/bot/users/5').respond(204)
	api.router.get('/api/bot/users/5/requests').respond(200, json=user_requests_json(combined_odds=0))
	ctx = MovieContext()

	await my_requests(api, ctx)

	assert ctx.sent == [{'content': 'You have no current requests!', 'embed': None, 'ephemeral': True, 'view': None}]


async def test_myrequests_shows_a_refused_name_as_it_is(api):
	message = 'Discord usernames can be up to 100 characters.'
	api.router.put('/api/bot/users/5').respond(400, json={'error': message})
	ctx = MovieContext()

	await my_requests(api, ctx)

	assert ctx.contents == [message]
	assert api.calls() == ['PUT /api/bot/users/5']


@pytest.mark.parametrize('answer', UNREACHABLE_ANSWERS)
async def test_myrequests_tells_the_user_when_the_api_is_unreachable(api, answer):
	api.router.put('/api/bot/users/5').respond(204)
	api.router.get('/api/bot/users/5/requests').mock(side_effect=[answer])
	ctx = MovieContext()

	await my_requests(api, ctx)

	assert ctx.sent == [{'content': UNREACHABLE, 'embed': None, 'ephemeral': True, 'view': None}]
