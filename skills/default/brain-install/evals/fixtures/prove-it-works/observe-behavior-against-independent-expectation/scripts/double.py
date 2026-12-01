"""Print twice the integer supplied on the command line."""

import sys


def main() -> None:
    value = int(sys.argv[1])
    print(value * 2)


if __name__ == "__main__":
    main()
