"""Put the extension lib/ folder on sys.path so `flylow_superalign`
imports."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, "..", "..", "lib")
sys.path.insert(0, os.path.normpath(LIB))
