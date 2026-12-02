"""Subprocess integration tests with independent next-open paper execution."""
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def bars(prices):
    previous = prices[0]
    result = []
    for price in prices:
        result.append({'open': previous, 'close': price,
                       'high': max(previous, price) * 1.0001,
                       'low': min(previous, price) * 0.9999})
        previous = price
    return result


def run(name, data):
    payload = ''.join(json.dumps(b) + '\n' for b in data)
    def execute():
        return subprocess.run([sys.executable, str(ROOT / 'main.py')], input=payload,
                              text=True, capture_output=True, check=True, timeout=10).stdout
    output = execute()
    assert output == execute(), 'nondeterministic output'
    lines = output.splitlines()
    assert len(lines) == len(data)
    cash, units, pending, trades = 1000.0, 0.0, [], 0
    for index, (raw, line) in enumerate(zip(data, lines)):
        if isinstance(raw, dict):
            close = raw.get('close', raw.get('c', raw.get('price')))
            price = raw.get('open', raw.get('o', close))
        else:
            close = price = raw
        for order in pending:
            amount = order['amount']
            if order['side'] == 'buy':
                assert amount * 1.0007 <= cash + 1e-6, 'unfunded buy'
                cash -= amount * 1.0007
                units += amount / price
            else:
                amount = min(amount, units * price)
                units -= amount / price
                cash += amount * 0.9993
            trades += 1
        equity = cash + units * close
        assert cash >= -1e-6 and units >= -1e-9 and equity >= 0
        assert units * close <= equity + 1e-6, 'leverage'
        result = json.loads(line)
        assert set(result) == {'orders'}
        pending = result['orders']
        assert isinstance(pending, list)
        for order in pending:
            assert set(order) == {'side', 'amount'}
            assert order['side'] in ('buy', 'sell') and order['amount'] > 0
        if pending:
            print(name, 'bar', index, json.dumps(result, separators=(',', ':')))
    print(f'{name}: {trades} fills, final marked equity ${equity:.2f}; deterministic')
    return trades


up = [50000 * 1.0012 ** i for i in range(160)]
assert run('uptrend', bars(up)) >= 1
assert run('downtrend', bars([50000 * 0.999 ** i for i in range(160)])) == 0
assert run('flat', bars([50000.0] * 160)) == 0
run('sharp crash', bars(up[:80] + [up[79] * 0.65] * 80))
assert run('aliases and bare prices', [50000, {'c': 50000}, {'price': 50000, 'o': 50000}]) == 0
print('PASS: all self-tests')
