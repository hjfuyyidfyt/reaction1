from config import DEFAULT_CONFIG
import database as db

CONFIG_CACHE = {
    "random_reactions_enabled": DEFAULT_CONFIG["random_reactions_enabled"],
    "emoji_pool": DEFAULT_CONFIG["emoji_pool"]
}

def refresh_config_cache():
    """Refresh config cache from database"""
    CONFIG_CACHE["random_reactions_enabled"] = db.get_config("random_reactions_enabled", DEFAULT_CONFIG["random_reactions_enabled"])
    CONFIG_CACHE["emoji_pool"] = db.get_config("emoji_pool", DEFAULT_CONFIG["emoji_pool"])

def get_cached_config(key, default=None):
    """Get config from cache"""
    return CONFIG_CACHE.get(key, default)
