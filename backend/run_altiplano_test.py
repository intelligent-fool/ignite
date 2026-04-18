"""
Auto-run Altiplano Screen Discovery (Non-Interactive)
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_altiplano_screens import explore_altiplano

# Run with default credentials - will capture screenshots without login
if __name__ == "__main__":
    print("Starting Altiplano screen discovery...")
    result = explore_altiplano(username=None, password=None)
    print("Done!")
