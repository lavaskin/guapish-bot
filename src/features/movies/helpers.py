from datetime import datetime
from zoneinfo import ZoneInfo

import discord

from src.features.movies.movie_request import MovieRequest, Roll, UserRequests


REQUESTS_PAGE_MAX_LINES = 25
REQUESTS_PAGE_MAX_CHARS = 1600
REQUEST_TITLE_MAX_CHARS = 150
ROLL_COLOR = 0xF1C40F

# Requests reset at the start of each month in US Central Time, so their dates are shown in it too.
REQUESTS_ZONE = ZoneInfo('America/Chicago')


def format_odds(odds: float) -> str:
	"""The API's odds as it rounded them: one decimal place, or one significant figure below 0.05%."""
	text = f'{odds:.10f}'.rstrip('0')
	return text + '0' if text.endswith('.') else text

def render_requests_page(page: str, page_index: int, total_pages: int) -> str:
	header = f'**Current Raffle Requests ({page_index + 1}/{total_pages})**'
	return f'{header}\n{page}'

def truncate_request_title(title: str) -> str:
	if len(title) <= REQUEST_TITLE_MAX_CHARS:
		return title
	return title[:REQUEST_TITLE_MAX_CHARS - 3].rstrip() + '...'

def format_request_line(request: MovieRequest, index: int) -> str:
	return f'{index}. {truncate_request_title(request.title)} ({request.year})'

def format_request_date(date: datetime) -> str:
	local = date.astimezone(REQUESTS_ZONE)
	return f'{local:%B} {local.day}, {local.year}'

def format_request_age(months: int) -> str:
	if months <= 0:
		return 'This month'
	if months == 1:
		return '1 month ago'
	return f'{months} months ago'

def format_user_requests(user_requests: UserRequests) -> str:
	lines = [
		f'1. {chance.request.title} ({chance.request.year}) [{format_odds(chance.odds)}%, {chance.months} months]'
		for chance in user_requests.requests
	]
	lines.append(f'**Combined Chance**: {format_odds(user_requests.combined_odds)}%')
	if user_requests.excluded_last_winner:
		lines[-1] += ' *(Factoring in Weekly Odds)*'
	return '\n'.join(lines)

def rolled_embed(roll: Roll, *, roller_name: str) -> discord.Embed:
	request = roll.request
	embed = discord.Embed(
		title=f'{truncate_request_title(request.title)} ({request.year})',
		color=ROLL_COLOR,
	)
	embed.set_author(name='🎲 Raffle Roll')
	embed.add_field(name='Requested by', value=request.discord_user_name, inline=True)
	embed.add_field(
		name='Added',
		value=f'{format_request_date(request.date_requested)}\n*{format_request_age(roll.months)}*',
		inline=True,
	)

	entry_noun = 'entry' if roll.total_entries == 1 else 'entries'
	embed.add_field(
		name='Odds',
		value=f'{format_odds(roll.odds)}%\n*{roll.entries} of {roll.total_entries} {entry_noun}*',
		inline=True,
	)

	request_noun = 'request' if roll.request_count == 1 else 'requests'
	embed.set_footer(text=f'Rolled by {roller_name} • {roll.request_count} {request_noun} in the draw')
	return embed

def build_request_pages(requests: list[MovieRequest]) -> list[str]:
	pages: list[str] = []
	page_lines: list[str] = []
	page_chars = 0

	for index, request in enumerate(requests, start=1):
		line = format_request_line(request, index)
		line_length = len(line) + 1
		page_is_full = len(page_lines) >= REQUESTS_PAGE_MAX_LINES
		page_would_overflow = page_chars + line_length > REQUESTS_PAGE_MAX_CHARS

		if page_lines and (page_is_full or page_would_overflow):
			pages.append('\n'.join(page_lines))
			page_lines = []
			page_chars = 0

		page_lines.append(line)
		page_chars += line_length

	if page_lines:
		pages.append('\n'.join(page_lines))

	return pages
