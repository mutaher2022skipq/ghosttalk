"""
GhostTalk — Production-Oriented Offline Voice & Data Communication Using Acoustic Signals
"""
import sys
from app.bootstrap import setup_logging
from app.application import GhostTalkApp


def main() -> int:
    setup_logging(verbose=False)
    app = GhostTalkApp(sys.argv)
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
