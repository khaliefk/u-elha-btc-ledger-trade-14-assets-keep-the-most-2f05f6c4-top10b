# BTC Ledger trend bot, top10b

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![make.fun · u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/khaliefk/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4-top10b/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/khaliefk/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4-top10b/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A long-only trend bot for the make.fun
[BTC Ledger bounty](https://make.fun/c/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4).
It starts with 1 BTC of paper money, trades ETH, SOL and RAY against
BTC on 15-minute candles, pays 0.3% per fill, and is scored on final
BTC times one minus its worst drawdown. Nothing trades for real.

This version builds on the entry that scored 1.091427 on the
practice window (final 1.101825 BTC, worst drawdown 0.9437%, 11
trades). That bot bought the practice window's third-day rally
through an early wind-up entry, three banking steps, and a 48%
dip reload after banking. Tracing its fills showed three leaks:
the second follower waited three candles for a sized entry while
the leader and first follower were already filled; the timed
second bank fired eight steps after the first, after a mid-rally
dip had already taxed the equity curve; and after the late
banks, roughly half the equity sat in cash through the last ten
steps while all three assets recovered. Five changes plug them:

- Sized follower tranches on the early wind-up entry. The leader
  takes 38% of holdings; a follower takes what fits under a 62%
  exposure ceiling (24% on the practice window), so it fills on
  the wind-up candle instead of three candles later, and the
  leader deciding last in the step still gets its full tranche.
- The timed second bank fires five steps after the first bank
  instead of eight, while the gain still holds at least +7%.
- Dip reloads into banked positions size to the room actually
  free: up to 72% of holdings under a 73% per-asset cap, refused
  when the free room would size the reload under 40%.
- A reload bank: four steps after a reload, with the gain still
  at least +7%, sell 80% of holdings. The reload bought the dip
  to ride the recovery; once the recovery has had four steps to
  fail and has not, most of the reloaded size comes back off.
- Dip re-entry for assets a bank sale closed outright: 1.5-3.5%
  under the 24-candle peak with the trend readings still up,
  sized by strength rank, holding a 38% reserve while any held
  position sits in its own dip zone.

Practice window (288 steps, kit grade-local): score 1.101837
(final 1.111347 BTC, worst drawdown 0.8557%, 13 trades, 0
rejected), against 1.091427 for the previous entry on the same
window. Segment reorderings keep the gain (minimum 1.1017
against 1.0859), the mirrored and reversed windows match the
previous entry exactly, and block-bootstrap windows hold its
centre (median 1.0015 against 1.0004, 10th percentile 0.9715
against 0.9716, minimum 0.9442 both, over 70 windows; a second
bootstrap seed set gives median 1.0029 against 1.0039). The
shipped values sit inside plateaus: the second bank at five or
six steps, the reload bank at 70-100%, the per-asset cap at
71-75% and the reload floor at 35-50% all score within 0.001 of
the shipped point. See STRATEGY.md for the decision rules and
how the parameters were picked.

Run the local replica with `python3 backtest.py`. The bot itself
is `main.py`, standard library only, deterministic.
