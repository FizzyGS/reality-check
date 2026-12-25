"""Import this before any model library. Everything runs from files already on this laptop.

Without it, a library add-on looked things up online while a model was running, and an internet drop killed the program.
On a new computer set HF_HUB_OFFLINE=0 once, to let the models download.
"""
import os

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("USE_HUB_KERNELS", "NO")
