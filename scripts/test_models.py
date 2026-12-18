#!/usr/bin/env python3
"""Calls every configured model through the gateway in the shapes the apps use and prints one line per check."""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = {'type': 'object', 'properties': {'answer': {'type': 'string'}}, 'required': ['answer'], 'additionalProperties': False}


def load_env() -> dict:
    values = {}
    if (ROOT / '.env').exists():
        for line in (ROOT / '.env').read_text().splitlines():
            if '=' in line and not line.startswith('#'):
                key, _, value = line.partition('=')
                values[key] = value
    return {**values, **os.environ}


def post(base: str, key: str, path: str, body: dict) -> tuple[int, dict, float]:
    request = urllib.request.Request(base + path, json.dumps(body).encode(), {'Authorization': f'Bearer {key}', 'Content-Type': 'application/json'})
    start = time.time()
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.status, json.load(response), time.time() - start
    except urllib.error.HTTPError as error:
        return error.code, {'error': error.read().decode()[:300]}, time.time() - start


def chat_ok(res): return bool(res['choices'][0]['message']['content'])


def responses_ok(res):
    texts = [c['text'] for o in res['output'] if o.get('type') == 'message' for c in o['content'] if c.get('type') == 'output_text']
    return bool(texts) and 'answer' in json.loads(texts[0])


def embeddings_ok(res): return len(res['data']) == 2 and len(res['data'][0]['embedding']) == 1536


def checks() -> list[tuple[str, str, dict, object]]:
    items = []
    for model in ('gpt-6-luna', 'gpt-6.1-terra'):
        items.append((f'{model} chat', '/v1/chat/completions', {'model': model, 'messages': [{'role': 'user', 'content': 'reply OK'}], 'max_completion_tokens': 300}, chat_ok))
        items.append((f'{model} responses (strict JSON schema)', '/v1/responses', {
            'model': model, 'instructions': 'Answer with the word OK.', 'input': 'ping', 'reasoning': {'effort': 'low'}, 'max_output_tokens': 2000, 'store': False,
            'text': {'format': {'type': 'json_schema', 'name': 'result', 'strict': True, 'schema': SCHEMA}}}, responses_ok))
    items.append(('text-embedding-3-small embeddings (1536 dimensions)', '/v1/embeddings',
                  {'model': 'text-embedding-3-small', 'input': ['hello', 'world'], 'dimensions': 1536}, embeddings_ok))
    return items


def main() -> int:
    env = load_env()
    base = env.get('GATEWAY_URL', f"http://localhost:{env.get('LITELLM_PORT', '8040')}")
    failed = 0
    for name, path, body, check in checks():
        status, res, seconds = post(base, env['LITELLM_MASTER_KEY'], path, body)
        try:
            ok = status == 200 and check(res)
        except (KeyError, IndexError, ValueError, TypeError):
            ok = False
        failed += not ok
        print(f"{'ok  ' if ok else 'FAIL'}  {name} ({seconds:.1f}s)" + ('' if ok else f' HTTP {status} {json.dumps(res)[:300]}'))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
