"""
Test version - downloads only top 20 most liquid symbols for faster testing.
"""
from download_coinbase_year_data import get_coinbase_usd_pairs, download_year_data
from pathlib import Path
import logging

def main():
    # Get script directory and set up paths
    script_dir = Path(__file__).parent
    project_root = script_dir.parent
    data_dir = project_root / 'data'

    # Create data directory
    data_dir.mkdir(exist_ok=True)

    # Setup logging (INFO level - logs pagination progress but not HTTP requests)
    log_file = data_dir / 'download_log_test.txt'
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_file),
            logging.StreamHandler()
        ],
        force=True
    )

    # Suppress noisy HTTP debug logs from urllib3
    logging.getLogger('urllib3').setLevel(logging.WARNING)

    # Get top 20 most liquid pairs only
    all_pairs = get_coinbase_usd_pairs()

    # Top liquid crypto pairs
    top_pairs = [
        'BTC-USD', 'ETH-USD', 'SOL-USD', 'XRP-USD', 'ADA-USD',
        'AVAX-USD', 'DOT-USD', 'LINK-USD', 'UNI-USD', 'ATOM-USD',
        'LTC-USD', 'BCH-USD', 'ALGO-USD', 'XLM-USD', 'AAVE-USD',
        'MATIC-USD', 'CRV-USD', 'SUSHI-USD', 'COMP-USD', 'MKR-USD'
    ]

    # Filter to only include pairs that exist
    test_symbols = [s for s in top_pairs if s in all_pairs]

    print(f"Testing with {len(test_symbols)} top liquid symbols (instead of {len(all_pairs)} total)")

    # Download
    output_path = data_dir / 'coinbase_usd_pairs_1y_1m_TEST.parquet'
    df = download_year_data(
        symbols=test_symbols,
        output_path=str(output_path)
    )

    if df is not None:
        print(f"\n✅ Test complete! Data saved to: {output_path}")
        print(f"Now you can run the full script if results look good.")

if __name__ == "__main__":
    main()
