# Gold-Crypto Statistical Arbitrage Research

**Wayy Research | December 2025**

---

## Overview

This research project investigates statistical arbitrage opportunities between:
1. **Spot Gold** vs **Coinbase Gold Futures (GOLG2026)**
2. **Coinbase Gold Futures** vs **High-Volume Crypto Futures**

The goal is to identify predictable lead-lag relationships in short-term price movements that can be exploited for trading.

---

## Research Questions

### Question 1: Spot Gold vs Coinbase Gold Futures

**Hypothesis:** Percentage moves in spot gold may lead or lag percentage moves in Coinbase gold futures, creating a predictable relationship.

**Key Analysis:**
- Pull 1-minute data for spot gold and Coinbase gold futures (1 year)
- Roll futures contracts into continuous series on volume changeover
- Compare returns at multiple frequencies:
  - 1-minute to 1-minute
  - 5-minute to 5-minute
  - 30-minute to 30-minute
- Determine which series leads/lags using:
  - Cross-correlation analysis
  - Granger causality tests
  - Information coefficient at various lags

**Note:** Arbitrage here does NOT mean price convergence. The spot and futures prices are different. We're looking for **return predictability** - does a move in one predict a subsequent move in the other?

### Question 2: Gold Futures vs Crypto Futures

**Hypothesis:** Gold futures movements may have predictive power over crypto futures due to macro/risk-on-risk-off dynamics.

**Key Analysis:**
- Pull top-volume Coinbase crypto futures contracts
- Filter for quality:
  - Sufficient volume (no gappy trading)
  - Tight bid-ask spreads
  - Consistent liquidity throughout trading hours
- Analyze lead-lag relationships between gold futures and each crypto future
- Quantify:
  - Size of the relationship (correlation coefficient, beta)
  - Statistical significance
  - Stability over time (rolling fractal correlation from fracTime)

---

## Data Requirements

### Instruments

| Instrument | Source | Interval | Lookback |
|------------|--------|----------|----------|
| Spot Gold (XAU/USD) | TBD (FRED, Forex providers) | 1-minute | 1 year |
| Coinbase Gold Futures (GOLG2026) | Coinbase International | 1-minute | 1 year |
| BTC Futures | Coinbase | 1-minute | 1 year |
| ETH Futures | Coinbase | 1-minute | 1 year |
| Other high-volume crypto futures | Coinbase | 1-minute | 1 year |

### Futures Roll Logic

For continuous time series:
- Monitor daily volume of front-month vs next-month contracts
- Roll to next contract when next-month volume exceeds front-month
- Adjust for any price gaps at roll (ratio adjustment for returns)

---

## Methodology

### Phase 1: Data Collection & Preparation

1. **Fetch raw data** via wrdata
   - Spot gold (identify best source for 1m data)
   - Coinbase gold futures
   - Coinbase crypto futures

2. **Build continuous futures series**
   - Implement volume-based roll logic
   - Create adjusted series for return calculations

3. **Quality filtering**
   - Remove periods with gaps > 5 minutes
   - Flag low-volume periods
   - Identify structural breaks

### Phase 2: Lead-Lag Analysis (Spot Gold vs Gold Futures)

1. **Return calculation**
   ```
   r_t = ln(P_t / P_{t-1})
   ```
   At multiple frequencies: 1m, 5m, 15m, 30m

2. **Cross-correlation analysis**
   - Compute CCF(spot_returns, futures_returns) at lags -30 to +30 minutes
   - Identify peak correlation lag

3. **Granger causality**
   - Test: Does spot Granger-cause futures returns?
   - Test: Do futures Granger-cause spot returns?
   - Optimal lag selection via AIC/BIC

4. **Rolling analysis**
   - Compute rolling lead-lag relationship (30-day windows)
   - Assess stability of relationship over time

### Phase 3: Gold-Crypto Relationship Analysis

1. **Contract screening**
   - Pull all available Coinbase crypto futures
   - Compute daily volume, bid-ask spread metrics
   - Filter to top N by liquidity

2. **Correlation structure**
   - Contemporaneous correlation matrix
   - Lead-lag correlation at various horizons

3. **Fractal correlation (fracTime)**
   - Compute Hurst exponent of spread series
   - Rolling fractal correlation for stability assessment
   - Identify regime changes in correlation structure

4. **Network analysis** (optional)
   - Build correlation network
   - Identify central nodes (which instruments lead?)
   - Detect clustering

### Phase 4: Edge Quantification

For each identified relationship:

1. **Signal construction**
   - If spot gold leads futures by k minutes:
     - Signal = sign(spot_return_t) for futures position at t+k

2. **Backtest metrics**
   - Hit rate (% correct direction)
   - Information coefficient (IC)
   - Profit factor
   - Sharpe ratio of strategy returns

3. **Transaction cost analysis**
   - Estimate realistic spreads
   - Calculate breakeven frequency
   - Net expected return after costs

### Phase 5: Strategy Development & Backtesting

Using **wrtrade** framework:

1. **Define signal components**
   - Lead-lag signals from Phase 4
   - Position sizing based on signal strength

2. **Permutation testing**
   - Validate signals aren't spurious
   - Out-of-sample testing

3. **Kelly optimization**
   - Optimal position sizing
   - Risk management rules

4. **Paper trading simulation**
   - Forward test on recent data
   - Execution simulation

---

## Key Metrics to Report

### Relationship Quality
- **Lead-lag**: Which series leads? By how many minutes?
- **Correlation**: Pearson correlation at optimal lag
- **Granger F-stat**: Statistical significance of predictability
- **Stability**: Rolling correlation variance, regime detection

### Trading Edge
- **Hit rate**: % of correct directional predictions
- **IC (Information Coefficient)**: Correlation between signal and future returns
- **Profit factor**: Gross profits / Gross losses
- **Sharpe ratio**: Risk-adjusted returns

### Risk Metrics
- **Max drawdown**: Worst peak-to-trough decline
- **Volatility**: Standard deviation of strategy returns
- **Tail risk**: VaR, CVaR at 95%/99%

---

## Expected Deliverables

1. **Jupyter Notebook**: `05_gold_crypto_stat_arb.ipynb`
   - Full analysis pipeline
   - Visualizations
   - Statistical tests
   - Strategy backtest

2. **Data artifacts**
   - Cleaned continuous futures series
   - Lead-lag analysis results
   - Correlation matrices

3. **Strategy code**
   - wrtrade-compatible strategy file
   - Ready for paper trading deployment

---

## Technical Notes

### Data Challenges
- Spot gold 1-minute data may require forex providers or paid sources
- Coinbase futures API access - verify availability
- Timezone alignment between spot and futures markets
- Handling of overnight gaps (if any)

### Statistical Considerations
- Multiple testing correction (many lags, many pairs)
- Non-stationarity of return correlations
- Regime-dependent relationships
- Survivorship bias in contract selection

### Execution Considerations
- Latency requirements for minute-level signals
- Order book depth for position sizing
- Slippage estimation
- API rate limits

---

## Next Steps

1. [ ] Verify data availability for all instruments
2. [ ] Build data fetching pipeline
3. [ ] Implement futures roll logic
4. [ ] Run Phase 2 analysis (spot vs futures)
5. [ ] Run Phase 3 analysis (gold vs crypto)
6. [ ] Quantify edge and build strategy
7. [ ] Backtest with wrtrade
8. [ ] Paper trade validation

---

*Research initiated: December 2025*
*Framework: wrdata + fracTime + wrtrade*
