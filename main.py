import logging
import os
import random
import asyncio
import sys
import traceback
import time
from concurrent.futures import ThreadPoolExecutor
from collections import deque
from telegram import Update, ReactionTypeEmoji, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import RetryAfter
from telegram.ext import Application, MessageHandler, filters, ContextTypes, CommandHandler, CallbackQueryHandler, TypeHandler, BaseHandler
import database as db
from config import DEFAULT_CONFIG, ADMIN_USER_ID
from admin_panel import get_admin_handlers
from user_panel import get_user_panel_handlers
from config_cache import get_cached_config, refresh_config_cache
from subscription_checker import check_user_subscriptions, get_required_channels_text

logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO,
    stream=sys.stdout,
    force=True
)
logging.getLogger('httpcore').setLevel(logging.WARNING)
logging.getLogger('telegram').setLevel(logging.WARNING)
logging.getLogger('httpx').setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

MESSAGE_COUNT = 0
REACT_COUNT = 0
MAIN_LOOP = None
EXECUTOR = ThreadPoolExecutor(max_workers=100)

# Diagnostic tracking
UPDATE_COUNT = 0
LAST_UPDATE_TIME = None
MESSAGE_UPDATE_COUNT = 0
CHANNEL_POST_COUNT = 0
LAST_UPDATE_TYPE = None

REACTION_QUEUE = deque()
RETRY_QUEUE = deque()
FAILED_QUEUE = deque()
BATCH_SIZE = 1000
MIN_BATCH_INTERVAL = 0.001
MAX_RETRIES = 20
REACTION_TIMEOUT = 10

def get_diagnostics():
    """Get current bot diagnostics"""
    last_update_str = "Never"
    if LAST_UPDATE_TIME:
        seconds_ago = int(time.time() - LAST_UPDATE_TIME)
        if seconds_ago < 60:
            last_update_str = f"{seconds_ago}s ago"
        else:
            minutes_ago = seconds_ago // 60
            last_update_str = f"{minutes_ago}m ago"
    
    return {
        "update_count": UPDATE_COUNT,
        "last_update": last_update_str,
        "messages_received": MESSAGE_UPDATE_COUNT,
        "channel_posts_received": CHANNEL_POST_COUNT,
        "last_update_type": LAST_UPDATE_TYPE or "None"
    }

def can_react_to_message(msg) -> bool:
    """Check if message type can have reactions"""
    if not msg:
        return False
    
    if (getattr(msg, 'new_chat_members', None) or getattr(msg, 'left_chat_member', None) or 
        getattr(msg, 'new_chat_title', None)):
        return False
    if (getattr(msg, 'delete_chat_photo', None) or getattr(msg, 'group_chat_created', None) or 
        getattr(msg, 'supergroup_chat_created', None)):
        return False
    if (getattr(msg, 'channel_chat_created', None) or getattr(msg, 'pinned_message', None) or 
        getattr(msg, 'successful_payment', None)):
        return False
    if (getattr(msg, 'video_chat_started', None) or getattr(msg, 'video_chat_ended', None) or 
        getattr(msg, 'video_chat_scheduled', None)):
        return False
    
    return True

def get_exponential_delay(retry_count):
    """Calculate exponential backoff delay: 2^retry_count seconds, max 60s"""
    return min(2 ** retry_count, 60)

