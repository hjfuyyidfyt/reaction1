from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, CommandHandler, CallbackQueryHandler, MessageHandler, filters
from telegram import error as telegram_error
import database as db
from config import ADMIN_USER_ID, DEFAULT_EMOJI_POOL
from config_cache import refresh_config_cache
import logging

logger = logging.getLogger(__name__)

SELECTED_CHANNEL = {}

async def panel_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /panel command - admin only"""
    user_id = update.effective_user.id if update.effective_user else None
    
    if not user_id or user_id != ADMIN_USER_ID or not update.message:
        if update.message:
            await update.message.reply_text("❌ You don't have permission to access the admin panel.")
        return
    
    keyboard = [
        [InlineKeyboardButton("📊 Dashboard", callback_data="dashboard")],
        [InlineKeyboardButton("⚙️ Settings", callback_data="settings")],
        [InlineKeyboardButton("❌ Close", callback_data="close")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text(
        "🤖 *Admin Panel*\n\n"
        "Choose an option:",
        parse_mode="Markdown",
        reply_markup=reply_markup
    )

async def panel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle panel button clicks"""
    try:
        query = update.callback_query
        if not query or not query.from_user or not query.data:
            return
        
        await query.answer()
        
        user_id = query.from_user.id
        if user_id != ADMIN_USER_ID:
            await query.edit_message_text("❌ Access denied.")
            return
        
        action = query.data
        
        try:
            if action == "dashboard":
                await show_dashboard(query, context)
            elif action == "settings":
                await show_settings(query, context)
            elif action == "close":
                await query.delete_message()
            elif action == "back":
                await show_main_menu(query)
            elif action == "back_dashboard":
                await show_dashboard(query, context)
            elif action == "back_settings":
                await show_settings(query, context)
            elif action == "channel_list":
                await show_channel_list(query, context)
            elif action == "refresh_all_data":
                await refresh_all_channels(query, context)
            elif action == "add_channel":
                await query.edit_message_text(
                    "📤 *Add Required Channel/Group*\n\n"
                    "Send me the channel/group username (e.g., @mychannel) or ID (e.g., -1001234567890)",
                    parse_mode="Markdown"
                )
                context.user_data['waiting_for'] = 'add_required_channel'
            elif action == "view_required":
                await show_required_channels(query)
            elif action.startswith("remove_required_"):
                chat_id = int(action.replace("remove_required_", ""))
                if db.remove_required_channel(chat_id):
                    await query.answer("✅ Channel removed")
                else:
                    await query.answer("❌ Failed to remove channel")
                await show_required_channels(query)
            elif action.startswith("manage_"):
                chat_id = int(action.replace("manage_", ""))
                SELECTED_CHANNEL[user_id] = chat_id
                await show_channel_management(query, context, chat_id)
            elif action.startswith("ch_info_"):
                chat_id = int(action.replace("ch_info_", ""))
                await show_channel_info(query, context, chat_id)
            elif action.startswith("ch_admins_"):
                chat_id = int(action.replace("ch_admins_", ""))
                await show_channel_admins(query, context, chat_id)
            elif action.startswith("add_admin_all_"):
                chat_id = int(action.replace("add_admin_all_", ""))
                SELECTED_CHANNEL[user_id] = chat_id
                await query.answer()
                await query.message.reply_text("🌍 *সব চ্যানেলে এডমিন যোগ করুন*\n\nUsername (@) বা ID পাঠান:")
                context.user_data['waiting_for'] = 'add_admin_all_input'
            elif action.startswith("add_admin_"):
                chat_id = int(action.replace("add_admin_", ""))
                SELECTED_CHANNEL[user_id] = chat_id
                await query.edit_message_text(
                    "➕ *এডমিন যোগ করুন*\n\n"
                    "ব্যবহারকারীর numeric ID পাঠান (শুধুমাত্র সংখ্যা):\n\n"
                    "উদাহরণ: `1234567890`",
                    parse_mode="Markdown"
                )
                context.user_data['waiting_for'] = 'add_admin_input'
            elif action.startswith("ch_stats_"):
                chat_id = int(action.replace("ch_stats_", ""))
                await show_channel_stats(query, context, chat_id)
            elif action.startswith("ch_refresh_"):
                chat_id = int(action.replace("ch_refresh_", ""))
                await refresh_single_channel(query, context, chat_id)
            elif action.startswith("toggle_reaction_"):
                chat_id = int(action.replace("toggle_reaction_", ""))
                await toggle_channel_reactions(query, context, chat_id)
            elif action.startswith("emoji_select_"):
                chat_id = int(action.replace("emoji_select_", ""))
                await show_emoji_selector(query, context, chat_id)
            elif action.startswith("emoji_toggle_"):
                parts = action.replace("emoji_toggle_", "").rsplit("_", 1)
                chat_id = int(parts[0])
                emoji = parts[1]
                await toggle_emoji_selection(query, context, chat_id, emoji)
            elif action.startswith("ch_edit_name_"):
                chat_id = int(action.replace("ch_edit_name_", ""))
                channel = db.get_channel_by_id(chat_id)
                chat_type = (channel.get('chat_type') or 'unknown') if channel else 'unknown'
                type_label = "Group" if chat_type != 'channel' else "Channel"
                SELECTED_CHANNEL[user_id] = chat_id
                await query.edit_message_text(
                    f"✏️ *Change {type_label} Name*\n\n"
                    f"Send me the new name for this {type_label.lower()}:",
                    parse_mode="Markdown"
                )
                context.user_data['waiting_for'] = 'edit_channel_name'
            elif action.startswith("ch_edit_desc_"):
                chat_id = int(action.replace("ch_edit_desc_", ""))
                channel = db.get_channel_by_id(chat_id)
                chat_type = (channel.get('chat_type') or 'unknown') if channel else 'unknown'
                type_label = "Group" if chat_type != 'channel' else "Channel"
                SELECTED_CHANNEL[user_id] = chat_id
                await query.edit_message_text(
                    f"📄 *Change {type_label} Description*\n\n"
                    f"Send me the new description for this {type_label.lower()}:",
                    parse_mode="Markdown"
                )
                context.user_data['waiting_for'] = 'edit_channel_desc'
            elif action.startswith("ch_delete_"):
                chat_id = int(action.replace("ch_delete_", ""))
                await confirm_delete_channel(query, context, chat_id)
            elif action.startswith("confirm_delete_"):
                chat_id = int(action.replace("confirm_delete_", ""))
                if db.delete_channel(chat_id):
                    await query.answer("✅ Channel deleted")
                    await show_channel_list(query, context)
                else:
                    await query.answer("❌ Failed to delete")
        except Exception as e:
            logger.error(f"Action '{action}' error: {e}", exc_info=True)
            await query.answer(f"❌ Error: {str(e)[:30]}")
    except Exception as e:
        logger.error(f"Panel callback error: {e}", exc_info=True)

