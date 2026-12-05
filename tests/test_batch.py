"""Run the real Ansible control flow with isolated, offline service doubles.

Run with a Python that has PyYAML: python -m unittest discover -s tests -v
Requires ansible-playbook and the collections from collections/requirements.yaml.
No credentials or network are used. Live issuance is validated separately in AAP.
"""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
MOCK = '''from ansible.module_utils.basic import AnsibleModule
import json, os
from pathlib import Path
spec = {k: dict(type=t) for k,t in {
    'path':'str', 'url':'str', 'auth_method':'str', 'token':'str',
    'engine_mount_point':'str', 'content':'str', 'acme_directory':'str',
    'acme_version':'int', 'certificate_content':'str', 'ari_algorithm':'str',
    'remaining_days':'int', 'remaining_percentage':'float', 'use_ari':'bool'}.items()}
spec['token']['no_log'] = True
m = AnsibleModule(argument_spec=spec, supports_check_mode=True)
p = m.params
name = Path(__file__).stem
with open(os.environ['ACME_TEST_LOG'], 'a') as f:
    f.write(json.dumps(dict(module=name, params=p)) + '\\n')
if name == 'vault_kv2_get':
    if p['path'].startswith('denied'):
        m.fail_json(msg='Permission denied')
    m.exit_json(changed=False, data={'data': {'cert': p['path']}}, metadata={'version': 7})
elif name == 'x509_certificate_info':
    short = p['content'].startswith('short')
    m.exit_json(changed=False, not_before='20260101000000Z',
                not_after='20260107000000Z' if short else '20260401000000Z')
elif name == 'acme_certificate_renewal_info':
    if p['certificate_content'].startswith('fallback') and p['use_ari'] is not False:
        m.fail_json(msg='Simulated ARI outage')
    m.exit_json(changed=False, should_renew=not p['certificate_content'].startswith('skip'),
                supports_ari=p['use_ari'] is not False, msg='Offline test decision')
'''