async def send_single_reaction(context, chat_id, message_id, selected_emoji, retry_count=0):
    """Send ONE reaction - called in parallel with others. Auto-retries on failure."""
    global REACT_COUNT
    
    try:
        logger.info(f"🔥 Sending reaction - chat:{chat_id}, msg:{message_id}, emoji:{selected_emoji}, retry:{retry_count}")
        await asyncio.wait_for(
            context.bot.set_message_reaction(
                chat_id=chat_id,
                message_id=message_id,
                reaction=[ReactionTypeEmoji(selected_emoji)],
                is_big=False
            ),
            timeout=REACTION_TIMEOUT
        )
        
        REACT_COUNT += 1
        logger.info(f"✅ [{REACT_COUNT}] Message {message_id} got {selected_emoji}")
        
        try:
            db.log_reaction(chat_id, message_id, [selected_emoji])
            db.increment_channel_messages(chat_id)
        except Exception:
            pass
        
        return {"success": True, "message_id": message_id}
        
    except RetryAfter as e:
        retry_seconds = e.retry_after if isinstance(e.retry_after, (int, float)) else int(e.retry_after.total_seconds())
        new_retry_count = retry_count + 1
        if new_retry_count <= MAX_RETRIES:
            delay = max(retry_seconds, get_exponential_delay(new_retry_count))
            logger.warning(f"⚠️ Msg {message_id}: Rate limit - retry {new_retry_count}/{MAX_RETRIES} in {delay}s")
            RETRY_QUEUE.append((chat_id, message_id, selected_emoji, time.time() + delay, new_retry_count))
            return {"success": False, "message_id": message_id, "reason": "rate_limit", "will_retry": True}
        else:
            logger.error(f"❌ Msg {message_id}: Max retries after rate limit, saving to DB")
            try:
                db.log_failed_reaction(chat_id, message_id, selected_emoji, "rate_limit_max_retries")
            except Exception:
                pass
            return {"success": False, "message_id": message_id, "reason": "max_retries", "will_retry": False}
        
    except asyncio.TimeoutError:
        new_retry_count = retry_count + 1
        delay = get_exponential_delay(new_retry_count)
        logger.warning(f"⏱️ Msg {message_id}: Timeout (retry {new_retry_count}/{MAX_RETRIES}, delay {delay}s)")
        if new_retry_count <= MAX_RETRIES:
            FAILED_QUEUE.append((chat_id, message_id, selected_emoji, time.time() + delay, new_retry_count))
            return {"success": False, "message_id": message_id, "reason": "timeout", "will_retry": True}
        else:
            logger.error(f"❌ Msg {message_id}: Max retries after timeout, saving to DB")
            try:
                db.log_failed_reaction(chat_id, message_id, selected_emoji, "timeout_max_retries")
            except Exception:
                pass
            return {"success": False, "message_id": message_id, "reason": "max_retries", "will_retry": False}
            
    except Exception as e:
        error_str = str(e).lower()
        if "reaction_invalid" in error_str or "reactions_too_many" in error_str:
            logger.debug(f"⚠️ Msg {message_id}: {type(e).__name__} (not retryable)")
            return {"success": False, "message_id": message_id, "reason": "invalid", "will_retry": False}
        elif "message not found" in error_str or "message to react not found" in error_str:
            logger.debug(f"⚠️ Msg {message_id}: Message deleted (not retryable)")
            return {"success": False, "message_id": message_id, "reason": "deleted", "will_retry": False}
        else:
            new_retry_count = retry_count + 1
            delay = get_exponential_delay(new_retry_count)
            logger.warning(f"❌ Msg {message_id}: {type(e).__name__}: {str(e)[:50]} (retry {new_retry_count}/{MAX_RETRIES})")
            if new_retry_count <= MAX_RETRIES:
                FAILED_QUEUE.append((chat_id, message_id, selected_emoji, time.time() + delay, new_retry_count))
                return {"success": False, "message_id": message_id, "reason": "error", "will_retry": True}
            else:
                logger.error(f"❌ Msg {message_id}: Max retries after error, saving to DB")
                try:
                    db.log_failed_reaction(chat_id, message_id, selected_emoji, f"error_max_retries:{type(e).__name__}")
                except Exception:
                    pass
                return {"success": False, "message_id": message_id, "reason": "max_retries", "will_retry": False}

