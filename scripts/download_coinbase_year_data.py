"""
Download 1 year of 1-minute data for all tradable Coinbase USD pairs.

This script:
1. Fetches all active USD trading pairs from Coinbase
2. Downloads 1 year of 1-minute historical data via CCXT/Binance
3. Filters out symbols with <70% data coverage
4. Forward-fills gaps in the data
5. Saves the combined dataset to parquet format

Output: data/coinbase_usd_pairs_1y_1m.parquet
"""

from wrdata import DataStream
from wrdata.providers.coinbase_provider import CoinbaseProvider
from datetime import datetime, timedelta
import polars as pl
from pathlib import Path
from tqdm import tqdm
import logging
import os

def get_coinbase_usd_pairs():
    """Get all active USD trading pairs from Coinbase."""
    print("Fetching Coinbase products...")
    provider = CoinbaseProvider()
    products = provider.get_products()

    # Filter for USD pairs that are actively trading
    usd_pairs = [
        p['id'] for p in products
        if p['id'].endswith('USD')
        and p.get('status') == 'online'
        and p.get('trading_disabled') == False
    ]

    print(f"Found {len(usd_pairs)} active USD pairs")
    return usd_pairs


def download_year_data(symbols, output_path='data/coinbase_usd_pairs_1y_1m.parquet', symbols_dir='data/symbols'):
    """
    Download 1 year of 1-minute data for given symbols.

    Each symbol is saved individually as it's downloaded for resumability.

    Args:
        symbols: List of trading pair symbols
        output_path: Path to save the combined parquet file
        symbols_dir: Directory to save individual symbol parquet files
    """
    stream = DataStream()

    # Create symbols directory for individual files
    symbols_path = Path(symbols_dir)
    symbols_path.mkdir(parents=True, exist_ok=True)

    # Calculate date range
    end_date = datetime.now().strftime("%Y-%m-%d")
    start_date = (datetime.now() - timedelta(days=365)).strftime("%Y-%m-%d")

    print("=" * 80)
    print("Downloading 1-Year 1-Minute Data")
    print("=" * 80)
    print(f"Symbols: {len(symbols)}")
    print(f"Date range: {start_date} to {end_date}")
    print(f"Interval: 1-minute bars")
    print(f"Expected rows per symbol: ~525,600")
    print()
    print("Provider fallback: Coinbase → Binance → Kraken → other CCXT exchanges")
    print(f"Individual files saved to: {symbols_path}")
    print("=" * 80)
    print()

    # Check for already downloaded symbols
    already_downloaded = []
    for symbol in symbols:
        symbol_file = symbols_path / f"{symbol.replace('/', '_')}.parquet"
        if symbol_file.exists():
            already_downloaded.append(symbol)

    if already_downloaded:
        print(f"Found {len(already_downloaded)} already downloaded symbols (will skip)")
        logging.info(f"Skipping {len(already_downloaded)} already downloaded symbols")

    # Track results
    successful_symbols = []
    failed_symbols = []
    low_coverage_symbols = []
    skipped_symbols = already_downloaded.copy()

    expected_rows = 365 * 24 * 60  # 525,600 rows for 1 year

    # Symbols to download (excluding already downloaded)
    symbols_to_download = [s for s in symbols if s not in already_downloaded]

    # Fetch data symbol by symbol with progress bar
    logging.info(f"Starting download for {len(symbols_to_download)} symbols ({len(already_downloaded)} skipped)")

    for symbol in tqdm(symbols_to_download, desc="Downloading symbols", unit="symbol"):
        symbol_file = symbols_path / f"{symbol.replace('/', '_')}.parquet"

        try:
            # Fetch data for this symbol
            logging.info(f"Fetching {symbol}...")
            df = stream.get(
                symbol=symbol,
                start=start_date,
                end=end_date,
                interval="1m",
                asset_type="crypto"
            )
            logging.info(f"Fetch complete for {symbol}")

            if df.is_empty():
                logging.warning(f"❌ {symbol}: No data returned from any provider")
                failed_symbols.append(symbol)
                continue

            # Check coverage
            actual_rows = len(df)
            coverage = actual_rows / expected_rows

            if coverage < 0.70:
                logging.warning(f"⚠️  {symbol}: Low coverage {coverage*100:.1f}% ({actual_rows:,} rows) - excluding")
                low_coverage_symbols.append((symbol, coverage, actual_rows))
                continue

            # Add symbol column
            df = df.with_columns(pl.lit(symbol).alias('symbol'))

            # Save individual symbol file immediately
            df.write_parquet(symbol_file)
            logging.info(f"💾 Saved {symbol} to {symbol_file.name}")

            # Success!
            logging.info(f"✅ {symbol}: {actual_rows:,} rows ({coverage*100:.1f}% coverage)")
            successful_symbols.append(symbol)

        except Exception as e:
            logging.error(f"❌ {symbol}: Exception - {str(e)}")
            failed_symbols.append(symbol)
            continue

    # Combine all symbol files (including already downloaded ones)
    print("\n" + "=" * 80)
    print("Download Complete!")
    print("=" * 80)

    # Load all successfully downloaded symbol files
    all_symbol_files = list(symbols_path.glob("*.parquet"))

    if not all_symbol_files:
        logging.error("❌ No symbol files found")
        return None

    logging.info(f"Combining {len(all_symbol_files)} symbol files...")

    # Read and combine all parquet files
    all_dataframes = []
    for symbol_file in all_symbol_files:
        try:cd
            df_symbol = pl.read_parquet(symbol_file)
            all_dataframes.append(df_symbol)
        except Exception as e:
            logging.warning(f"Failed to read {symbol_file.name}: {e}")

    df = pl.concat(all_dataframes, how='vertical')

    # Sort by symbol and timestamp
    if 'timestamp' in df.columns:
        df = df.sort(['symbol', 'timestamp'])
    else:
        df = df.sort('symbol')

    # Summary statistics
    summary = df.group_by('symbol').agg([
        pl.count().alias('rows'),
        pl.col('close').mean().alias('avg_price'),
        pl.col('timestamp').min().alias('earliest'),
        pl.col('timestamp').max().alias('latest')
    ]).sort('symbol')

    print(f"\n✅ Successfully downloaded: {len(successful_symbols)} symbols")
    print(f"⚠️  Low coverage (excluded): {len(low_coverage_symbols)} symbols")
    print(f"❌ Failed: {len(failed_symbols)} symbols")
    print(f"\nTotal rows: {len(df):,}")
    print(f"Date range: {df['timestamp'].min()} to {df['timestamp'].max()}")

    # Show failed symbols
    if failed_symbols:
        print("\n" + "=" * 80)
        print("Failed Symbols (no data from any provider):")
        print("=" * 80)
        for symbol in failed_symbols:
            print(f"  ❌ {symbol}")
        logging.warning(f"Failed symbols: {', '.join(failed_symbols)}")

    # Show low coverage symbols
    if low_coverage_symbols:
        print("\n" + "=" * 80)
        print("Low Coverage Symbols (excluded <70%):")
        print("=" * 80)
        for symbol, coverage, rows in low_coverage_symbols:
            print(f"  ⚠️  {symbol:20} - {rows:7,} rows ({coverage*100:5.1f}%)")
        logging.warning(f"Low coverage symbols: {len(low_coverage_symbols)}")

    # Show successful symbols summary
    print("\n" + "=" * 80)
    print("Successful Downloads:")
    print("=" * 80)
    for row in summary.iter_rows(named=True):
        symbol = row['symbol']
        actual_rows = row['rows']
        coverage = (actual_rows / expected_rows) * 100
        print(f"  ✅ {symbol:20} - {actual_rows:7,} rows ({coverage:5.1f}%)")

    # Save to parquet
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"\nSaving to {output_path}...")
    df.write_parquet(output_path)

    file_size_mb = output_path.stat().st_size / (1024 * 1024)
    print(f"✅ Saved combined file: {len(df):,} rows to {output_path}")
    print(f"   File size: {file_size_mb:.1f} MB")
    print(f"   Individual files: {len(all_symbol_files)} symbols in {symbols_path}")

    # Save failure report
    report_path = output_path.parent / 'download_report.txt'
    with open(report_path, 'w') as f:
        f.write("=" * 80 + "\n")
        f.write("Download Report\n")
        f.write("=" * 80 + "\n\n")
        f.write(f"Total symbols attempted: {len(symbols)}\n")
        f.write(f"Successful: {len(successful_symbols)}\n")
        f.write(f"Low coverage (excluded): {len(low_coverage_symbols)}\n")
        f.write(f"Failed: {len(failed_symbols)}\n\n")

        if failed_symbols:
            f.write("=" * 80 + "\n")
            f.write("Failed Symbols:\n")
            f.write("=" * 80 + "\n")
            for symbol in failed_symbols:
                f.write(f"  {symbol}\n")
            f.write("\n")

        if low_coverage_symbols:
            f.write("=" * 80 + "\n")
            f.write("Low Coverage Symbols:\n")
            f.write("=" * 80 + "\n")
            for symbol, coverage, rows in low_coverage_symbols:
                f.write(f"  {symbol:20} - {rows:7,} rows ({coverage*100:5.1f}%)\n")
            f.write("\n")

        f.write("=" * 80 + "\n")
        f.write("Successful Downloads:\n")
        f.write("=" * 80 + "\n")
        for row in summary.iter_rows(named=True):
            symbol = row['symbol']
            actual_rows = row['rows']
            coverage = (actual_rows / expected_rows) * 100
            f.write(f"  {symbol:20} - {actual_rows:7,} rows ({coverage:5.1f}%)\n")

    print(f"📄 Report saved to {report_path}")
    logging.info(f"Download complete: {len(successful_symbols)} successful, {len(failed_symbols)} failed, {len(low_coverage_symbols)} low coverage")

    return df


