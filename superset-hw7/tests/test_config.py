import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from superset_hw7 import ApiError, Client, ROOT, chart_payload, choose_database, layout, validate_config


class ConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.config = json.loads((ROOT / 'dashboard.json').read_text())

    def test_shared_server_scope(self):
        validate_config(self.config)
        invalid = copy.deepcopy(self.config)
        invalid['datasets']['taxi']['name'] = 'team07_taxi'
        with self.assertRaises(ApiError):
            validate_config(invalid)

    def test_external_sql_path_rejected(self):
        self.config['datasets']['taxi']['sql'] = '../README.md'
        with self.assertRaises(ApiError):
            validate_config(self.config)

    def test_layout_contains_each_chart_once(self):
        ids = {c['key']: i + 10 for i, c in enumerate(self.config['charts'])}
        pos = layout(self.config, ids)
        actual = [v['meta']['chartId'] for v in pos.values() if isinstance(v, dict) and v.get('type') == 'CHART']
        self.assertCountEqual(actual, ids.values())
        for node in pos.values():
            if isinstance(node, dict):
                for child in node.get('children', []):
                    self.assertIn(child, pos)

    def test_daily_filter_in_saved_form_and_query(self):
        spec = next(c for c in self.config['charts'] if c['key'] == 'daily')
        payload, context = chart_payload(spec, 19)
        self.assertEqual(context['queries'][0]['extras']['where'], spec['where'])
        self.assertEqual(json.loads(payload['params'])['adhoc_filters'][0]['sqlExpression'], spec['where'])

    def test_kpi_has_no_duplicate_subheader(self):
        for spec in self.config['charts']:
            if spec['viz'] == 'big_number_total':
                payload, _ = chart_payload(spec, 19)
                form = json.loads(payload['params'])
                self.assertEqual(form['subheader'], '')
                self.assertGreater(form['header_font_size'], 0)
                self.assertGreater(form['subheader_font_size'], 0)

    def test_hourly_labels_do_not_overlap(self):
        spec = next(c for c in self.config['charts'] if c['key'] == 'hourly')
        payload, _ = chart_payload(spec, 19)
        self.assertFalse(json.loads(payload['params'])['show_value'])

    def test_connections_visible_via_datasets(self):
        client = Mock()
        client.listing.side_effect = [[], [{'database': {'id': 1, 'database_name': 'Cloudberry idp (team-05)'}}]]
        self.assertEqual(choose_database(client, None), 1)

    def test_ambiguous_connection_stops_before_write(self):
        client = Mock()
        client.listing.return_value = [{'id': 1, 'database_name': 'Cloudberry idp'}, {'id': 2, 'database_name': 'other idp'}]
        with self.assertRaises(ApiError):
            choose_database(client, None)
        client.request.assert_not_called()

    def test_duplicate_object_not_updated_arbitrarily(self):
        client = Client('http://localhost:18088')
        client.listing = Mock(return_value=[{'id': 1, 'table_name': 'team15_hw7_taxi'}, {'id': 2, 'table_name': 'team15_hw7_taxi'}])
        with self.assertRaises(ApiError):
            client.find('dataset', 'table_name', 'team15_hw7_taxi')

    def test_no_credentials_in_base_url(self):
        with self.assertRaises(ApiError):
            Client('http://student:secret@localhost:18088')


if __name__ == '__main__':
    unittest.main()
