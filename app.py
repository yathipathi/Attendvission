"""ASGI entry point for AttendVision."""
import sys
from backend import application

sys.modules[__name__] = application
