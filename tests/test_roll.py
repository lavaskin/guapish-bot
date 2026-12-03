"""/roll must never leave a pick unannounced, and announces it as a card."""
import json

import httpx
import pytest

from movie_fakes import ROLLER_ID, MovieContext, make_cog, request_json, roll_json
from src.features.movies import cog as movies_cog
from src.features.movies.helpers import rolled_embed
from src.features.movies.movie_request import Roll


async def roll(api, ctx):
	await movies_cog.MoviesCog.roll.callback(make_cog(api), ctx)


def roller(**kwargs) -> MovieContext:
	return MovieContext(user_id=ROLLER_ID, name='roller', **kwargs)


async def test_roll_acknowledges_before_calling_the_api(api):
	events = []

	def answer(request):
		events.append('roll')
		return httpx.Response(200, json=roll_json())

	route = api.router.post('/api/bot/roll').mock(side_effect=answer)

	await roll(api, roller(events=events))

	assert events == ['defer', 'roll']
	assert json.loads(route.calls.last.request.content) == {'discordUserId': '1', 'discordUserName': 'roller'}


async def test_expired_interaction_rolls_nothing(api):
	route = api.router.post('/api/bot/roll')

	with pytest.raises(RuntimeError, match='Unknown interaction'):
		await roll(api, roller(defer_fails=True))

	assert not route.called


async def test_only_allowed_rollers_can_roll(api):
	ctx = MovieContext(user_id=99)

	await roll(api, ctx)

	assert ctx.sent == [{'content': 'You are not allowed to use this command!', 'embed': None, 'ephemeral': True, 'view': None}]
	assert api.calls() == []


async def test_announced_pick_is_kept(api):
	api.router.post('/api/bot/roll').respond(200, json=roll_json(request_json(7, title='Heat', year=1995)))
	undo = api.router.delete('/api/bot/roll/7')
	ctx = roller()

	await roll(api, ctx)

	assert not undo.called
	assert len(ctx.sent) == 1
	assert ctx.sent[0]['embed'].title == 'Heat (1995)'


async def test_unannounced_pick_is_undone(api, capsys):
	api.router.post('/api/bot/roll').respond(200, json=roll_json(request_json(7)))
	undo = api.router.delete('/api/bot/roll/7').respond(204)

	with pytest.raises(RuntimeError, match='discord unavailable'):
		await roll(api, roller(respond_fails=True))

	assert api.calls() == ['POST /api/bot/roll', 'DELETE /api/bot/roll/7']
	assert undo.called
	assert 'Undid the roll of Heat (1995) [7]' in capsys.readouterr().out


@pytest.mark.parametrize('undo_response', [
	httpx.Response(409, json={'error': "That request isn't the latest roll, so its roll can't be undone."}),
	httpx.Response(500),
	httpx.ConnectError('refused'),
])
async def test_a_failed_undo_is_logged(api, capsys, undo_response):
	api.router.post('/api/bot/roll').respond(200, json=roll_json(request_json(7)))
	api.router.delete('/api/bot/roll/7').mock(side_effect=[undo_response])

	with pytest.raises(RuntimeError, match='discord unavailable'):
		await roll(api, roller(respond_fails=True))

	assert 'Could not undo the roll of Heat (1995) [7], it is picked but was never announced' in capsys.readouterr().out


async def test_a_pick_the_bot_cannot_read_is_undone(api):
	api.router.post('/api/bot/roll').respond(200, json={'request': {'id': 7}})
	undo = api.router.delete('/api/bot/roll/7').respond(204)
	ctx = roller()

	await roll(api, ctx)

	assert undo.called
	assert ctx.contents == [movies_cog.UNREACHABLE_MESSAGE]


@pytest.mark.parametrize('message', ['There are no valid requests at the moment.', 'Someone else just rolled. Try again.'])
async def test_the_apis_refusals_are_shown_as_they_are(api, message):
	api.router.post('/api/bot/roll').respond(409, json={'error': message})
	ctx = roller()

	await roll(api, ctx)

	assert ctx.contents == [message]
	assert ctx.sent[0]['ephemeral'] is False


@pytest.mark.parametrize('response', [httpx.ConnectError('refused'), httpx.ReadTimeout('slow'), httpx.Response(500), httpx.Response(200, text='<html>')])
async def test_an_unreachable_api_is_not_mistaken_for_no_requests(api, response):
	api.router.post('/api/bot/roll').mock(side_effect=[response])
	ctx = roller()

	await roll(api, ctx)

	assert ctx.contents == ["The request list isn't reachable right now, try again in a bit."]


def test_roll_card_shows_when_the_request_was_added_in_central_time():
	# 03:30 UTC on 4 March is still 3 March in Chicago.
	roll = Roll.from_json(roll_json(
		request_json(title='Movie abc', year=2000, name='user5', date='2026-03-04T03:30:00Z'),
		months=14, entries=19, odds=47.5, total_entries=40, request_count=6,
	))

	embed = rolled_embed(roll, roller_name='roller')

	assert embed.author.name == '🎲 Raffle Roll'
	assert embed.title == 'Movie abc (2000)'
	assert [field.name for field in embed.fields] == ['Requested by', 'Added', 'Odds']
	assert embed.fields[0].value == 'user5'
	assert embed.fields[1].value == 'March 3, 2026\n*14 months ago*'
	assert embed.fields[2].value == '47.5%\n*19 of 40 entries*'
	assert embed.footer.text == 'Rolled by roller • 6 requests in the draw'


def test_roll_card_wording_for_a_fresh_lone_request():
	embed = rolled_embed(Roll.from_json(roll_json()), roller_name='roller')

	assert embed.fields[1].value.endswith('*This month*')
	assert embed.fields[2].value == '100.0%\n*1 of 1 entry*'
	assert embed.footer.text == 'Rolled by roller • 1 request in the draw'


def test_roll_card_shows_tiny_odds_as_the_api_rounded_them():
	embed = rolled_embed(Roll.from_json(roll_json(entries=1, odds=0.03, total_entries=3000)), roller_name='roller')

	assert embed.fields[2].value == '0.03%\n*1 of 3000 entries*'


def test_roll_card_truncates_long_titles():
	embed = rolled_embed(Roll.from_json(roll_json(request_json(title='x' * 300, year=2000))), roller_name='roller')

	assert len(embed.title) <= 256
	assert embed.title.endswith('... (2000)')
