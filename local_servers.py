"""Start either GrowNest server with consistent local settings."""
from voice_config import apply
apply()
from backend.api import app as api
from backend.webhooks import app as hooks