def load_all_symbols(symbols_dir='data/symbols'):
    """
    Load all individual symbol parquet files into a single dataframe.

    This function reads all .parquet files from the symbols directory
    and combines them into a single multi-indexed dataframe.

    Args:
        symbols_dir: Directory containing individual symbol parquet files

    Returns:
        Polars DataFrame with columns: [timestamp, open, high, low, close, volume, symbol]
        Sorted by symbol and timestamp

    Example:
        >>> df = load_all_symbols('data/symbols')
        >>> print(df.shape)
        >>> # Create pivot for correlation analysis
        >>> pivot_df = df.pivot(values='close', index='timestamp', columns='symbol')
    """
    symbols_path = Path(symbols_dir)

    if not symbols_path.exists():
        raise FileNotFoundError(f"Symbols directory not found: {symbols_path}")

    # Find all parquet files
    symbol_files = list(symbols_path.glob("*.parquet"))

    if not symbol_files:
        raise FileNotFoundError(f"No parquet files found in {symbols_path}")

    print(f"Loading {len(symbol_files)} symbol files from {symbols_path}")

    # Read and combine all files
    all_dataframes = []
    for symbol_file in symbol_files:
        try:
            df = pl.read_parquet(symbol_file)
            all_dataframes.append(df)
        except Exception as e:
            print(f"Warning: Failed to read {symbol_file.name}: {e}")

    # Combine and sort
    combined = pl.concat(all_dataframes, how='vertical')

    if 'timestamp' in combined.columns:
        combined = combined.sort(['symbol', 'timestamp'])
    else:
        combined = combined.sort('symbol')

    print(f"Loaded {len(combined):,} rows across {combined['symbol'].n_unique()} symbols")

    return combined


