"""The Firestore export the API's movie request import reads."""
from datetime import datetime, timezone

from export_requests import build_export, export_request


def test_a_request_is_exported_with_its_id_and_date_as_firestore_returns_it():
	date = datetime(2026, 3, 31, 23, 30, 0, 123456, tzinfo=timezone.utc)

	exported = export_request('abc', {
		'user_id': 111, 'user_name': 'sam', 'title': 'Heat', 'year': '1995', 'date': date, 'picked': True,
	})

	assert exported == {
		'id': 'abc', 'user_id': '111', 'user_name': 'sam', 'title': 'Heat', 'year': 1995,
		'date': '2026-03-31T23:30:00.123456+00:00', 'picked': True,
	}


def test_missing_or_unreadable_fields_are_kept_for_the_import_to_report():
	exported = export_request('abc', {'year': 'soon', 'date': 'yesterday'})

	assert exported == {
		'id': 'abc', 'user_id': None, 'user_name': None, 'title': None, 'year': 'soon',
		'date': 'yesterday', 'picked': False,
	}


def test_a_year_or_picked_of_the_wrong_kind_is_written_as_it_is():
	exported = export_request('abc', {'year': 1995.5, 'picked': 'false'})

	assert (exported['year'], exported['picked']) == ('1995.5', 'false')
	assert export_request('abc', {'year': True})['year'] == 'True'
	assert export_request('abc', {'year': 1995.0})['year'] == 1995


def test_the_export_has_the_last_winner_and_the_requests_oldest_first():
	export = build_export([
		export_request('b', {'date': datetime(2026, 2, 1, tzinfo=timezone.utc)}),
		export_request('a', {'date': datetime(2026, 1, 1, tzinfo=timezone.utc)}),
	], 111)

	assert export['last_id'] == '111'
	assert [r['id'] for r in export['requests']] == ['a', 'b']
	assert build_export([], None)['last_id'] is None
