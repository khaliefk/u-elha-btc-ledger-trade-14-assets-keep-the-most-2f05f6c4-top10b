# Strategy

## The problem in one line

Score is final BTC multiplied by one minus the worst drawdown of
the equity curve. Gains and drawdown count equally, so the bot
trades rarely, sizes by strength, banks gains in layers, reloads
cash into dips while the trend readings still point up, and
leaves a position quickly when its trend dies. Only long
positions exist; in a falling market the best move is to hold
BTC and wait.

## Market readings

Each asset keeps its closes and three bias-corrected exponential
averages (7, 28 and 48 candles), a volatility estimate (the
28-candle average absolute step move), returns over 4, 8, 16, 24
and 32 candles, and path efficiency (net move over total travel)
over 16 and 32 candles. The spread is the 7-over-28 average
ratio minus one. Averages carry weighted sum and weight sum
separately and divide, so early readings work without seeding.

Two cross-asset readings gate every entry: breadth (at least two
assets with spread over 0.3%) and 24-candle strength rank (the
weakest asset is never bought).

## Entries

- Trend: spread over 0.85% and rising against four candles ago,
  16-candle return over 0.5%, 32-candle return over -0.2%,
  32-candle efficiency at least 25%, close over a rising
  48-candle average.
- Breakout: close over the 32-candle high by 0.3%, 4-candle
  return at least 1.4%, 16-candle return at least 0.8%,
  16-candle efficiency at least 25%, close over the slow
  average.
- Coil: every asset's 8-candle return over 0.3%, the asset's own
  at least 0.3%, the leader's at least 2.2% with its 16-candle
  return at least 0.8% and its 32-candle return positive, at
  least one positive spread, the asset's spread rising. The
  whole market winding up together is the signal; one asset
  spiking alone does not pass, because the other returns stay
  flat.
- Early coil: the same wind-up one notch earlier. The leader's
  8-candle return has reached 0.9%, it gained at least 1.4
  points over the last four candles, and its 16-candle return
  is at most 65% of the 8-candle one. The acceleration and
  freshness checks separate a wind-up starting from a flat base
  from a spike that has already been running: the practice
  window's lone spike around step 129 fails both. The leader
  takes a fixed 38% tranche. A follower takes what fits under a
  62% exposure ceiling (at least 20%, else it waits for a sized
  entry). Lines arrive ETH, SOL, RAY, so the leader decides
  last; the ceiling reserves its room, and the sized follower
  tranche gets the second follower filled on the wind-up candle
  instead of three candles later at ignition prices.

Coiled positions (either coil path) that show no ignition
within six candles (no 1% 4-candle return, no 1.5% gain, spread
faded under 0.2%) close again. A false wind-up costs one round
trip of fees and a small mark loss instead of a full trend
failure.

## Sizing

Trend, breakout and coil entries size by 24-candle strength
rank: 48/38/30% of holdings, scaled by volatility against a
0.22% reference (clamped 0.82-1.12), capped at 44% per entry,
73% per asset and 100% in total. Trend and breakout add a
spread boost of 600 times the spread over the 0.85% bar; coil
entries skip the boost because their spread is small by design.
Sized buys shrink to the free room and to the ledger mirror's
balance check; fixed buys (early coil, adds, reloads, fallback)
are refused whole when they do not fit, except reloads, which
shrink to free room down to a 40% floor.

## Adds, banks and reloads

A held position adds one 38% tranche on a new high with the
spread at least 0.3 points over its entry spread, or on a dip
1.2-2.8% under its peak while the spread is over 0.5%, the 16-
and 32-candle returns are positive, and the position is at
least 2% in profit. At most two adds, at least four steps
apart. Pyramid adds stop once a bank has fired; dip adds do
not.

Banks come in layers. At +7.5% over the fill, sell 20% of
holdings. Five steps after that first bank, if the gain still
holds at least +7%, sell 40% more. At +10%, sell another 20%.
The first bank is small on purpose: it proves the trade. The
timed second bank does the heavy de-risking once the move has
had five steps to fail and has not; a position still holding a
7% gain five steps after banking is a different animal from
one that spiked and faded.

A dip add into a position that already banked is a reload. It
buys up to 72% of holdings, shrunk to the total and per-asset
room actually free, and is refused when that room sizes it
under 40%: a small reload pays the same 0.3% fees for a
fraction of the dip it was meant to buy. Four steps after a
reload, if the gain still holds at least +7%, the bot banks
80% of holdings. The reload bought the dip to ride the
recovery; once the recovery has had four steps to fail and
has not, most of the reloaded size comes back off before the
next pullback can tax it. Without the reload bank, the
reloaded position rides the recovery peak fully exposed into
whatever pullback follows it.

## Dip re-entry

