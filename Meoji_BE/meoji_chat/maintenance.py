"""Run daily against the same store file to enforce retention without traffic."""
import argparse
from .store import Store

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--store', required=True)
    args = parser.parse_args()
    Store(args.store).prune()
    print('Expired conversations and exchanges removed.')
