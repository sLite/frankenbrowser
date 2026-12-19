#!/usr/bin/env python3
"""Validate a saved brave/brave-browser releases/latest response before fetching sources."""

import argparse
import json
from pathlib import Path

from release_source import check_release


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('metadata', type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(check_release(json.loads(args.metadata.read_text()))))
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
