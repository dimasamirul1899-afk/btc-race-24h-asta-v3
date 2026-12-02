"""Deterministic long-only cbBTC paper trading signal engine."""
import json
import math
import sys
from collections import deque


COST = 0.0007  # 4 bps fee + 2 bps slippage + 1 bp assumed impact per fill


class Bot:
    def __init__(self):
        self.cash = 1000.0
        self.units = 0.0
        self.pending = []
        self.fast = self.slow = self.atr = None
        self.closes = deque(maxlen=7)
        self.entry = self.high_water = 0.0
        self.trade_cash = 0.0
        self.peak = 1000.0
        self.halted = False
        self.cooldown = 0
        self.count = 0

    def step(self, bar):
        close, opening, high, low = bar
        # Reconcile last minute's orders at this minute's open.
        for order in self.pending:
            if order['side'] == 'buy':
                amount = min(order['amount'], self.cash / (1 + COST))
                self.cash -= amount * (1 + COST)
                self.units += amount / opening
                self.entry = opening * (1 + COST)
                self.high_water = opening
                self.trade_cash = amount * (1 + COST)
            else:
                amount = min(order['amount'], self.units * opening)
                self.units = max(0.0, self.units - amount / opening)
                self.cash += amount * (1 - COST)
                self.trade_cash -= amount * (1 - COST)
                if self.units < 1e-12:
                    self.units = 0.0
                    if self.trade_cash > 0:
                        self.cooldown = 5
        self.pending = []
        previous = self.closes[-1] if self.closes else close
        tr = max(high - low, abs(high - previous), abs(low - previous))
        self.atr = tr if self.atr is None else self.atr + (tr - self.atr) / 14
        self.fast = close if self.fast is None else self.fast + (close - self.fast) * 2 / 7
        self.slow = close if self.slow is None else self.slow + (close - self.slow) * 2 / 22
        self.closes.append(close)
        self.count += 1
        equity = self.cash + self.units * close
        self.peak = max(self.peak, equity)
        self.halted = self.halted or equity < self.peak * 0.85
        vol = self.atr / close
        momentum = close / self.closes[0] - 1
        stop = max(0.004, min(0.025, 2.5 * vol))
        if self.units:
            self.high_water = max(self.high_water, close)
            exit_now = (self.halted or self.fast <= self.slow or momentum <= 0
                        or close <= self.entry * (1 - stop)
                        or close <= self.high_water * (1 - stop))
            if exit_now:
                self.pending = [{'side': 'sell', 'amount': math.ceil(self.units * close * 1e8) / 1e8}]
        elif self.cooldown:
            self.cooldown -= 1
        elif not self.halted and self.count >= 22:
            # Confirm directional movement as well as a cost-clearing range forecast.
            expected = min(momentum, 3 * vol)
            if self.fast > self.slow and momentum > 0 and expected >= 0.0036:
                risk_budget = equity * 0.006 / (1 + vol / 0.005)
                amount = min(risk_budget / stop, self.cash / (1 + COST), equity * 0.95)
                if amount >= 5:
                    self.pending = [{'side': 'buy', 'amount': round(amount, 8)}]
        return {'orders': self.pending}


def parse(line):
    value = json.loads(line)
    if isinstance(value, dict):
        c = value.get('close', value.get('c', value.get('price')))
        o = value.get('open', value.get('o', c))
        h, l = value.get('high', max(float(o), float(c))), value.get('low', min(float(o), float(c)))
        values = tuple(float(x) for x in (c, o, h, l))
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        values = (float(value),) * 4
    else:
        raise ValueError('bar must be an object or price')
    c, o, h, l = values
    if not all(math.isfinite(x) and x > 0 for x in values) or h < max(c, o) or l > min(c, o):
        raise ValueError('invalid OHLC prices')
    return values


def main():
    bot = Bot()
    for line in sys.stdin:
        try:
            bar = parse(line)
        except (ValueError, TypeError, OverflowError) as exc:
            print(str(exc), file=sys.stderr)
            print('{"orders":[]}', flush=True)
            continue
        print(json.dumps(bot.step(bar), separators=(',', ':'), allow_nan=False), flush=True)


if __name__ == '__main__':
    main()
