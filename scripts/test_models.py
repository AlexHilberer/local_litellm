#!/usr/bin/env python3
"""Calls every configured model through the gateway in the shapes the apps use and prints one line per check."""
import base64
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


def pdf_with_text(text: str) -> bytes:
    stream = f'BT /F1 28 Tf 72 700 Td ({text}) Tj ET'.encode()
    objects = [b'<< /Type /Catalog /Pages 2 0 R >>', b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
               b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>',
               b'<< /Length %d >>\nstream\n' % len(stream) + stream + b'\nendstream', b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>']
    out, offsets = b'%PDF-1.4\n', []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += b'%d 0 obj\n' % number + body + b'\nendobj\n'
    xref = len(out)
    out += b'xref\n0 %d\n0000000000 65535 f \n' % (len(objects) + 1) + b''.join(b'%010d 00000 n \n' % o for o in offsets)
    return out + b'trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % (len(objects) + 1, xref)


def ocr_ok(res): return 'Rechnung 4711' in json.dumps(res)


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
    document = 'data:application/pdf;base64,' + base64.b64encode(pdf_with_text('Rechnung 4711')).decode()
    items.append(('prebuilt-read ocr (Document Intelligence, one page of the free quota)', '/v1/ocr',
                  {'model': 'prebuilt-read', 'document': {'type': 'document_url', 'document_url': document}}, ocr_ok))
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
