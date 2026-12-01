import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import comfyui_batch as app

class AgentTests(unittest.TestCase):
    def test_submit_json_and_empty_response(self):
        client = app.AgentClient('http://example.test:8317', '30', 'tmp0')
        graph = {'1': {'class_type': 'Example', 'inputs': {'image': 'https://example.test/a.png'}}}
        with patch.object(app.ComfyClient, 'call', return_value={}) as call:
            task_id = client.submit(graph)
            route, body = call.call_args.args
            self.assertEqual(route, '/comfyui/v1/workflow/30/task/submit')
            self.assertEqual(body['TaskId'], task_id)
            self.assertEqual(body['Storage'], 'tmp0')
            self.assertEqual(body['Data']['Workflows'][0]['Raw'], graph)

    def test_business_error_http_200(self):
        client = app.AgentClient('http://example.test')
        with patch.object(app.ComfyClient, 'call', return_value={'Code': 400, 'Message': 'bad workflow'}):
            with self.assertRaisesRegex(RuntimeError, 'bad workflow'):
                client.submit({})

    def test_status_and_failure_logs(self):
        response = {'Status': 'Success', 'Data': {'Datas': [{'Texts': ['API detailed diagnostic message', 'success|failure_other']}]}}
        client = app.AgentClient('http://example.test')
        with patch.object(client, 'call', return_value=response):
            history = client.wait('id', 5, print)
        result = app.agent_result(history)
        self.assertTrue(result['generation_failed'])
        self.assertEqual(result['fallback']['text'], 'API detailed diagnostic message')
        with tempfile.TemporaryDirectory() as folder:
            record = {'file': 'test.json'}
            app.save_task_logs(Path(folder), 0, record, {}, history)
            self.assertIn('API detailed diagnostic message', Path(record['log_file']).read_text(encoding='utf-8'))
        with patch.object(client, 'call', return_value={'Status': 'Failure', 'Reason': 'upload failed'}):
            with self.assertRaisesRegex(app.ExecutionFailure, 'upload failed'):
                client.wait('id', 5, print)
        with patch.object(client, 'call', return_value={'Status': 'NotFound'}):
            with self.assertRaises(ConnectionError):
                client.wait('id', 5, print)

    def test_image_filenames_determine_result(self):
        def check(urls, expected):
            history = {'agent_response': {'Data': {'Datas': [{'Images': [{'OrigImage': u} for u in urls], 'Texts': ['failure_network']} ]}}}
            result = app.agent_result(history)
            self.assertEqual([x['status'] for x in result['image_statuses']], expected)
            self.assertFalse(result['unobserved_task_nodes'])
            return history, result
        check(['https://host/failure_folder/good.png?hint=failure'], ['success'])
        history, result = check(['https://host/a.png', 'https://host/failure_network.png', 'https://host/failure_safety.png', 'https://host/failure.png', 'https://host/%66ailure_other.png'], ['success', 'failure_network', 'failure_safety', 'failure_other', 'failure_other'])
        with tempfile.TemporaryDirectory() as folder:
            record = {'file': 'test.json'}
            app.save_task_logs(Path(folder), 0, record, {}, history)
            text = Path(record['log_file']).read_text(encoding='utf-8')
            self.assertIn('failure_network', text)
            self.assertIn('failure_safety', text)
        check([], ['failure_no_image'])

    def test_unknown_text_is_not_success(self):
        result = app.agent_result({'agent_response': {'Data': {'Datas': [{'Texts': ['Some log contains success but no status output']}]}}})
        self.assertTrue(result['generation_failed'])
        self.assertEqual(result['failed_images'][0]['status'], 'failure_no_image')

if __name__ == '__main__':
    unittest.main()