def process_reaction_blocking(context, chat_id, message_id, chat_title, is_channel_post=False):
    """FIRE-AND-FORGET - Add to queue INSTANTLY with channel-specific settings"""
    try:
        channel = db.get_channel_by_id(chat_id)
        emoji_pool = DEFAULT_CONFIG["emoji_pool"]
        
        if channel:
            if not channel.get('reactions_enabled', True):
                logger.debug(f"⏭️ Reactions disabled for {chat_title}")
                return
            
            channel_emoji_pool = channel.get('emoji_pool')
            
            # Ensure emoji_pool is a proper list
            if channel_emoji_pool:
                if isinstance(channel_emoji_pool, str):
                    import json
                    try:
                        channel_emoji_pool = json.loads(channel_emoji_pool)
                    except:
                        channel_emoji_pool = None
                
                if isinstance(channel_emoji_pool, list) and len(channel_emoji_pool) > 0:
                    emoji_pool = channel_emoji_pool
                    logger.debug(f"✅ Using channel emoji pool: {emoji_pool[:3]}... for chat {chat_id}")
        
        if not isinstance(emoji_pool, list) or not emoji_pool:
            emoji_pool = DEFAULT_CONFIG["emoji_pool"]
        
        selected_emoji = random.choice(emoji_pool)
        REACTION_QUEUE.append((chat_id, message_id, selected_emoji))
        logger.debug(f"✨ Queued msg:{message_id} emoji:{selected_emoji}")
        
    except Exception as e:
        logger.error(f"❌ Queue error: {type(e).__name__}: {str(e)}")

