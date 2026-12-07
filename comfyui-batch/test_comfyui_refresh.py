import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import comfyui_batch as app

class RefreshTests(unittest.TestCase):
    def test_refresh_reloads_and_preserves_selection_and_parameters(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(app, 'STATE_FILE', Path(temp)/'state.json'):
            root = Path(temp)
            def write(name, inputs):
                (root/name).write_text(json.dumps({'1': {'class_type': 'Example', 'inputs': inputs}}), encoding='utf-8')
            write('a.json', {'text': '{{text}}', 'version': 1})
            write('removed.json', {})
            write('invalid.json', {})
            window = app.BatchApp()
            window.withdraw()
            try:
                window.scan_folder(root)
                window.select_all(True)
                window.rows['text']['text'].insert('1.0', 'keep me')
                write('a.json', {'text': '{{text}}', 'version': 2, 'new': '{{new}}'})
                (root/'removed.json').unlink()
                (root/'invalid.json').write_text('{bad', encoding='utf-8')
                write('added.json', {})
                window.refresh_folder()
                self.assertEqual(window.selected, {root/'a.json'})
                self.assertEqual(window.files[root/'a.json']['data']['1']['inputs']['version'], 2)
                self.assertIn(root/'added.json', window.files)
                self.assertNotIn(root/'removed.json', window.files)
                self.assertEqual(window.names, ['new', 'text'])
                self.assertEqual(window.rows['text']['text'].get('1.0', 'end-1c'), 'keep me')
                window.busy = True
                write('a.json', {'version': 3})
                window.refresh_folder()
                self.assertEqual(window.files[root/'a.json']['data']['1']['inputs']['version'], 2)
                window.busy = False
            finally:
                window.busy = False
                window.close()

if __name__ == '__main__':
    unittest.main()
