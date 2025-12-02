import logging
from telegram import ChatMember
from telegram.ext import ContextTypes
import database as db

logger = logging.getLogger(__name__)

async def check_user_subscriptions(context: ContextTypes.DEFAULT_TYPE, user_id: int) -> tuple:
    """Check if user is subscribed to all required channels.
    
    Returns: (is_subscribed: bool, failed_channels: list)
    """
    required_channels = db.get_all_required_channels()
    
    if not required_channels:
        return True, []
    
    failed_channels = []
    
    for req_channel in required_channels:
        try:
            chat_id = req_channel['chat_id']
            member = await context.bot.get_chat_member(chat_id, user_id)
            
            # Check if user is actually a member (not kicked or left)
            if member.status not in [ChatMember.MEMBER, ChatMember.ADMINISTRATOR, ChatMember.OWNER]:
                failed_channels.append(req_channel)
        except Exception as e:
            logger.debug(f"Subscription check failed for channel {req_channel['chat_id']}: {e}")
            failed_channels.append(req_channel)
    
    return len(failed_channels) == 0, failed_channels

def get_required_channels_text(channels: list) -> str:
    """Format required channels as text"""
    if not channels:
        return "No required channels"
    
    text = "Required Channels/Groups:\n"
    for ch in channels:
        username = ch.get('username') if isinstance(ch, dict) else getattr(ch, 'username', None)
        name = ch.get('name') if isinstance(ch, dict) else getattr(ch, 'name', None)
        if username:
            text += f"• @{username}\n"
        else:
            text += f"• {name or 'Private Channel'}\n"
    
    return text

async def send_subscription_prompt(update, context: ContextTypes.DEFAULT_TYPE):
    """Send subscription prompt to user"""
    required_channels = db.get_all_required_channels()
    
    if not required_channels:
        return True
    
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    
    keyboard = [[InlineKeyboardButton("✅ Check Subscription", callback_data="check_subscription")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    channels_text = get_required_channels_text(required_channels)
    
    message_text = (
        "👋 *Welcome!*\n\n"
        "To use bot commands, you must join the following channels/groups:\n\n"
        f"{channels_text}\n\n"
        "After joining, click the button below to verify:"
    )
    
    await update.message.reply_text(
        message_text,
        parse_mode="Markdown",
        reply_markup=reply_markup
    )
    
    return False