async def show_dashboard(query, context):
    """Show dashboard with channel list, stats, and data refresh"""
    try:
        import main as main_module
        
        total_today = db.get_total_reactions_today()
        total_all = db.get_total_reactions()
        channels = db.get_all_channels()
        required_channels = db.get_all_required_channels()
        diagnostics = main_module.get_diagnostics()
        
        if not diagnostics:
            diagnostics = {
                'update_count': 0,
                'messages_received': 0,
                'channel_posts_received': 0,
                'last_update': 'N/A'
            }
        
        text = "📊 *Dashboard*\n\n"
        text += f"*Bot Status:* ✅ Running\n\n"
        text += "*Reaction Statistics:*\n"
        text += f"• Today: {total_today}\n"
        text += f"• Total: {total_all}\n"
        text += f"• Active Channels/Groups: {len(channels or [])}\n"
        text += f"• Required Channels: {len(required_channels or [])}\n\n"
        text += "*Diagnostic Info:*\n"
        text += f"• Total Updates: {diagnostics.get('update_count', 0)}\n"
        text += f"• Messages: {diagnostics.get('messages_received', 0)}\n"
        text += f"• Channel Posts: {diagnostics.get('channel_posts_received', 0)}\n"
        text += f"• Last Update: {diagnostics.get('last_update', 'N/A')}\n"
        
        keyboard = [
            [InlineKeyboardButton("📋 চ্যানেল/গ্রুপ লিস্ট", callback_data="channel_list")],
            [InlineKeyboardButton("🔄 ডাটা রিফ্রেশ", callback_data="refresh_all_data")],
            [InlineKeyboardButton("« Back", callback_data="back")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.edit_message_text(
            text,
            parse_mode="Markdown",
            reply_markup=reply_markup
        )
    except Exception as e:
        logger.error(f"Dashboard error: {e}")
        await query.answer(f"❌ Error: {str(e)[:50]}")
        await query.edit_message_text("❌ Failed to load dashboard")

async def show_channel_list(query, context):
    """Show list of all tracked channels/groups"""
    try:
        channels = db.get_all_channels()
    except Exception as e:
        logger.error(f"Error fetching channels: {e}")
        await query.answer(f"❌ Error: {str(e)[:50]}")
        await show_dashboard(query, context)
        return
    
    if not channels:
        text = "📋 *চ্যানেল/গ্রুপ লিস্ট*\n\nNo channels tracked yet.\n\nAdd bot as admin to a channel/group to start tracking."
        keyboard = [[InlineKeyboardButton("« Back", callback_data="back_dashboard")]]
    else:
        text = "📋 *চ্যানেল/গ্রুপ লিস্ট*\n\n"
        keyboard = []
        
        for i, ch in enumerate(channels[:10]):
            chat_type = ch.get('chat_type') or 'unknown'
            icon = "📢" if chat_type == 'channel' else "👥"
            name = (ch.get('name') or 'Unknown')[:20]
            members = ch.get('total_members') or 0
            reactions_on = "✅" if ch.get('reactions_enabled', True) else "❌"
            
            text += f"{i+1}. {icon} *{name}*\n"
            text += f"   👥 {members:,} | Reactions: {reactions_on}\n\n"
            
            keyboard.append([
                InlineKeyboardButton(f"⚙️ {name[:15]}", callback_data=f"manage_{ch['chat_id']}")
            ])
        
        if len(channels) > 10:
            text += f"\n_...and {len(channels) - 10} more_"
        
        keyboard.append([InlineKeyboardButton("« Back", callback_data="back_dashboard")])
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        text,
        parse_mode="Markdown",
        reply_markup=reply_markup
    )

async def show_channel_management(query, context, chat_id: int):
    """Show management options for a specific channel"""
    channel = db.get_channel_by_id(chat_id)
    
    if not channel:
        await query.answer("Channel not found")
        await show_channel_list(query, context)
        return
    
    name = (channel.get('name') or 'Unknown')
    chat_type = (channel.get('chat_type') or 'unknown')
    icon = "📢" if chat_type == 'channel' else "👥"
    reactions_on = channel.get('reactions_enabled', True)
    reactions_status = "✅ চালু" if reactions_on else "❌ বন্ধ"
    
    text = f"{icon} *{name}*\n\n"
    text += f"• Type: {chat_type}\n"
    text += f"• ID: `{chat_id}`\n"
    text += f"• Reactions: {reactions_status}\n"
    
    keyboard = [
        [InlineKeyboardButton("📊 Stats দেখুন", callback_data=f"ch_stats_{chat_id}")],
        [InlineKeyboardButton("ℹ️ বিস্তারিত তথ্য", callback_data=f"ch_info_{chat_id}")],
        [InlineKeyboardButton("👥 এডমিন লিস্ট", callback_data=f"ch_admins_{chat_id}")],
        [
            InlineKeyboardButton(
                "❌ Reaction বন্ধ" if reactions_on else "✅ Reaction চালু",
                callback_data=f"toggle_reaction_{chat_id}"
            )
        ],
        [InlineKeyboardButton("🎨 emoji", callback_data=f"emoji_select_{chat_id}")],
        [InlineKeyboardButton("🔄 ডাটা রিফ্রেশ", callback_data=f"ch_refresh_{chat_id}")],
        [InlineKeyboardButton("🗑️ ডিলিট", callback_data=f"ch_delete_{chat_id}")],
        [InlineKeyboardButton("« Back", callback_data="channel_list")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    try:
        await query.edit_message_text(
            text,
            parse_mode="Markdown",
            reply_markup=reply_markup
        )
    except telegram_error.BadRequest as e:
        if "Message is not modified" not in str(e):
            raise
        await query.answer("✅ No changes detected")

async def show_channel_info(query, context, chat_id: int):
    """Show detailed channel info"""
    channel = db.get_channel_by_id(chat_id)
    
    if not channel:
        await query.answer("Channel not found")
        return
    
    name = (channel.get('name') or 'Unknown')
    username = (channel.get('username') or 'Private')
    chat_type = (channel.get('chat_type') or 'unknown')
    description = (channel.get('description') or 'No description')
    members = (channel.get('total_members') or 0)
    messages = (channel.get('total_messages') or 0)
    invite_link = (channel.get('invite_link') or 'Not available')
    collected_at = (channel.get('collected_at') or 'Never')
    
    text = f"ℹ️ *{name}* - বিস্তারিত\n\n"
    text += f"• Username: @{username}\n" if username != 'Private' else "• Username: Private\n"
    text += f"• Type: {chat_type}\n"
    text += f"• ID: `{chat_id}`\n"
    text += f"• Members: {members:,}\n"
    text += f"• Messages: {messages:,}\n"
    text += f"• Description: {description[:100] if description else 'N/A'}...\n" if description and len(description) > 100 else f"• Description: {description or 'N/A'}\n"
    text += f"• Last Collected: {collected_at}\n"
    
    if invite_link and invite_link != 'Not available':
        text += f"\n🔗 [Invite Link]({invite_link})"
    
    keyboard = [
        [InlineKeyboardButton("✏️ নাম পরিবর্তন", callback_data=f"ch_edit_name_{chat_id}")],
        [InlineKeyboardButton("📄 বিবরণ পরিবর্তন", callback_data=f"ch_edit_desc_{chat_id}")],
        [InlineKeyboardButton("« Back", callback_data=f"manage_{chat_id}")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    try:
        await query.edit_message_text(
            text,
            parse_mode="Markdown",
            reply_markup=reply_markup,
            disable_web_page_preview=True
        )
    except telegram_error.BadRequest as e:
        if "Message is not modified" not in str(e):
            raise
        await query.answer("✅ No changes detected")

async def show_channel_admins(query, context, chat_id: int):
    """Show channel admin list"""
    channel = db.get_channel_by_id(chat_id)
    
    if not channel:
        await query.answer("Channel not found")
        return
    
    name = (channel.get('name') or 'Unknown')
    admin_list = (channel.get('admin_list') or [])
    
    text = f"👥 *{name}* - এডমিন লিস্ট\n\n"
    
    if not admin_list:
        text += "No admin data collected.\n\nClick 'ডাটা রিফ্রেশ' to collect admin info."
    else:
        for i, admin in enumerate(admin_list[:15]):
            username = admin.get('username', 'N/A')
            first_name = admin.get('first_name', 'Unknown')
            is_owner = admin.get('is_owner', False)
            role = "👑 Owner" if is_owner else "⚙️ Admin"
            
            text += f"{i+1}. {role} {first_name}"
            if username:
                text += f" (@{username})"
            text += "\n"
        
        if len(admin_list) > 15:
            text += f"\n_...and {len(admin_list) - 15} more_"
    
    keyboard = [
        [InlineKeyboardButton("➕ এডমিন যোগ করুন", callback_data=f"add_admin_{chat_id}"),
         InlineKeyboardButton("🌍 সব চ্যানেলে যোগ করুন", callback_data=f"add_admin_all_{chat_id}")],
        [InlineKeyboardButton("🔄 রিফ্রেশ", callback_data=f"ch_refresh_{chat_id}")],
        [InlineKeyboardButton("« Back", callback_data=f"manage_{chat_id}")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        text,
        parse_mode="Markdown",
        reply_markup=reply_markup
    )

async def show_channel_stats(query, context, chat_id: int):
    """Show channel reaction stats"""
    channel = db.get_channel_by_id(chat_id)
    stats = db.get_channel_reaction_stats(chat_id)
    
    if not channel:
        await query.answer("Channel not found")
        return
    
    name = channel.get('name', 'Unknown')
    emoji_pool = channel.get('emoji_pool', DEFAULT_EMOJI_POOL)
    
    text = f"📊 *{name}* - স্ট্যাটিস্টিক্স\n\n"
    text += f"*Reaction Stats:*\n"
    text += f"• আজ: {stats['today']}\n"
    text += f"• মোট: {stats['total']}\n\n"
    text += f"*Current Emoji Pool:*\n"
    text += " ".join(emoji_pool) if emoji_pool else "Default emojis"
    
    keyboard = [
        [InlineKeyboardButton("« Back", callback_data=f"manage_{chat_id}")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        text,
        parse_mode="Markdown",
        reply_markup=reply_markup
    )

async def toggle_channel_reactions(query, context, chat_id: int):
    """Toggle reactions for a channel"""
    channel = db.get_channel_by_id(chat_id)
    
    if not channel:
        await query.answer("Channel not found")
        return
    
    current = channel.get('reactions_enabled', True)
    new_state = not current
    
    db.set_channel_reactions_enabled(chat_id, new_state)
    
    status = "চালু" if new_state else "বন্ধ"
    await query.answer(f"✅ Reactions {status} করা হয়েছে")
    
    await show_channel_management(query, context, chat_id)

async def show_emoji_selector(query, context, chat_id: int):
    """Show emoji selector with preset emojis"""
    from config import DEFAULT_EMOJI_POOL
    channel = db.get_channel_by_id(chat_id)
    
    if not channel:
        await query.answer("Channel not found")
        return
    
    EMOJI_CHOICES = DEFAULT_EMOJI_POOL
    selected_emojis = channel.get('emoji_pool') or EMOJI_CHOICES
    
    text = "😀 🎨 *Emoji সিলেক্ট করুন*\n\n"
    text += "নিম্নলিখিত emojis থেকে select করুন:\n"
    text += "✅ = selected, ➕ = not selected\n\n"
    
    keyboard = []
    row = []
    for emoji in EMOJI_CHOICES:
        is_selected = emoji in selected_emojis
        btn_text = f"✅ {emoji}" if is_selected else f"➕ {emoji}"
        row.append(InlineKeyboardButton(btn_text, callback_data=f"emoji_toggle_{chat_id}_{emoji}"))
        
        if len(row) == 2:
            keyboard.append(row)
            row = []
    
    if row:
        keyboard.append(row)
    
    keyboard.append([InlineKeyboardButton("« Back", callback_data=f"manage_{chat_id}")])
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    try:
        await query.edit_message_text(
            text,
            parse_mode="Markdown",
            reply_markup=reply_markup
        )
    except telegram_error.BadRequest as e:
        if "Message is not modified" not in str(e):
            raise
        await query.answer("✅ Updated")

async def toggle_emoji_selection(query, context, chat_id: int, emoji: str):
    """Toggle emoji selection for a channel"""
    from config import DEFAULT_EMOJI_POOL
    EMOJI_CHOICES = DEFAULT_EMOJI_POOL
    channel = db.get_channel_by_id(chat_id)
    if not channel:
        await query.answer("Channel not found")
        return
    
    selected_emojis = list(channel.get('emoji_pool') or EMOJI_CHOICES)
    
    if emoji in selected_emojis:
        if len(selected_emojis) > 1:
            selected_emojis.remove(emoji)
            await query.answer(f"✅ {emoji} removed")
        else:
            await query.answer("❌ Minimum 1 emoji required!")
            return
    else:
        selected_emojis.append(emoji)
        await query.answer(f"✅ {emoji} added")
    
    db.set_channel_emoji_pool(chat_id, selected_emojis)
    await show_emoji_selector(query, context, chat_id)

async def refresh_single_channel(query, context, chat_id: int):
    """Refresh data for a single channel"""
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
                }
                admin_list.append(admin_info)
                
                if admin.user.id == context.bot.id:
                    bot_permissions = {
                        'can_delete_messages': getattr(admin, 'can_delete_messages', False),
                        'can_post_messages': getattr(admin, 'can_post_messages', False),
                    }
        except Exception:
            pass
        
        invite_link = None
        try:
            invite_link = await context.bot.export_chat_invite_link(chat_id)
        except Exception:
            pass
        
        photo_id = None
        if chat.photo:
            photo_id = chat.photo.big_file_id
        
        db.update_channel_info(
            chat_id=chat_id,
            name=chat.title,
            username=chat.username,
            chat_type=chat.type,
            description=chat.description,
            invite_link=invite_link,
            photo_id=photo_id,
            total_members=member_count,
            admin_list=admin_list,
            bot_permissions=bot_permissions
        )
        
        await query.answer("✅ ডাটা রিফ্রেশ হয়েছে")
        
    except Exception as e:
        logger.error(f"Failed to refresh channel {chat_id}: {e}")
        await query.answer(f"❌ Failed: {str(e)[:30]}")
    
    await show_channel_management(query, context, chat_id)

async def refresh_all_channels(query, context):
    """Refresh data for all channels"""
    channels = db.get_all_channels()
    
    if not channels:
        await query.answer("No channels to refresh")
        return
    
    await query.edit_message_text(
        f"🔄 *Refreshing {len(channels)} channels...*\n\nPlease wait...",
        parse_mode="Markdown"
    )
    
    success = 0
    failed = 0
    
    for ch in channels:
        try:
            chat_id = ch['chat_id']
            chat = await context.bot.get_chat(chat_id)
            member_count = await context.bot.get_chat_member_count(chat_id)
            
            admin_list = []
            try:
                admins = await context.bot.get_chat_administrators(chat_id)
                for admin in admins:
                    admin_list.append({
                        'user_id': admin.user.id,
                        'username': admin.user.username,
                        'first_name': admin.user.first_name,
                        'is_owner': admin.status == 'creator',
                    })
            except Exception:
                pass
            
            db.update_channel_info(
                chat_id=chat_id,
                name=chat.title,
                username=chat.username,
                chat_type=chat.type,
                description=chat.description,
                total_members=member_count,
                admin_list=admin_list
            )
            success += 1
            
        except Exception as e:
            logger.warning(f"Failed to refresh {ch.get('name', ch['chat_id'])}: {e}")
            failed += 1
    
    await show_dashboard(query, context)
    await query.answer(f"✅ {success} refreshed, {failed} failed")

async def confirm_delete_channel(query, context, chat_id: int):
    """Show delete confirmation"""
    channel = db.get_channel_by_id(chat_id)
    
    if not channel:
        await query.answer("Channel not found")
        return
    
    name = channel.get('name', 'Unknown')
    
    text = f"🗑️ *Delete {name}?*\n\n"
    text += "This will remove all tracking data for this channel.\n"
    text += "The bot will NOT leave the channel."
    
    keyboard = [
        [InlineKeyboardButton("✅ Yes, Delete", callback_data=f"confirm_delete_{chat_id}")],
        [InlineKeyboardButton("❌ Cancel", callback_data=f"manage_{chat_id}")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        text,
        parse_mode="Markdown",
        reply_markup=reply_markup
    )

async def show_settings(query, context):
    """Show settings - for customization options"""
    text = "⚙️ *Settings*\n\n"
    text += "এখান থেকে বট কাস্টমাইজ করতে পারবেন।\n"
    
    keyboard = [
        [InlineKeyboardButton("➕ Required Channel যোগ", callback_data="add_channel")],
        [InlineKeyboardButton("📋 Required Channels দেখুন", callback_data="view_required")],
        [InlineKeyboardButton("« Back", callback_data="back")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        text,
        parse_mode="Markdown",
        reply_markup=reply_markup
    )

async def show_required_channels(query):
    """Show all required channels"""
    required_channels = db.get_all_required_channels()
    
    if not required_channels:
        text = "📋 *Required Channels/Groups*\n\nNo required channels set yet."
        keyboard = [[InlineKeyboardButton("« Back", callback_data="back_settings")]]
    else:
        text = "📋 *Required Channels/Groups*\n\n"
        for ch in required_channels:
            if ch['username']:
                text += f"• @{ch['username']}\n"
            else:
                text += f"• {ch['name'] or 'Private'} (ID: {ch['chat_id']})\n"
        
        keyboard = []
        for ch in required_channels[:5]:
            remove_button = InlineKeyboardButton(
                f"🗑️ Remove @{ch['username']}" if ch['username'] else f"🗑️ Remove {ch['name']}",
                callback_data=f"remove_required_{ch['chat_id']}"
            )
            keyboard.append([remove_button])
        
        keyboard.append([InlineKeyboardButton("« Back", callback_data="back_settings")])
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        text,
        parse_mode="Markdown",
        reply_markup=reply_markup
    )

async def show_main_menu(query):
    """Show main admin panel menu"""
    keyboard = [
        [InlineKeyboardButton("📊 Dashboard", callback_data="dashboard")],
        [InlineKeyboardButton("⚙️ Settings", callback_data="settings")],
        [InlineKeyboardButton("❌ Close", callback_data="close")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        "🤖 *Admin Panel*\n\n"
        "Choose an option:",
        parse_mode="Markdown",
        reply_markup=reply_markup
    )

async def handle_text_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle text input from admin"""
    if not update.message or not update.effective_user:
        return
    
    user_id = update.effective_user.id
    if user_id != ADMIN_USER_ID:
        return
    
    waiting_for = context.user_data.get('waiting_for')
    if not waiting_for:
        return
    
    context.user_data['waiting_for'] = None
    text_input = update.message.text.strip()
    
    if waiting_for == 'add_required_channel':
        await handle_add_required_channel(update, context, text_input)
    elif waiting_for == 'edit_channel_name':
        await handle_edit_channel_name(update, context, text_input)
    elif waiting_for == 'edit_channel_desc':
        await handle_edit_channel_desc(update, context, text_input)
    elif waiting_for == 'add_admin_all_input':
        await handle_add_admin_all(update, context, text_input)
    elif waiting_for == 'add_admin_input':
        await handle_add_admin(update, context, text_input)

async def handle_add_required_channel(update: Update, context: ContextTypes.DEFAULT_TYPE, channel_input: str):
    """Handle adding required channel"""
    if not channel_input:
        await update.message.reply_text("❌ Empty input. Please send a channel username or ID.")
        return
    
    chat = None
    
    try:
        chat = await context.bot.get_chat(channel_input)
    except Exception:
        try:
            if channel_input.startswith("@"):
                chat = await context.bot.get_chat(channel_input[1:])
            elif channel_input.lstrip("-").isdigit():
                chat = await context.bot.get_chat(int(channel_input))
        except Exception:
            pass
    
    if chat:
        if db.add_required_channel(chat.id, chat.title or chat.first_name, chat.username):
            await update.message.reply_text(
                f"✅ *Added required channel*\n\n"
                f"Name: {chat.title or chat.first_name}\n"
                f"ID: `{chat.id}`\n"
                f"Username: @{chat.username or 'Private'}",
                parse_mode="Markdown"
            )
        else:
            await update.message.reply_text("ℹ️ This channel is already in the required list.")
    else:
        await update.message.reply_text(
            "❌ *Could not find channel/group*\n\n"
            "Please make sure:\n"
            "1. Bot is admin in the channel/group\n"
            "2. You sent the correct username or ID",
            parse_mode="Markdown"
        )

async def handle_edit_channel_name(update: Update, context: ContextTypes.DEFAULT_TYPE, new_name: str):
    """Handle editing channel name via Telegram API"""
    user_id = update.effective_user.id
    chat_id = SELECTED_CHANNEL.get(user_id)
    
    if not chat_id:
        await update.message.reply_text("❌ No channel selected")
        return
    
    try:
        await context.bot.set_chat_title(chat_id, new_name)
        db.update_channel_info(chat_id=chat_id, name=new_name)
        await update.message.reply_text(f"✅ Channel name changed to: {new_name}")
    except Exception as e:
        await update.message.reply_text(f"❌ Failed: {str(e)[:100]}")

async def handle_edit_channel_desc(update: Update, context: ContextTypes.DEFAULT_TYPE, new_desc: str):
    """Handle editing channel description via Telegram API"""
    user_id = update.effective_user.id
    chat_id = SELECTED_CHANNEL.get(user_id)
    
    if not chat_id:
        await update.message.reply_text("❌ No channel selected")
        return
    
    try:
        await context.bot.set_chat_description(chat_id, new_desc)
        db.update_channel_info(chat_id=chat_id, description=new_desc)
        await update.message.reply_text(f"✅ Channel description updated")
    except Exception as e:
        await update.message.reply_text(f"❌ Failed: {str(e)[:100]}")

async def handle_add_admin_all(update: Update, context: ContextTypes.DEFAULT_TYPE, admin_input: str):
    """Handle adding admin to all channels"""
    if not admin_input:
        await update.message.reply_text("❌ Empty")
        return
    
    try:
        await update.message.reply_text("⏳ Processing...")
        all_channels = db.get_all_channels() or []
        s = f = 0
        
        # Only accept numeric user IDs
        if not admin_input.lstrip("-").isdigit():
            await update.message.reply_text("❌ Please send only numeric user ID (e.g., 1234567890)")
            return
        
        target_user_id = int(admin_input)
        
        for ch in all_channels[:50]:
            cid = ch.get('chat_id')
            try:
                await context.bot.promote_chat_member(
                    cid, 
                    target_user_id, 
                    can_manage_chat=True, 
                    can_delete_messages=True, 
                    can_restrict_members=True, 
                    can_promote_members=True, 
                    can_change_info=True, 
                    can_invite_users=True, 
                    can_pin_messages=True
                )
                s += 1
            except Exception as e:
                f += 1
        await update.message.reply_text(f"✅ Done\n\n✔ {s}\n❌ {f}")
    except Exception as e:
        await update.message.reply_text(f"❌ {str(e)[:30]}")

async def handle_add_admin(update: Update, context: ContextTypes.DEFAULT_TYPE, admin_input: str):
    """Handle adding new admin to channel"""
    user_id = update.effective_user.id
    chat_id = SELECTED_CHANNEL.get(user_id)
    
    if not chat_id:
        await update.message.reply_text("❌ No channel selected")
        return
    
    if not admin_input:
        await update.message.reply_text("❌ Empty input. Please send numeric user ID or bot username.")
        return
    
    try:
        user_id_to_add = None
        
        # Accept both numeric IDs and usernames
        if admin_input.lstrip("-").isdigit():
            # Numeric ID
            user_id_to_add = int(admin_input)
        elif admin_input.startswith("@"):
            # Username with @
            user_id_to_add = admin_input[1:]
        else:
            # Username without @
            user_id_to_add = admin_input
        
        # Directly try to promote without checking membership first
        try:
            await context.bot.promote_chat_member(
                chat_id,
                user_id_to_add,
                can_manage_chat=True,
                can_delete_messages=True,
                can_restrict_members=True,
                can_promote_members=True,
                can_change_info=True,
                can_invite_users=True,
                can_pin_messages=True
            )
            
            # Try to get user info for confirmation message
            user = None
            try:
                member = await context.bot.get_chat_member(chat_id, user_id_to_add)
                user = member.user
            except:
                pass
            
            if user:
                await update.message.reply_text(
                    f"✅ এডমিন যোগ হয়েছে\n\n"
                    f"Name: {user.first_name} {user.last_name or ''}\n"
                    f"Username: @{user.username or 'Private'}\n"
                    f"ID: {user.id}",
                    parse_mode="HTML"
                )
            else:
                await update.message.reply_text(f"✅ এডমিন যোগ হয়েছে\n\nID: {user_id_to_add}", parse_mode="HTML")
                
        except Exception as e:
            error_str = str(e).lower()
            if "chat_admin_required" in error_str:
                await update.message.reply_text(
                    "❌ *বট এর sufficient permissions নেই*\n\n"
                    "নিশ্চিত করুন:\n"
                    "1. বট গ্রুপে admin হিসেবে যোগ করেছেন\n"
                    "2. বট এর সব permissions enable করেছেন",
                    parse_mode="Markdown"
                )
            elif "user_not_found" in error_str or "invalid_user_id" in error_str:
                await update.message.reply_text(
                    f"❌ *ব্যবহারকারী খুঁজে পাওয়া যায়নি*\n\n"
                    f"Input: `{admin_input}`\n\n"
                    "উদাহরণ:\n"
                    "• ID: `1234567890`\n"
                    "• Bot: `@mybot` or `mybot`",
                    parse_mode="Markdown"
                )
            else:
                await update.message.reply_text(f"❌ Error: {str(e)[:100]}")
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {str(e)[:100]}")

def get_admin_handlers():
    """Get admin panel handlers"""
    return [
        CommandHandler("panel", panel_command),
        CallbackQueryHandler(panel_callback, pattern="^(dashboard|settings|close|back|channel_list|refresh_all_data|add_channel|view_required|remove_required_|manage_|ch_|add_admin_all_|add_admin_|confirm_delete_|set_emoji_|emoji_)"),
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text_input),
    ]
