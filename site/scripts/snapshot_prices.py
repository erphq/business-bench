#!/usr/bin/env python3
"""Refresh site/src/lib/api-prices.json using only public OpenRouter metadata.

Run python3 site/scripts/snapshot_prices.py. Review the resulting diff before release.
Use --check to compare the saved rows against live rates without updating the date.

Read pricing on each exact desk_models.json route, never the lowest-priced provider.
Scope is USD per million text tokens, at most 32,000 input tokens per
request, standard service, no tools, media, batch, negotiated or volume rates.
The endpoint's public prompt/completion amounts already reflect any published
route discount. Record its fraction as metadata and never apply it a second time.
Cached means input cache reads only. For the two scheduled DeepSeek endpoints,
require an explicit full-weekend UTC override for all three rates. Never use
their current-time default. Omit other in-scope overrides,
flat request fees, or different reasoning-token rates. Long-context overrides
strictly above this scope do not change the advertised short-prompt rates.
See https://openrouter.ai/docs/guides/overview/models#pricing-overrides
"""
import argparse
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import sys
from urllib.request import urlopen

SITE = Path(__file__).resolve().parents[1]
CATALOG = SITE.parent / 'bench/desk_models.json'
OUTPUT = SITE / 'src/lib/api-prices.json'
API = 'https://openrouter.ai/api/v1/models'
MAX_INPUT = 32_000
WEEKEND_MODELS = {'deepseek/deepseek-v4.1-flash-1017', 'deepseek/deepseek-v4-pro-0813'}


def fetch(url):
    with urlopen(url, timeout=20) as response:
        return json.load(response)['data']


def quote(target):
    model, route = target['model'], target['provider']
    url = f'{API}/{model}/endpoints'
    data = fetch(url)
    endpoints = [e for e in data['endpoints'] if e['tag'] == route and e['model_id'] == model]
    if data['id'] != model or len(endpoints) != 1:
        raise ValueError(f'Expected one exact endpoint for {model} on {route}')
    endpoint = endpoints[0]
    if endpoint['status'] != 0 or endpoint.get('service_tier') not in (None, 'standard'):
        raise ValueError(f'Check service availability for {model} on {route}')
    if (endpoint.get('max_prompt_tokens') or endpoint['context_length']) < MAX_INPUT:
        return None
    pricing = endpoint['pricing']
    rules = [r for r in pricing.get('overrides', []) if r.get('min_prompt_tokens', 0) < MAX_INPUT]
    off_peak = model in WEEKEND_MODELS
    rates = pricing
    if off_peak:
        days = {'saturday', 'sunday'}
        weekend = [r for r in rules if 'utc_days' not in r or days.intersection(r['utc_days'])]
        if (len(weekend) != 1 or set(weekend[0].get('utc_days', [])) != days
                or set(weekend[0]) != {'utc_days', 'prompt', 'completion', 'input_cache_read'}):
            raise ValueError(f'Missing or ambiguous full-weekend prices for {model}')
        rates = weekend[0]
    elif rules:
        return None
    prompt = Decimal(rates['prompt'])
    cached = Decimal(rates['input_cache_read'])
    completion = Decimal(rates['completion'])
    discount = Decimal(str(pricing.get('discount', 0)))
    if (not all(p.is_finite() and p > 0 for p in (prompt, cached, completion)) or not 0 <= discount < 1
            or Decimal(pricing.get('request', '0')) != 0
            or Decimal(pricing.get('internal_reasoning', rates['completion'])) != completion):
        return None
    # Convert with decimal arithmetic before serializing numeric JSON fields.
    return dict(model=model, name=data['name'].split(': ', 1)[-1], provider=endpoint['provider_name'],
                route=route, input=float(prompt * 1_000_000), output=float(completion * 1_000_000),
                cached=float(cached * 1_000_000), source=url, discount=float(discount), offPeak=off_peak)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    targets = json.loads(CATALOG.read_text())
    revisions = {item['id']: item['canonical_slug'] for item in fetch(API)}
    prices = []
    for target in targets:
        model = target['model']
        if model == 'openai/gpt-6-sol':  # Historical comparison anchor.
            continue
        if revisions.get(model) != target['revision']:
            raise ValueError(f'Check catalog revision for {model}')
        row = quote(target)
        if row is None:
            print(f'Excluded {model} from flat short-prompt rates', file=sys.stderr)
        else:
            prices.append(row)
    if not prices or len(prices) != len({row['model'] for row in prices}):
        raise ValueError('Missing or duplicate model prices')
    if args.check:
        if prices != json.loads(OUTPUT.read_text())['prices']:
            raise SystemExit('Published route prices changed. Review a new snapshot.')
    else:
        snapshot = dict(checked=datetime.now(timezone.utc).date().isoformat(), prices=prices)
        OUTPUT.write_text(json.dumps(snapshot, indent=2, ensure_ascii=False, allow_nan=False) + '\n')
    print(f'{"Verified" if args.check else "Saved"} {len(prices)} route prices')


if __name__ == '__main__':
    main()
