"""Host regression tests: no real network, root privileges or installed apps."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'board/aios/overlay/usr/lib/nodia'))
import app_service
import network
import profiles
import sharing
import source


class RuntimeFailures(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_budget(self):
        info = dict(context_length=2048, weights=1024 * profiles.MIB, embedding_length=1024,
                    block_count=16, **{'attention.head_count': 16, 'attention.head_count_kv': 16,
                                       'attention.key_length': None, 'attention.value_length': None})
        model = self.root / 'model'
        model.touch()
        with patch.multiple(profiles, CURRENT=model, metadata=lambda _: info):
            values = profiles.defaults()[0]
            for backend in ('cpu', 'auto', 'vulkan'):
                values.update(memory=128, backend=backend)
                with self.assertRaises(ValueError):
                    profiles.check_settings(values)
                self.assertEqual(profiles.check_settings(values, enforce_memory=False), info)
            values.update(backend='cpu', memory=1186)
            profiles.check_settings(values)
            values['memory'] -= 1
            with self.assertRaises(ValueError):
                profiles.check_settings(values)
            values.update(backend='vulkan', memory=140)
            profiles.check_settings(values)
            values['kv-device'] = 'cpu'
            with self.assertRaises(ValueError):
                profiles.check_settings(values)

    def test_activation(self):
        src = self.root / 'src'
        src.mkdir()
        (src / 'Makefile').touch()
        apps = self.root / 'apps'
        app = apps / 'test'
        current, meta = app / 'current', app / 'meta.json'

        def build(job, *_):
            (job / 'stage' / 'result').write_text('ok')

        with patch.multiple(source, APPS=apps, BUILD=apps / '.build', LOGS=self.root / 'logs',
                            root=Mock(), mounted=Mock(), run=Mock(), _builder_ids=lambda: (1, 1),
                            _run=build, _require_tools=Mock()), patch.object(source.os, 'chown'), \
                patch.object(app_service, 'idle'):
            with patch.object(source, 'save', side_effect=OSError(28, 'full')), self.assertRaises(OSError):
                source.manage('install', [str(src), 'test'])
            self.assertFalse(app.exists())
            first = source.manage('install', [str(src), 'test'])
            second = source.manage('update', ['test'])
            self.assertEqual(current.resolve(), second)
            # Recreate the flat metadata used by installations before this fix.
            data = meta.read_bytes()
            meta.unlink()
            meta.write_bytes(data)
            meta.chmod(0o600)
            for folder in (first, second):
                (folder / source.VERSION_META).unlink()
            for action in ('rollback', 'update'):
                with patch.object(source, 'save', side_effect=OSError(28, 'full')), self.assertRaises(OSError):
                    source.manage(action, ['test'])
                self.assertEqual(current.resolve(), second)
                self.assertEqual(meta.read_bytes(), data)
            replace = Path.replace

            def fail_switch(link, dest):
                if dest == current:
                    raise OSError(28, 'full')
                return replace(link, dest)

            with patch.object(Path, 'replace', fail_switch), self.assertRaises(OSError):
                source.manage('rollback', ['test'])
            self.assertEqual(current.resolve(), second)
            self.assertEqual(meta.read_bytes(), data)
            source.manage('rollback', ['test'])
            self.assertEqual(current.resolve(), first)
            self.assertEqual(json.loads(meta.read_text())['active'], first.name)
            source.manage('rollback', ['test'])
            self.assertEqual(current.resolve(), second)
            self.assertEqual(json.loads(meta.read_text())['active'], second.name)

    def test_wifi(self):
        wpa = self.root / 'wifi'
        wpa.touch()
        control = Mock()
        with patch.multiple(network, WPA=wpa, run=Mock(), wifi_state=dict,
                            wifi_process=lambda _: True, control=control), \
                patch.object(sharing, 'check_firewall'), patch.object(network.time, 'sleep'), \
                patch.object(network.subprocess, 'run') as status:
            status.return_value = Mock(returncode=0, stdout='wpa_state=SCANNING')
            with self.assertRaises(ValueError):
                network.start_wifi('fake', selected=0)
            self.assertEqual(control.call_args_list[-2:],
                             [call('fake', 'select_network', '0'), call('fake', 'enable_network', 'all')])
            status.side_effect = OSError('status failed')
            with self.assertRaises(OSError):
                network.start_wifi('fake', selected=1)
            self.assertEqual(control.call_args, call('fake', 'enable_network', 'all'))
            status.side_effect = subprocess.TimeoutExpired('wpa_cli', 5)
            control.reset_mock()
            with self.assertRaises(subprocess.TimeoutExpired):
                network.start_wifi('fake', selected=1)
            self.assertEqual(control.call_args, call('fake', 'enable_network', 'all'))
            status.side_effect = None
            status.return_value.stdout = 'wpa_state=COMPLETED\nid=1'
            control.reset_mock()
            network.start_wifi('fake', selected=1, dhcp=False)
            self.assertEqual(control.call_args, call('fake', 'enable_network', 'all'))


if __name__ == '__main__':
    unittest.main()
