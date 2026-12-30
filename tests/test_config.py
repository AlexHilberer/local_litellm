"""Offline checks of the repo files: every configured model is exercised by the model test, nothing secret or floating is committed."""
import re
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))
import test_models  # noqa: E402


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self.config = yaml.safe_load((ROOT / 'config.yaml').read_text())

    def test_every_model_is_checked_by_the_model_test(self):
        configured = {m['model_name'] for m in self.config['model_list']}
        tested = {body['model'] for _, _, body, _ in test_models.checks()}
        self.assertEqual(configured, tested)

    def test_config_holds_no_secret_values(self):
        for model in self.config['model_list']:
            for key in ('api_key', 'api_base'):
                self.assertTrue(model['litellm_params'][key].startswith('os.environ/'), key)
        self.assertTrue(self.config['general_settings']['master_key'].startswith('os.environ/'))

    def test_prometheus_metrics_are_enabled(self):
        self.assertIn('prometheus', self.config['litellm_settings']['callbacks'])

    def test_mlflow_traces_are_enabled(self):
        self.assertIn('mlflow', self.config['litellm_settings']['callbacks'])

    def test_image_is_pinned_by_version_and_digest(self):
        dockerfile = (ROOT / 'Dockerfile').read_text()
        self.assertRegex(dockerfile, r'FROM ghcr\.io/berriai/litellm:v\d+\.\d+\.\d+@sha256:[0-9a-f]{64}')
        self.assertRegex(dockerfile, r'mlflow-skinny==\d+\.\d+\.\d+')

    def test_env_example_lists_every_variable_the_compose_file_needs(self):
        compose = (ROOT / 'docker-compose.yml').read_text()
        example = (ROOT / '.env.example').read_text()
        for name in set(re.findall(r'\$\{([A-Z_]+)\}', compose)):
            self.assertIn(f'{name}=', example)

    def test_env_file_is_ignored_by_git(self):
        self.assertIn('.env', (ROOT / '.gitignore').read_text().splitlines())


if __name__ == '__main__':
    unittest.main()