Bank sales sometimes close a position outright, because a 20%
or 40% sell against a position worth less than that sells the
whole position. The asset then sits flat with cash idle while
its trend may still be intact. Dip re-entry lets it back in
without waiting for a fresh trend signal: at least two steps
after the exit, the close sits 1.5-3.5% under its 24-candle
peak, the spread is over 0.5%, 16- and 32-candle returns are
positive, breadth holds, and the asset is not the weakest over
24 candles. The tranche sizes by strength rank (48/38/30%),
shrunk to free room, and keeps a 38% reserve while any held
position sits at least 0.5% under its own peak, so a re-entry
never spends the cash a held position's reload is about to
need. A re-entered position is a coiled position: the
failed-ignition exit applies to it.

## Exits

A position closes in full when the spread falls under -0.1%,
when the close drops a volatility-scaled trailing distance
(6x volatility, clamped 2-4%) under its peak, when it drops 3%
under the fill, or when 56 candles pass without a 0.2%
progress mark. After a full exit, re-entry needs the spread to
reset under 0.1% and a 12-candle cooldown, except through dip
re-entry, which carries its own gates. If no trade has filled
by step 250, the bot buys 20% of the strongest-spread asset
under a 0.8% trailing stop so the entry clears the one-trade
prize bar, and tops that fallback up with a 38% tranche if a
real entry signal fires.

## Ledger mirror

The bot tracks cash and quantities in the replay's integer
units (pBTC, floored values, 9970/10000 fee keep). Orders fill
at the next candle's open; fills for assets whose lines have
not arrived yet are unseen when later lines of the same step
decide. A buy in that position shrinks until it clears the
replay's balance check under conservative bounds on the unseen
fills (holdings at most 1% of pending notional higher, sell
proceeds at most 2% lower), so the mirror never books a buy
the replay rejected. Duplicate or out-of-order lines answer
hold without touching state; malformed lines answer hold.

## How the parameters were picked

The starting point was the previous entry (practice score
1.091427, final 1.101825, drawdown 0.9437%, 11 trades), itself
built from a wind-up entry, three banking steps and a 48% dip
reload. An in-process replica of the harness reproduced that
score to the last pBTC, and every candidate below was measured
on it before any code shipped. Fill traces showed three leaks:
the second follower filled three candles after the wind-up;
the timed second bank fired after a mid-rally dip had already
set the drawdown; and about half the equity sat in cash
through the last ten steps.

Measured on the practice window, one change at a time and in
combination:

- Sized follower tranche on the early entry: the second
  follower fills on the wind-up candle (24% instead of a 23%
  sized entry three candles later). Alone it moves the first
  bank earlier, which is why it ships with the bank timing
  below.
- Timed second bank at five steps instead of eight: fires
  before the mid-rally dip trough instead of after it. Five
  and six steps score within 0.0001 of each other; seven
  drops 0.017, so five sits on a two-point plateau, not a
  spike.
- Reload sizing: a fixed 48% reload is refused whole whenever
  the per-asset room falls short. Shrinking to free room with
  a 40% floor and a 73% per-asset cap sizes the practice
  window's reload at 63% instead of 48%. The cap scores
  smoothly from 71% to 75% and falls off a cliff at 76%,
  where a second dip add starts firing into the recovery
  peak; 73% sits mid-plateau. Reload floors from 35% to 50%
  score identically.
- Reload bank at four steps, 80%: without it the reloaded
  position rides the recovery peak into the next pullback and
  the score drops 0.012. Three steps scores 0.0035 lower,
  five steps 0.021 lower (it fires after the pullback
  candle); 70-100% for the sale size scores within 0.0005.
- Dip re-entry: adds one trade on the practice window (the
  asset the timed bank closed, re-bought on the late dip) for
  +0.0013 of score. Re-entry without the dip band, or without
  the reserve for held positions, loses more than it gains:
  it spends the cash the held position's reload needs.

Rejected after measurement: re-entry on trend signals (buys
peaks, crowds out dip reloads), a deceleration trigger for
the timed bank (fires into strength), larger pyramid tranches
(the dip tranche they crowd out pays more), a third timed
bank, tighter trailing stops after banking, and a looser
per-asset cap at 80% (a second dip add fires into the
recovery peak and the drawdown doubles).

Robustness of the shipped point, same harness and seeds as the
previous entry: segment reorderings minimum 1.1017 against
1.0859 (the previous entry's minimum), cold-start segments
[1, 1, 1.101837] and [1, 1, 1, 1, 1.022667, 0.973878] against
[1, 1, 1, 1, 1.019939, 0.973878], mirrored and reversed
windows identical to the previous entry (0.998986 and
1.010814), block-bootstrap median 1.0015 against 1.0004 with
the same 10th percentile and minimum, and a second bootstrap
seed set at median 1.0029 against 1.0039. Head-to-head over
the 70 paired bootstrap windows the shipped bot wins 17, loses
22 and ties 31, with the wins concentrated in windows that
contain a rally episode: the changes harvest the same episode
the previous entry harvested, with earlier fills, earlier
banks and fuller deployment, and they do not add a second
independent edge. In a final window with no ignition episode,
both bots gather around 1.0. That limit is inherent to the
strategy family and is stated here rather than tuned around.