class BatchTests(unittest.TestCase):
    def run_batch(self, entries, check=True, defaults=None, extra=None, environment=None, single=False):
        with tempfile.TemporaryDirectory(prefix='acme-test-') as tmp:
            tmp = Path(tmp)
            collections = tmp / 'collections'
            for ns, coll, module in [('community', 'hashi_vault', 'vault_kv2_get'),
                                     ('community', 'hashi_vault', 'vault_kv2_write'),
                                     ('community', 'crypto', 'x509_certificate_info'),
                                     ('community', 'crypto', 'acme_certificate_renewal_info')]:
                path = collections / 'ansible_collections' / ns / coll / 'plugins' / 'modules'
                path.mkdir(parents=True, exist_ok=True)
                (path / (module + '.py')).write_text(MOCK)
            catalog = tmp / 'catalog.yaml'
            catalog.write_text(yaml.safe_dump(dict(certificate_defaults=defaults or {}, certificates=entries,
                                                  acme_environment=environment or '')))
            variables = dict(certificate_catalog=str(catalog), vault_url='https://unused.invalid',
                             vault_auth_method='token', vault_token='offline', vault_mount='kv',
                             acme_directory='https://unused.invalid', acme_notify=False)
            variables.update(extra or {})
            varsfile = tmp / 'vars.json'
            varsfile.write_text(json.dumps(variables))
            env = dict(os.environ, ANSIBLE_LOCAL_TEMP=str(tmp / 'local'),
                       ANSIBLE_REMOTE_TEMP=str(tmp / 'remote'),
                       ANSIBLE_COLLECTIONS_PATH=str(collections) + os.pathsep + os.environ.get('ANSIBLE_COLLECTIONS_PATH', ''),
                       ANSIBLE_NOCOLOR='1', ACME_TEST_LOG=str(tmp / 'calls.jsonl'))
            playbook = '003-create-acme-certificate-ari.yaml' if single else '003-renew-acme-certificates.yaml'
            cmd = ['ansible-playbook', '-i', 'localhost,', '-c', 'local',
                   str(ROOT / playbook), '-e', '@' + str(varsfile),
                   '-e', 'ansible_python_interpreter=' + os.sys.executable]
            if check:
                cmd.append('--check')
            result = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=90)
            calls = [json.loads(line) for line in (tmp / 'calls.jsonl').read_text().splitlines()] if (tmp / 'calls.jsonl').exists() else []
            return result, calls

    @staticmethod
    def cert(name, **kwargs):
        return dict(fqdn=name + '.example.com', zone='example.com', **kwargs)

    def test_skip_then_due_in_check_mode(self):
        result, calls = self.run_batch([self.cert('skip'), self.cert('due')])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('"status": "skipped"', result.stdout)
        self.assertIn('"status": "would_renew"', result.stdout)
        self.assertEqual(sum(c['module'] == 'vault_kv2_get' for c in calls), 2)
        self.assertRegex(result.stdout, r'Allocate a private directory[^\n]*\n+skipping:')
        self.assertRegex(result.stdout, r'changed=0\s')

    def test_failure_continues_and_final_job_fails(self):
        result, calls = self.run_batch([self.cert('denied'), self.cert('due')])
        self.assertNotEqual(result.returncode, 0, result.stdout)
        self.assertIn('"status": "failed"', result.stdout)
        self.assertIn('"status": "would_renew"', result.stdout)
        self.assertEqual(sum(c['module'] == 'vault_kv2_get' for c in calls), 2)

    def test_fallback_and_optional_settings_do_not_leak(self):
        result, calls = self.run_batch([self.cert('fallback', remaining_days=12), self.cert('short'), self.cert('due')])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        ari = [c['params'] for c in calls if c['module'] == 'acme_certificate_renewal_info']
        self.assertEqual(len(ari), 4)
        self.assertFalse(ari[1]['use_ari'])
        self.assertEqual(ari[0]['remaining_days'], 12)
        self.assertIsNone(ari[2]['remaining_days'])
        self.assertEqual(ari[2]['remaining_percentage'], 0.5)
        self.assertAlmostEqual(ari[3]['remaining_percentage'], 1 / 3)

    def test_live_run_outside_window_does_not_issue(self):
        result, calls = self.run_batch([self.cert('skip-a'), self.cert('skip-b')], check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r'Allocate a private directory[^\n]*\n+skipping:')
        self.assertRegex(result.stdout, r'changed=0\s')
        self.assertEqual(sum(c['module'] == 'acme_certificate_renewal_info' for c in calls), 2)

    def test_invalid_catalogs_fail_before_service_calls(self):
        cases = [[], [self.cert('duplicate'), self.cert('duplicate')],
                 [self.cert('wrong', force_allow_renewal=True)],
                 [dict(fqdn='bad/name.example.com', zone='example.com')],
                 [dict(fqdn='valid.example.com', zone='other.example.com')],
                 [dict(fqdn='Upper.example.com', zone='example.com')],
                 [self.cert('pinned', vault_kv_version=3)],
                 [self.cert('typo', key_type='EC')],
                 [self.cert('size', key_type='RSA', rsa_key_size=1024)],
                 [self.cert('pct', remaining_percentage=33)]]
        for entries in cases:
            with self.subTest(entries=entries):
                result, calls = self.run_batch(entries)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(calls, [])

    def test_force_renewal_rejected_before_service_calls(self):
        result, calls = self.run_batch([self.cert('due')], extra={'force_allow_renewal': True})
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls, [])

    def test_staging_catalog_rejects_other_directories(self):
        result, calls = self.run_batch([self.cert('due')], environment='staging')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls, [])

    def test_production_catalog_rejects_staging_directory(self):
        result, calls = self.run_batch([self.cert('due')], environment='production',
                                      extra={'acme_directory': 'https://acme-staging-v02.api.letsencrypt.org/directory'})
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(calls, [])

    def test_production_catalog_accepts_production_directory(self):
        result, calls = self.run_batch([self.cert('due')], environment='production',
                                      extra={'acme_directory': 'https://acme-v02.api.letsencrypt.org/directory'})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('"status": "would_renew"', result.stdout)
        self.assertEqual(sum(c['module'] == 'vault_kv2_get' for c in calls), 1)

    def test_missing_issuance_inputs_fail_before_order_and_continue(self):
        result, calls = self.run_batch([self.cert('due'), self.cert('skip')], check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('"status": "failed"', result.stdout)
        self.assertIn('"status": "skipped"', result.stdout)
        self.assertIn('Require issuance credentials', result.stdout)
        self.assertEqual(result.stdout.count('TASK [Allocate a private directory'), 1)
        self.assertRegex(result.stdout, r'Allocate a private directory[^\n]*\n+skipping:')
        self.assertRegex(result.stdout, r'changed=0\s')
        self.assertEqual(sum(c['module'] == 'vault_kv2_get' for c in calls), 2)

    def test_single_certificate_entry_point_in_check_mode(self):
        result, calls = self.run_batch([], single=True, extra={'fqdn': 'due.example.com', 'zone': 'example.com'})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('"status": "would_renew"', result.stdout)
        self.assertEqual(sum(c['module'] == 'vault_kv2_get' for c in calls), 1)
        self.assertRegex(result.stdout, r'changed=0\s')


if __name__ == '__main__':
    unittest.main()
