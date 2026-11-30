"""Export the movie requests and the last winner from Firestore to one JSON file.

Reads the requests and metadata collections that DEV_MODE selects, with the
bot's own firebase.json, and writes what the API's import needs. Dates are
written as Firestore returns them: the API reads their wall-clock fields as
US Central Time, which is what the bot saved.

Usage: python export_requests.py <file>
"""
import json
import sys
from datetime import datetime
from pathlib import Path

from src.core.config import AppConfig
from src.core.firebase import Firebase
from src.features.movies.store import MoviesStore


def _text(value) -> str | None:
	return None if value is None else str(value)


def _year(value) -> int | str | None:
	if isinstance(value, bool) or (isinstance(value, float) and not value.is_integer()):
		return _text(value)
	try:
		return int(value)
	except (TypeError, ValueError):
		return _text(value)


def _date(value) -> str | None:
	return value.isoformat() if isinstance(value, datetime) else _text(value)


def _picked(value) -> bool | str:
	if value is None:
		return False
	return value if isinstance(value, bool) else str(value)


def export_request(document_id: str, data: dict) -> dict:
	return {
		'id': document_id,
		'user_id': _text(data.get('user_id')),
		'user_name': _text(data.get('user_name')),
		'title': _text(data.get('title')),
		'year': _year(data.get('year')),
		'date': _date(data.get('date')),
		'picked': _picked(data.get('picked')),
	}


def build_export(requests: list[dict], last_id) -> dict:
	return {
		'last_id': _text(last_id),
		'requests': sorted(requests, key=lambda r: (r['date'] or '', r['id'])),
	}


def main(argv: list[str]) -> int:
	if len(argv) != 2:
		print('Usage: python export_requests.py <file>', file=sys.stderr)
		return 2

	store = MoviesStore(Firebase(), AppConfig())
	requests = [export_request(doc.id, doc.to_dict() or {}) for doc in store.get_requests_ref().stream()]
	meta = store.get_metadata_doc().get()
	last_id = (meta.to_dict() or {}).get('last_id') if meta.exists else None

	export = build_export(requests, last_id)
	Path(argv[1]).write_text(json.dumps(export, indent='\t', ensure_ascii=False) + '\n', encoding='utf-8')

	picked = sum(r['picked'] is True for r in export['requests'])
	print(f'Exported {len(requests)} requests ({picked} picked) from {store.requests_collection}, '
		f'last winner {export["last_id"] or "(nobody)"}, to {argv[1]}')
	return 0


if __name__ == '__main__':
	sys.exit(main(sys.argv))
