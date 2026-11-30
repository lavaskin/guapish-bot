import discord

from src.core.api import ApiError, ApiUnavailable
from src.core.bot import GuapishBot
from src.core.pagination import PaginationView
from src.features.movies.helpers import build_request_pages, format_user_requests, render_requests_page, rolled_embed
from src.features.movies.requests_api import MovieRequestsApi, UnreadableRoll


UNREACHABLE_MESSAGE = "The request list isn't reachable right now, try again in a bit."

# Discord drops an interaction that isn't answered within 3 seconds. Commands that answer
# without deferring make at most two calls first, so each gets well under half of that,
# leaving time to tell the user the API was too slow.
RESPOND_TIMEOUT = 1.2


class MoviesCog(discord.Cog):
	def __init__(self, bot: GuapishBot):
		self.bot = bot
		self.requests_api = MovieRequestsApi(bot.api)

	@discord.slash_command(description='Requests movie for the month. Requests reset at the start of each month (US/Central Time).')
	async def request(self, ctx, title: str, year: int):
		user = str(ctx.author.id)

		roles = [str(role.id) for role in ctx.author.roles]
		if self.bot.app_config.patreon_role not in roles:
			await ctx.respond('You must be a Patreon sub to use this command! Subscribe here:\n\t*https://www.patreon.com/GUAPISH*', ephemeral=True)
			return

		try:
			request = await self.requests_api.add_request(user, ctx.author.name, title, year, timeout=RESPOND_TIMEOUT)
		except (ApiError, ApiUnavailable) as error:
			await report(ctx, 'request', error)
			return

		print(f'LOG > Requested by {ctx.author.name} ({user}): {request.title} ({request.year})')
		await ctx.respond(f':up_arrow: Requested **{request.title} ({request.year})**!')

	@discord.slash_command(name='requests', description='View all the movies currently requested in the raffle.')
	async def all_requests(
		self,
		ctx,
		sort: str = discord.Option(description='Sort requests by date added.', choices=['asc', 'desc'], default='desc'),
	):
		try:
			await self.requests_api.see_user(str(ctx.author.id), ctx.author.name, timeout=RESPOND_TIMEOUT)
			requests = await self.requests_api.get_requests(sort, timeout=RESPOND_TIMEOUT)
		except (ApiError, ApiUnavailable) as error:
			await report(ctx, 'requests', error)
			return

		if not requests:
			await ctx.respond('There are no current requests in the raffle.', ephemeral=True)
			return

		pages = build_request_pages(requests)
		view = PaginationView(
			pages,
			ctx.author.id,
			render_requests_page,
			unauthorized_message='Only the person who opened this request list can change pages.',
		)
		await ctx.respond(view.render_current_page(), view=view, ephemeral=True)
		view.message = await ctx.interaction.original_response()

	@discord.slash_command(name='myrequests', description='View all your current requests, as well as their percent chance of being picked.')
	async def my_requests(
		self,
		ctx,
		factor_in_weekly_odds: str = discord.Option(default="false", choices=["true", "false"], description="More accurate calculation for chance of movies being picked week by week",
	),
	):
		uid = str(ctx.author.id)

		try:
			await self.requests_api.see_user(uid, ctx.author.name, timeout=RESPOND_TIMEOUT)
			user_requests = await self.requests_api.get_user_requests(
				uid,
				exclude_last_winner=factor_in_weekly_odds.lower() == 'true',
				timeout=RESPOND_TIMEOUT,
			)
		except (ApiError, ApiUnavailable) as error:
			await report(ctx, 'myrequests', error)
			return

		if not user_requests.requests:
			await ctx.respond('You have no current requests!', ephemeral=True)
			return

		await ctx.respond(format_user_requests(user_requests))

	@discord.slash_command(name='roll', description='Draws a movie request from the raffle. Only usable by certain users.')
	async def roll(self, ctx):
		user = str(ctx.author.id)

		if user not in self.bot.app_config.allowed_rollers:
			await ctx.respond('You are not allowed to use this command!', ephemeral=True)
			return

		# The API saves the pick as it rolls, so acknowledge first: if the interaction has
		# already expired this raises here, before anything is picked.
		await ctx.defer()

		try:
			roll = await self.requests_api.roll(user, ctx.author.name)
		except UnreadableRoll as error:
			print(f' ERR (roll) > {error}')
			if error.request_id is not None:
				await self.undo_roll(error.request_id, f'request {error.request_id}')
			await ctx.respond(UNREACHABLE_MESSAGE)
			return
		except (ApiError, ApiUnavailable) as error:
			await report(ctx, 'roll', error, ephemeral=False)
			return

		picked = f'{roll.request.title} ({roll.request.year}) [{roll.request.id}]'
		print(f'LOG > Rolled {picked}')

		try:
			await ctx.respond(embed=rolled_embed(roll, roller_name=ctx.author.name))
		except Exception:
			# A pick nobody was told about would have to be undone by hand,
			# so undo it and let the roller roll again.
			print(f' ERR (roll) > Could not announce {picked}, undoing the roll')
			await self.undo_roll(roll.request.id, picked)
			raise

	async def undo_roll(self, request_id: int, picked: str) -> None:
		try:
			await self.requests_api.undo_roll(request_id)
		except (ApiError, ApiUnavailable) as error:
			print(f' ERR (roll) > Could not undo the roll of {picked}, it is picked but was never announced: {error}')
			return
		print(f'LOG > Undid the roll of {picked}')


async def report(ctx, command: str, error: ApiError | ApiUnavailable, *, ephemeral: bool = True) -> None:
	"""Show the API's refusal as it worded it, or say the request list can't be reached."""
	if isinstance(error, ApiError):
		print(f'LOG > ({command}) Refused for {ctx.author.name}: {error.message}')
		await ctx.respond(error.message, ephemeral=ephemeral)
		return

	print(f' ERR ({command}) > {error}')
	await ctx.respond(UNREACHABLE_MESSAGE, ephemeral=ephemeral)
