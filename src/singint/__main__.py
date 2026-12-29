"""Application entry point for SINGINT."""

from importlib.metadata import version


def main() -> None:
    """Start the SINGINT application."""
    print(f"SINGINT v{version('singint')}")
    print("Singing Intelligence")
    print("Initializing...")


if __name__ == "__main__":
    main()