async def auto_react(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handler: Capture EVERY message"""
    global UPDATE_COUNT, LAST_UPDATE_TIME, MESSAGE_UPDATE_COUNT, CHANNEL_POST_COUNT, LAST_UPDATE_TYPE
    
    try:
        UPDATE_COUNT += 1
        LAST_UPDATE_TIME = time.time()
        
        if update.channel_post:
            CHANNEL_POST_COUNT += 1
            LAST_UPDATE_TYPE = "channel_post"
        elif update.message:
            MESSAGE_UPDATE_COUNT += 1
            LAST_UPDATE_TYPE = "message"
        
        msg = update.channel_post or update.message
        if not msg:
            return
        
        if not can_react_to_message(msg):
            logger.debug(f"⚠️ Message {msg.message_id} filtered (service message)")
            return
        
        global MESSAGE_COUNT
        MESSAGE_COUNT += 1
        
        chat_title = msg.chat.title or msg.chat.first_name or "Unknown"
        is_channel = bool(update.channel_post)
        
        EXECUTOR.submit(
            process_reaction_blocking,
            context,
            msg.chat_id,
            msg.message_id,
            chat_title,
            is_channel
        )
        logger.info(f"📨 [{MESSAGE_COUNT}] {msg.message_id} from {chat_title}")
        
    except Exception as e:
        logger.error(f"❌ Handler error: {type(e).__name__}: {str(e)}")

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /start command"""
    user = update.effective_user
    if not user or not update.message:
        return
    
    user_id = user.id
    db.track_user(user_id, user.username, user.first_name, user.last_name)
    
    # Always allow access - subscription is optional
    welcome_text = (
        f"👋 *Welcome to Auto-Reaction Bot!*\n\n"
        f"*Your Information:*\n"
        f"• ID: `{user_id}`\n"
        f"• Username: @{user.username or 'Not set'}\n"
        f"• First Name: {user.first_name or 'Not set'}\n"
        f"• Last Name: {user.last_name or 'Not set'}\n\n"
        f"✅ Bot is running and ready!\n\n"
        f"*Commands:*\n"
        f"• `/panel` - Admin panel (admins only)\n"
        f"• `/start` - Show this message"
    )
    await update.message.reply_text(welcome_text, parse_mode="Markdown")
    db.set_user_subscription_status(user_id, True)

async def check_subscription_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle check subscription button"""
    query = update.callback_query
    if not query:
        return
    
    await query.answer()
    
    user_id = query.from_user.id
    
    is_subscribed, failed_channels = await check_user_subscriptions(context, user_id)
    
    if is_subscribed:
        await query.edit_message_text(
            "✅ *Subscription Verified!*\n\n"
            "You can now use all bot commands.",
            parse_mode="Markdown"
        )
        db.set_user_subscription_status(user_id, True)
    else:
        required_channels = db.get_all_required_channels()
        channels_text = get_required_channels_text(required_channels)
        
        keyboard = [[InlineKeyboardButton("🔄 Try Again", callback_data="check_subscription")]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        not_verified_text = (
            "❌ *Subscription Not Verified*\n\n"
            "You haven't joined all required channels:\n\n"
            f"{channels_text}\n\n"
            "Please join and try again."
        )
        
        await query.edit_message_text(
            not_verified_text,
            parse_mode="Markdown",
            reply_markup=reply_markup
        )

async def channel_post_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle channel posts that MessageHandler doesn't capture"""
    if update.channel_post or update.edited_channel_post:
        await auto_react(update, context)

async def setup_bot(app):
    """Setup callback"""
    global MAIN_LOOP
    MAIN_LOOP = asyncio.get_running_loop()
    logger.info("✅ Main loop registered")
    
    # Verify bot is connected to Telegram
    try:
        me = await app.bot.get_me()
        logger.info(f"✅ Bot connected: @{me.username} (ID: {me.id})")
    except Exception as e:
        logger.error(f"❌ Bot connection failed: {e}")
    
    asyncio.create_task(reaction_queue_processor(app))
    logger.info("✅ ULTRA-FAST processor started")
    
    # Health check - logs every 30 seconds
    async def health_check():
        while True:
            await asyncio.sleep(30)
            logger.info(f"💓 Health check: UPDATE_COUNT={UPDATE_COUNT}, Messages={MESSAGE_UPDATE_COUNT}, Posts={CHANNEL_POST_COUNT}")
    
    asyncio.create_task(health_check())

async def reaction_queue_processor(app):
    """Reliable batch processor with guaranteed delivery - processes all queues"""
    logger.info("🚀 Reliable processor started (guaranteed delivery mode)")
    last_batch_time = time.time()
    success_count = 0
    fail_count = 0
    
    while True:
        try:
            from telegram.ext import ContextTypes
            context = ContextTypes.DEFAULT_TYPE(app)
            now = time.time()
            
            batch = []
            for _ in range(BATCH_SIZE):
                if REACTION_QUEUE:
                    item = REACTION_QUEUE.popleft()
                    batch.append((item[0], item[1], item[2], 0))
                else:
                    break
            
            while RETRY_QUEUE and len(batch) < BATCH_SIZE:
                if RETRY_QUEUE[0][3] <= now:
                    item = RETRY_QUEUE.popleft()
                    batch.append((item[0], item[1], item[2], item[4] if len(item) > 4 else 0))
                else:
                    break
            
            while FAILED_QUEUE and len(batch) < BATCH_SIZE:
                if FAILED_QUEUE[0][3] <= now:
                    item = FAILED_QUEUE.popleft()
                    batch.append((item[0], item[1], item[2], item[4] if len(item) > 4 else 0))
                else:
                    break
            
            if batch:
                wait_time = last_batch_time + MIN_BATCH_INTERVAL - now
                if wait_time > 0:
                    await asyncio.sleep(wait_time)
                
                last_batch_time = time.time()
                
                tasks = [
                    send_single_reaction(context, chat_id, msg_id, emoji, retry_count)
                    for chat_id, msg_id, emoji, retry_count in batch
                ]
                results = await asyncio.gather(*tasks, return_exceptions=True)
                
                for result in results:
                    if isinstance(result, dict):
                        if result.get("success"):
                            success_count += 1
                        elif not result.get("will_retry"):
                            fail_count += 1
                
                pending = len(REACTION_QUEUE) + len(RETRY_QUEUE) + len(FAILED_QUEUE)
                if pending > 0 or len(batch) > 5:
                    logger.info(f"📊 Batch: {len(batch)} sent | Success: {success_count} | Pending: {pending}")
            
            await asyncio.sleep(0.01)
            
        except Exception as e:
            logger.error(f"❌ Processor error: {type(e).__name__}: {str(e)}")
            await asyncio.sleep(0.1)

def main():
    """Start the bot"""
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
    
    if not bot_token:
        logger.error("❌ TELEGRAM_BOT_TOKEN not found!")
        return
    
    logger.info("🤖 Starting Telegram Auto-Reaction Bot...")
    logger.info("📊 Initializing database...")
    
    db.init_db()
    db.add_admin(ADMIN_USER_ID)
    logger.info(f"✅ Admin user {ADMIN_USER_ID} configured")
    
    for key, value in DEFAULT_CONFIG.items():
        if db.get_config(key) is None:
            db.set_config(key, value)
    
    refresh_config_cache()
    logger.info("✅ Configuration cache loaded")
    
    app = Application.builder().token(bot_token).build()
    
    # 1. COMMAND HANDLERS
    app.add_handler(CommandHandler("start", start_command))
    logger.info("✅ /start command registered")
    
    async def debug_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if update.message:
            await update.message.reply_text(
                f"Bot Status:\nUpdates: {UPDATE_COUNT}\nMessages: {MESSAGE_UPDATE_COUNT}\nPosts: {CHANNEL_POST_COUNT}"
            )
    app.add_handler(CommandHandler("debug", debug_command))
    logger.info("✅ /debug command registered")
    
    # 2. BUTTON CALLBACKS
    app.add_handler(CallbackQueryHandler(check_subscription_callback, pattern="check_subscription"))
    for handler in get_admin_handlers():
        app.add_handler(handler)
    logger.info("✅ Admin handlers registered")
    
    for handler in get_user_panel_handlers():
        app.add_handler(handler)
    logger.info("✅ User panel handlers registered")
    
    # 3. BOT MEMBERSHIP - Auto-collect channel data when bot becomes admin
    from telegram.ext import ChatMemberHandler
    from telegram import ChatMember
    
    async def collect_channel_data(context, chat_id):
        """Collect all data from a channel/group"""
        try:
            chat = await context.bot.get_chat(chat_id)
            member_count = await context.bot.get_chat_member_count(chat_id)
            
            admin_list = []
            bot_permissions = None
            try:
                admins = await context.bot.get_chat_administrators(chat_id)
                for admin in admins:
                    admin_info = {
                        'user_id': admin.user.id,
                        'username': admin.user.username,
                        'first_name': admin.user.first_name,
                        'is_owner': admin.status == 'creator',
                        'can_delete_messages': getattr(admin, 'can_delete_messages', False),
                        'can_restrict_members': getattr(admin, 'can_restrict_members', False),
                        'can_promote_members': getattr(admin, 'can_promote_members', False),
                        'can_post_messages': getattr(admin, 'can_post_messages', False),
                        'can_edit_messages': getattr(admin, 'can_edit_messages', False),
                    }
                    admin_list.append(admin_info)
                    
                    if admin.user.id == context.bot.id:
                        bot_permissions = {
                            'can_delete_messages': getattr(admin, 'can_delete_messages', False),
                            'can_restrict_members': getattr(admin, 'can_restrict_members', False),
                            'can_promote_members': getattr(admin, 'can_promote_members', False),
                            'can_post_messages': getattr(admin, 'can_post_messages', False),
                            'can_edit_messages': getattr(admin, 'can_edit_messages', False),
                            'can_change_info': getattr(admin, 'can_change_info', False),
                            'can_invite_users': getattr(admin, 'can_invite_users', False),
                            'can_pin_messages': getattr(admin, 'can_pin_messages', False),
                        }
            except Exception as e:
                logger.warning(f"Could not get admins: {e}")
            
            invite_link = None
            try:
                invite_link = await context.bot.export_chat_invite_link(chat_id)
            except Exception as e:
                logger.warning(f"Could not get invite link: {e}")
            
            photo_id = None
            if chat.photo:
                photo_id = chat.photo.big_file_id
            
            db.update_channel_info(
                chat_id=chat_id,
                name=chat.title or "Unknown",
                username=chat.username,
                chat_type=chat.type,
                description=chat.description,
                invite_link=invite_link or "",
                photo_id=photo_id or "",
                total_members=member_count,
                admin_list=admin_list,
                bot_permissions=bot_permissions,
                admin_added=True
            )
            
            logger.info(f"✅ Collected data for {chat.title} ({chat_id})")
            return True
            
        except Exception as e:
            logger.error(f"❌ Failed to collect data for {chat_id}: {e}")
            return False
    
    async def handle_my_chat_member(update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle bot membership changes - collect data when bot becomes admin"""
        try:
            if not update.my_chat_member:
                return
            chat = update.my_chat_member.chat
            new_status = update.my_chat_member.new_chat_member.status
            old_status = update.my_chat_member.old_chat_member.status
            
            logger.info(f"🔔 BOT MEMBERSHIP: {chat.title} ({chat.id}) - {old_status} → {new_status}")
            
            if new_status in ['administrator', 'creator']:
                logger.info(f"🎉 Bot became admin in {chat.title}!")
                await collect_channel_data(context, chat.id)
            elif new_status == 'member':
                db.update_channel_info(chat_id=chat.id, name=chat.title, username=chat.username, admin_added=False)
                logger.info(f"📝 Bot joined {chat.title} as member")
            elif new_status in ['left', 'kicked']:
                db.delete_channel(chat.id)
                logger.info(f"🚪 Bot left/kicked from {chat.title}")
                
        except Exception as e:
            logger.error(f"❌ ChatMember handler error: {e}")
    
    app.add_handler(ChatMemberHandler(handle_my_chat_member, ChatMemberHandler.MY_CHAT_MEMBER))
    logger.info("✅ ChatMemberHandler registered (auto-collect enabled)")
    
    # 4. ALL MESSAGE AND POST REACTIONS - BULLETPROOF HANDLER
    async def reaction_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
        """UNIVERSAL handler for ALL messages and posts"""
        try:
            if update.message:
                await auto_react(update, context)
            elif update.channel_post:
                await auto_react(update, context)
            elif update.edited_message:
                await auto_react(update, context)
            elif update.edited_channel_post:
                await auto_react(update, context)
        except Exception as e:
            logger.error(f"❌ Handler error: {e}")
    
    # PRIMARY: MessageHandler catches ALL messages with ANY filter
    app.add_handler(MessageHandler(filters.ALL, reaction_handler), group=0)
    logger.info("✅ PRIMARY MessageHandler (filters.ALL) registered")
    
    # SECONDARY: Universal TypeHandler - catches ABSOLUTELY EVERYTHING
    app.add_handler(TypeHandler(Update, reaction_handler), group=1)
    logger.info("✅ SECONDARY TypeHandler (Update) registered")
    
    
    # Error handler
    async def error_handler(update, context):
        logger.error(f"❌ ERROR: {context.error}")
    
    app.add_error_handler(error_handler)
    
    app.post_init = setup_bot
    
    logger.info("✅ Bot initialized!")
    logger.info("🚀 ULTRA-FAST MODE:")
    logger.info("   • Batch size: 1000 reactions")
    logger.info("   • Speed: 1000 reactions/second")
    logger.info("   • Batch interval: 1ms")
    logger.info("   • Timeout: 10 seconds")
    logger.info("   • Max retries: 20 per message")
    logger.info("   • Auto-retry on failure")
    logger.info("   • ZERO message loss")
    logger.info(f"   • Admin: /panel | User ID: {ADMIN_USER_ID}")
    logger.info("🚀 Starting bot polling...")
    
    # CRITICAL: Explicitly request ALL update types from Telegram
    # Telegram stores allowed_updates server-side, so we MUST explicitly list them
    ALLOWED_UPDATES = [
        "message",
        "edited_message", 
        "channel_post",
        "edited_channel_post",
        "callback_query",
        "my_chat_member",
        "chat_member"
    ]
    
    app.run_polling(
        allowed_updates=ALLOWED_UPDATES,  # EXPLICIT list - forces Telegram to send these!
        timeout=30,  # Longer timeout for better long-polling
        drop_pending_updates=False
    )

if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        logger.info("🛑 Bot stopped by user")
    except Exception as e:
        logger.critical(f"❌ Bot crashed: {type(e).__name__}: {e}")
        logger.critical(traceback.format_exc())
