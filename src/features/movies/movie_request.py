import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any


# What a field the API sends can't be read as; raised by the from_json methods.
UNREADABLE = (AttributeError, KeyError, TypeError, ValueError)

_FRACTION = re.compile(r'\.(\d+)')


def parse_utc(value: str) -> datetime:
	"""Read the API's UTC timestamps (`2026-11-29T18:04:05.1234567Z`) on any Python 3.10+."""
	if not isinstance(value, str):
		raise TypeError(f'Expected a timestamp, got {value!r}')
	text = _FRACTION.sub(lambda match: '.' + match.group(1)[:6].ljust(6, '0'), value.replace('Z', '+00:00'))
	date = datetime.fromisoformat(text)
	return date.replace(tzinfo=timezone.utc) if date.tzinfo is None else date.astimezone(timezone.utc)


def _text(value: Any) -> str:
	if not isinstance(value, (str, int)) or isinstance(value, bool):
		raise TypeError(f'Expected text, got {value!r}')
	return str(value)


def _whole(value: Any) -> int:
	if not isinstance(value, int) or isinstance(value, bool):
		raise TypeError(f'Expected a whole number, got {value!r}')
	return value


def _number(value: Any) -> float:
	if not isinstance(value, (int, float)) or isinstance(value, bool):
		raise TypeError(f'Expected a number, got {value!r}')
	return float(value)


@dataclass(slots=True)
class MovieRequest:
	id: int
	discord_user_id: str
	discord_user_name: str
	title: str
	year: int
	date_requested: datetime
	date_picked: datetime | None = None

	@classmethod
	def from_json(cls, data: dict[str, Any]) -> 'MovieRequest':
		return cls(
			id=_whole(data['id']),
			discord_user_id=_text(data['discordUserId']),
			discord_user_name=_text(data['discordUserName']),
			title=_text(data['title']),
			year=_whole(data['year']),
			date_requested=parse_utc(data['dateRequested']),
			date_picked=parse_utc(data['datePicked']) if data.get('datePicked') is not None else None,
		)


@dataclass(slots=True)
class RequestChance:
	"""A request in the draw, with its months (0 this month), entries and odds (%)."""
	request: MovieRequest
	months: int
	entries: int
	odds: float

	@classmethod
	def from_json(cls, data: dict[str, Any]) -> 'RequestChance':
		return cls(
			request=MovieRequest.from_json(data['request']),
			months=_whole(data['months']),
			entries=_whole(data['entries']),
			odds=_number(data['odds']),
		)


@dataclass(slots=True)
class UserRequests:
	requests: list[RequestChance]
	combined_odds: float
	excluded_last_winner: bool

	@classmethod
	def from_json(cls, data: dict[str, Any]) -> 'UserRequests':
		excluded = data['excludedLastWinner']
		if not isinstance(excluded, bool):
			raise TypeError(f'Expected true or false, got {excluded!r}')
		return cls(
			requests=[RequestChance.from_json(item) for item in data['requests']],
			combined_odds=_number(data['combinedOdds']),
			excluded_last_winner=excluded,
		)


@dataclass(slots=True)
class Roll:
	"""The request a roll picked, with its odds in a draw of `request_count` requests."""
	request: MovieRequest
	months: int
	entries: int
	odds: float
	total_entries: int
	request_count: int

	@classmethod
	def from_json(cls, data: dict[str, Any]) -> 'Roll':
		chance = RequestChance.from_json(data)
		return cls(
			request=chance.request,
			months=chance.months,
			entries=chance.entries,
			odds=chance.odds,
			total_entries=_whole(data['totalEntries']),
			request_count=_whole(data['requestCount']),
		)
