"""Deterministic long-only CBBTC strategy; the vendored shim owns the wire."""
import os
import sys
from collections import deque

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'vendor'))
import makefun_bars


class Strategy:
    def __init__(self):
        self.fast = self.slow = self.atr = None
        self.closes = deque(maxlen=7)
        self.breakout_closes = deque(maxlen=24)
        self.count = self.peak = self.high_water = self.entry = 0
        self.previous_qty = self.previous_cash = 0
        self.flat_cash = None
        self.cooldown = 0
        self.entry_confirmation = 0
        self.halted = False

    def step(self, state, batch):
        close = state.close('CBBTC')
        bar = next((b for b in batch['bars'] if b['symbol'] == 'CBBTC'), None)
        if close is None or close <= 0 or bar is None:
            return []
        held = state.positions.get('CBBTC')
        qty = held.qty if held else 0
        if qty and not self.previous_qty:
            self.entry = held.cost * 10 ** (state.symbols['CBBTC']['qty_scale'] + state.symbols['CBBTC']['price_scale']) // (qty * 10 ** state.hello['capital']['quote_scale'])
            self.high_water = close
        if self.previous_qty and not qty:
            if state.cash < self.previous_cash:
                self.cooldown = 5
            self.entry = self.high_water = 0
        if not self.previous_qty and qty:
            self.previous_cash = (self.flat_cash if self.flat_cash is not None
                                  else state.cash + held.cost)
        self.previous_qty = qty
        if not qty:
            self.flat_cash = state.cash
        previous = self.closes[-1] if self.closes else close
        tr = max(int(bar['h']) - int(bar['l']), abs(int(bar['h']) - previous), abs(int(bar['l']) - previous))
        self.atr = tr if self.atr is None else (13 * self.atr + tr) // 14
        self.fast = close if self.fast is None else (5 * self.fast + 2 * close) // 7
        self.slow = close if self.slow is None else (20 * self.slow + 2 * close) // 22
        # Compare against the previous 24 closes, before appending this close.
        breakout = (len(self.breakout_closes) == 24
                    and close > max(self.breakout_closes))
        self.breakout_closes.append(close)
        self.closes.append(close)
        self.count += 1
        self.peak = max(self.peak, state.equity)
        self.halted |= state.equity * 100 <= self.peak * 85
        vol = self.atr * 1000000 // close
        momentum = (close - self.closes[0]) * 1000000 // self.closes[0]
        if self.fast > self.slow and momentum > 2 * vol and breakout:
            self.entry_confirmation += 1
        else:
            self.entry_confirmation = 0
        stop = max(8000, min(25000, vol * 5 // 2))
        if state.warming_up:
            return []
        if qty:
            self.high_water = max(self.high_water, close)
            # Let the EMA trend and protective stops govern an open position;
            # a six-bar pullback alone does not invalidate the trend.
            if (self.halted or self.fast <= self.slow
                    or close * 1000000 <= max(self.entry, self.high_water) * (1000000 - stop)):
                return [{'side': 'sell', 'symbol': 'CBBTC', 'qty': qty, 'max_slippage_bps': 200}]
        elif self.cooldown:
            self.cooldown -= 1
        elif not self.halted and self.count >= 22:
            fees = state.hello['fees']
            # Same volatility reduction: 0.6% equity / (1 + vol / 0.5%).
            risk = state.equity * 6 * 5000 // (1000 * (5000 + vol))
            amount = min(risk * 1000000 // stop, state.cash, state.equity // 2, state.weight_room('CBBTC'))
            # Limit estimated impact to one bp per side. Impact is linear in
            # notional; use its integer estimate plus one to round conservatively.
            sized_impact = state.impact_bps('CBBTC', amount) or 0
            amount //= sized_impact + 1
            minimum = max(int(fees['min_notional_quote_units']), 5 * 10 ** state.hello['capital']['quote_scale'])
            impact = state.impact_bps('CBBTC', amount) or 0
            round_trip_bps = 2 * (fees['fee_bps'] + fees['slippage_bps'] + impact)
            expected_move = min(momentum, 3 * vol)
            # A 50% cost buffer admits meaningful moves while rejecting dust.
            # Require five consecutive trend/momentum breakout bars before entering.
            if (self.entry_confirmation >= 5 and 2 * expected_move >= 3 * round_trip_bps * 100
                    and amount >= minimum and state.hello['caps']['max_orders_per_bar'] > 0):
                return [{'side': 'buy', 'symbol': 'CBBTC', 'notional_quote_units': amount, 'max_slippage_bps': 200}]
        return []


strategy = Strategy()


def on_batch(state, batch):
    return strategy.step(state, batch)


if __name__ == '__main__':
    makefun_bars.run(on_batch)
