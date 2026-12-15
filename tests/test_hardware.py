"""Hardware policy and benchmark tests. No downloads or inference servers."""
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from freefall import hardware as hw

EXAMPLE = hw.ROOT / 'benchmark' / 'rtx-5070-ti.json'


class HardwareTests(unittest.TestCase):
    def test_nvidia_uses_best_single_device_and_copes_with_missing_utilization(self):
        with patch.object(hw.sys, 'platform', 'linux'), patch.object(
                hw, '_read', return_value="8192, 6200, 18\n16384, 10800, [N/A]\nbad") as read:
            gpu = hw._nvidia()
            self.assertEqual(gpu, dict(total_gib=16, free_gib=10.547, utilization_pct=None))
            self.assertEqual(read.call_args.args[0], '/usr/bin/nvidia-smi')
        with patch.object(hw.sys, 'platform', 'linux'), patch.object(hw, '_read', return_value=''):
            self.assertIsNone(hw._nvidia())

    def test_mac_uses_one_pool_even_under_rosetta(self):
        probes = {
            'hw.optional.arm64': '1', 'hw.memsize': str(64 * hw.GIB),
            'kern.memorystatus_vm_pressure_level': '1',
            '/usr/bin/vm_stat': ('Mach Virtual Memory Statistics: (page size of 16384 bytes)\n'
                                 'Pages free: 1048576.\nPages inactive: 1048576.\nPages speculative: 90000.')}
        with patch.object(hw.sys, 'platform', 'darwin'), patch.object(hw.platform, 'machine', return_value='x86_64'), \
             patch.object(hw.platform, 'system', return_value='Darwin'), patch.object(hw, '_nvidia') as nvidia, \
             patch.object(hw, '_read', side_effect=lambda *args: probes[args[-1]]):
            data = hw.report()
            nvidia.assert_not_called()
        self.assertEqual(data['memory'], dict(total_gib=64, available_gib=32, estimated=True,
                                              unified=True, pressure='normal'))
        self.assertIn('Metal', data['recommendation'])
        self.assertIn('compare Mini', data['recommendation'])
        self.assertIn('require Windows', ' '.join(data['warnings']))
        self.assertNotIn('Start with Direct', data['recommendation'])

    def test_memory_pressure_overrides_a_large_mac(self):
        with patch.object(hw.sys, 'platform', 'darwin'), patch.object(hw.platform, 'system', return_value='Darwin'), \
             patch.object(hw, '_mac', return_value=(128 * hw.GIB, 60 * hw.GIB, True, 'warning')):
            data = hw.report()
            self.assertNotIn('Q6_K', data['recommendation'])
            self.assertIn('pressure', ' '.join(data['warnings']))

    def test_memory_unknown(self):
        with patch.object(hw.sys, 'platform', 'darwin'), patch.object(hw.platform, 'machine', return_value='arm64'), \
             patch.object(hw, '_read', return_value=''), patch.object(hw.shutil, 'disk_usage', side_effect=OSError):
            data = hw.report()
        self.assertIsNone(data['memory']['available_gib'])
        self.assertIsNone(data['disk_free_gib'])
        self.assertIn('unknown', ' '.join(hw.summary(data)))

    def test_linux_memavailable(self):
        with patch.object(Path, 'read_text', return_value='MemTotal:  512 kB\nMemFree: 96 kB\nMemAvailable: 128 kB\n'):
            self.assertEqual(hw._linux(), (524288, 131072))

    def test_windows_hints_and_load(self):
        for free, expected in [(None, 'Cloud'), (7, 'Cloud'), (8, 'Q4_K_M'), (12, 'Q6_K')]:
            gpu = None if free is None else dict(free_gib=free, total_gib=32, utilization_pct=98)
            with self.subTest(free=free), patch.object(hw.sys, 'platform', 'win32'), \
                 patch.object(hw.platform, 'system', return_value='Windows'), \
                 patch.object(hw, '_windows', return_value=(64 * hw.GIB, 32 * hw.GIB, 92)), \
                 patch.object(hw, '_nvidia', return_value=gpu), patch.object(hw.shutil, 'disk_usage') as disk:
                disk.return_value.free = 4 * hw.GIB
                data = hw.report()
                self.assertIn('Direct', data['recommendation'])
                self.assertIn(expected, data['recommendation'])
                self.assertIn('CPU load', ' '.join(data['warnings']))
                self.assertIn('drive space', ' '.join(data['warnings']))
                if gpu:
                    self.assertIn('GPU is busy', ' '.join(data['warnings']))

    def test_probe_timeout(self):
        with patch.object(subprocess, 'run', side_effect=subprocess.TimeoutExpired('probe', 3)):
            self.assertEqual(hw._read('/usr/bin/vm_stat'), '')

    def test_real_cli_is_json(self):
        result = subprocess.run([sys.executable, '-B', '-m', 'freefall.hardware', '--json'],
                                cwd=hw.ROOT, check=True, capture_output=True, text=True, timeout=25)
        data = json.loads(result.stdout)
        self.assertIn('recommendation', data)
        self.assertNotIn(str(Path.home()), result.stdout)

    def test_comparison_from_saved_windows_runs(self):
        with patch('freefall.model.chat') as call:
            results = hw.compare([EXAMPLE])
            call.assert_not_called()
        self.assertEqual([r['warm_median_ms'] for r in results], [432.5, 447.5])
        self.assertTrue(all(r['hits'] == 9 for r in results))

    def test_comparison_reads_old_powershell_output_and_recomputes_hits(self):
        first, second = json.loads(EXAMPLE.read_text())['process_launch_runs']
        second['rows'][1]['x'] = 0
        with patch('builtins.open', side_effect=[io.BytesIO(json.dumps(r).encode('utf-16')) for r in [first, second]]):
            runs = hw.compare(['slower.json', 'faster.json'])
        self.assertEqual([r['hits'] for r in runs], [9, 8])
        self.assertEqual(runs[0]['file'], 'slower.json')

    def test_comparison_rejects_other_fixtures(self):
        with patch('builtins.open', return_value=io.BytesIO(b'{"sha256":"wrong"}')):
            with self.assertRaises(ValueError):
                hw.compare(['other.json'])


if __name__ == '__main__':
    unittest.main()
