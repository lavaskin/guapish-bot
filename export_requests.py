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

from firebase_admin import credentials, firestore, initialize_app

from src.core.config import AppConfig


def _text(value) -> str | None:
	return None if value is None else str(value)


def _year(value) -> int | str | None:
	try:
		return int(value)
	except (TypeError, ValueError):
		return _text(value)


def _date(value) -> str | None:
	return value.isoformat() if isinstance(value, datetime) else _text(value)


def export_request(document_id: str, data: dict) -> dict:
	return {
		'id': document_id,
		'user_id': _text(data.get('user_id')),
		'user_name': _text(data.get('user_name')),
		'title': _text(data.get('title')),
		'year': _year(data.get('year')),
		'date': _date(data.get('date')),
		'picked': bool(data.get('picked', False)),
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

	config = AppConfig()
	requests_collection = config.require_env('REQUESTS_COLLECTION')
	metadata_collection = config.require_env('METADATA_COLLECTION')

	initialize_app(credentials.Certificate('./firebase.json'))
	db = firestore.client()
	requests = [export_request(doc.id, doc.to_dict() or {}) for doc in db.collection(requests_collection).stream()]
	meta = db.collection(metadata_collection).document('meta').get()
	last_id = (meta.to_dict() or {}).get('last_id') if meta.exists else None

	export = build_export(requests, last_id)
	Path(argv[1]).write_text(json.dumps(export, indent='\t', ensure_ascii=False) + '\n', encoding='utf-8')

	picked = sum(r['picked'] for r in export['requests'])
	print(f'Exported {len(requests)} requests ({picked} picked) from {requests_collection}, '
		f'last winner {export["last_id"] or "(nobody)"}, to {argv[1]}')
	return 0


if __name__ == '__main__':
	sys.exit(main(sys.argv))