def main():
    """Main execution."""
    # Get script directory and set up paths
    script_dir = Path(__file__).parent
    project_root = script_dir.parent
    data_dir = project_root / 'data'

    # Create data directory
    data_dir.mkdir(exist_ok=True)

    # Setup logging (after data directory exists)
    log_file = data_dir / 'download_log.txt'
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_file),
            logging.StreamHandler()
        ],
        force=True  # Override any existing configuration
    )

    logging.info("Starting Coinbase data download")

    # Get all USD pairs from Coinbase
    usd_pairs = get_coinbase_usd_pairs()

    # Download 1 year of data
    output_path = data_dir / 'coinbase_usd_pairs_1y_1m.parquet'
    df = download_year_data(
        symbols=usd_pairs,
        output_path=str(output_path)
    )

    if df is not None:
        print("\n" + "=" * 80)
        print("✅ Data ready for correlation analysis!")
        print("=" * 80)
        print(f"\nData saved to: {output_path}")
        print(f"Log saved to: {log_file}")
        print(f"Report saved to: {data_dir / 'download_report.txt'}")
        print("\nTo load the data in a notebook:")
        print("  import polars as pl")
        print(f"  df = pl.read_parquet('{output_path}')")
        print("\nTo create correlation matrix:")
        print("  pivot_df = df.pivot(values='close', index='timestamp', columns='symbol')")
        print("  corr = pivot_df.select(pl.all().exclude('timestamp')).corr()")

        logging.info("Script completed successfully")


if __name__ == "__main__":
    main()
