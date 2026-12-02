"""Standard-library interactive mock for agent-fun/bars-replay/v1."""
import json
import os
from pathlib import Path
import re
import select
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def run(prices, warmup=0, minimum=1000000, scales=(5, 8, 6)):
    ps, qs, us = scales
    unit = 10 ** us
    hello = {'type': 'hello', 'protocol': 'agent-fun/bars-replay/v1', 'seed': '0',
             'symbols': [{'symbol': 'CBBTC', 'mint': '1' * 32, 'price_scale': ps, 'qty_scale': qs}],
             'capital': {'quote': 'USDC', 'quote_scale': us, 'quote_units': str(1000 * unit)},
             'bar_interval': '1m', 'first_close_ms': 0, 'latency_bars': 1, 'warmup_bars': warmup,
             'caps': {'max_open_positions': 1, 'max_orders_per_bar': 16, 'max_weight_bps': 10000, 'shorts': False, 'leverage': False},
             'fees': {'fee_bps': 4, 'slippage_bps': 2, 'min_notional_quote_units': str(minimum)}}
    proc = subprocess.Popen([sys.executable, '-P', '-s', str(ROOT / 'main.py')], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={**os.environ, 'PYTHONHASHSEED': '0'})
    transcript, output = [], []
    cash, qty, cost = 1000 * unit, 0, 0
    pending = []
    ids = set()
    trades = 0

    def send(msg):
        line = json.dumps(msg, separators=(',', ':')).encode() + b'\n'
        transcript.append(line)
        proc.stdin.write(line)
        proc.stdin.flush()

    def value(q, p):
        return q * p * unit // 10 ** (ps + qs)

    def account(p):
        equity = cash + value(qty, p)
        assert cash >= 0 and equity >= 0 and 0 <= value(qty, p) <= equity
        return {'cash_quote_units': str(cash), 'positions': ([{'symbol': 'CBBTC', 'qty': str(qty), 'cost_quote_units': str(cost)}] if qty else []), 'equity_quote_units': str(equity)}

    try:
        send(hello)
        assert not select.select([proc.stdout], [], [], 0.1)[0], 'reply to hello'
        previous = prices[0] * 10 ** ps
        for seq, price in enumerate(prices):
            close = price * 10 ** ps
            opening = previous
            fills = []
            for order in pending:
                side = order['side']
                fill_price = opening * (10002 if side == 'buy' else 9998) // 10000
                if side == 'buy':
                    amount = int(order['notional_quote_units'])
                    assert amount <= cash
                    fee = (amount * 4 + 9999) // 10000
                    filled_qty = (amount - fee) * 10 ** (ps + qs) // (fill_price * unit)
                    cash -= amount
                    qty += filled_qty
                    cost += amount
                    notional = amount - fee
                else:
                    filled_qty = int(order['qty'])
                    assert filled_qty == qty
                    notional = value(filled_qty, fill_price)
                    fee = (notional * 4 + 9999) // 10000
                    cash += notional - fee
                    qty = cost = 0
                trades += 1
                fills.append({'client_id': order['client_id'], 'symbol': 'CBBTC', 'side': side, 'status': 'filled', 'reason': None,
                              'decided_bar': seq - 1, 'fill_bar': seq, 'price': str(fill_price), 'qty': str(filled_qty),
                              'notional_quote_units': str(notional), 'fee_quote_units': str(fee)})
            send({'type': 'batch', 'seq': seq, 't': seq * 60000,
                  'bars': [{'symbol': 'CBBTC', 't': seq * 60000, 'o': str(opening), 'h': str(max(opening, close) + 10 ** ps),
                            'l': str(min(opening, close) - 10 ** ps), 'c': str(close), 'v': None,
                            'o_depth': ['1000000000000000'], 'c_depth': ['1000000000000000']}],
                  'fills': fills, 'account': account(close)})
            assert select.select([proc.stdout], [], [], 5)[0], 'missing batch reply'
            line = proc.stdout.readline()
            assert line, proc.stderr.read().decode()
            output.append(line)
            reply = json.loads(line)
            assert set(reply) == {'type', 'seq', 'orders'} and reply['type'] == 'reply' and reply['seq'] == seq
            assert isinstance(reply['orders'], list) and len(reply['orders']) <= 16
            pending = reply['orders']
            assert seq >= warmup or not pending
            for order in pending:
                side = order['side']
                assert side in ('buy', 'sell')
                amount_key = 'qty' if side == 'sell' else 'notional_quote_units'
                assert set(order) == {'side', 'symbol', 'client_id', amount_key, 'max_slippage_bps'}
                assert order['symbol'] == 'CBBTC' and type(order['max_slippage_bps']) is int and order['max_slippage_bps'] == 200
                assert re.fullmatch(r'[A-Za-z0-9-][A-Za-z0-9_-]{0,63}', order['client_id'])
                assert order['client_id'] not in ids
                ids.add(order['client_id'])
                assert isinstance(order[amount_key], str) and re.fullmatch(r'[1-9][0-9]*', order[amount_key])
                assert int(order[amount_key]) < 2 ** 64
                if side == 'buy':
                    assert max(minimum, 5 * unit) <= int(order[amount_key]) <= min(cash, int(account(close)['equity_quote_units']))
                else:
                    assert int(order['qty']) == qty  # full exits may be below minimum
            previous = close
        send({'type': 'done', 'seq': len(prices), 'reason': 'end_of_data', 'account': account(close)})
        proc.stdin.close()
        assert proc.wait(timeout=5) == 0, proc.stderr.read().decode()
        assert proc.stdout.read() == b'', 'extra reply (including done)'
        raw = b''.join(output)
        # Replay the exact input bytes to check byte-identical stdout.
        replay = subprocess.run([sys.executable, '-P', '-s', str(ROOT / 'main.py')], input=b''.join(transcript), capture_output=True,
                                timeout=10, env={**os.environ, 'PYTHONHASHSEED': '0'})
        assert replay.returncode == 0, replay.stderr.decode()
        assert replay.stdout == raw, 'nondeterministic output'
        return trades
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()


def main():
    up = [10000 + 12 * i for i in range(160)]
    for name, prices, warmup in [('uptrend', up, 0), ('flat', [10000] * 160, 0),
                                  ('downtrend', [12000 - 12 * i for i in range(160)], 0),
                                  ('crash', up[:80] + [5000 - i * 5 for i in range(80)], 0), ('warmup', up, 30)]:
        trades = run(prices, warmup)
        assert trades > 0 if name in ('uptrend', 'warmup') else trades == 0 if name in ('flat', 'downtrend') else True
        print(f'{name}: PASS ({trades} fills)')
    assert run(up, minimum=2000000000) == 0
    assert run(up, minimum=10000, scales=(3, 7, 4)) > 0
    print('runtime minimum and alternate scales: PASS')
    print('PASS: protocol, accounting, warmup, and deterministic replay')


if __name__ == '__main__':
    main()
