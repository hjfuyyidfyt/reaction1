from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, CommandHandler, CallbackQueryHandler, MessageHandler, filters
from telegram import error as telegram_error
import database as db
from config import DEFAULT_EMOJI_POOL
import logging

logger = logging.getLogger(__name__)

SELECTED_CHANNEL = {}

async def user_panel_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /user_panel command - shows user dashboard"""
    if not update.message or not update.effective_user:
        return
    
    user_id = update.effective_user.id
    
    keyboard = [
        [InlineKeyboardButton("📊 আমার চ্যানেল/গ্রুপ", callback_data="user_dashboard")],
        [InlineKeyboardButton("❌ Close", callback_data="user_close")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await update.message.reply_text(
        "👤 *ইউজার প্যানেল*\n\n"
        "Choose an option:",
        parse_mode="Markdown",
        reply_markup=reply_markup
    )

async def user_panel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle user panel button clicks"""
    try:
        query = update.callback_query
        if not query or not query.from_user or not query.data:
            return
        
        await query.answer()
        
        action = query.data
        user_id = query.from_user.id
        
        try:
            if action == "user_dashboard":
                await show_user_dashboard(query, context, user_id)
            elif action == "user_close":
                await query.delete_message()
            elif action == "user_back":
                await show_main_user_menu(query, user_id)
            elif action.startswith("user_manage_"):
                chat_id = int(action.replace("user_manage_", ""))
                SELECTED_CHANNEL[user_id] = chat_id
                await show_user_channel_management(query, context, user_id, chat_id)
            elif action.startswith("user_ch_info_"):
                chat_id = int(action.replace("user_ch_info_", ""))
                await show_user_channel_info(query, context, user_id, chat_id)
            elif action.startswith("user_ch_stats_"):
                chat_id = int(action.replace("user_ch_stats_", ""))
                await show_user_channel_stats(query, context, user_id, chat_id)
            elif action.startswith("user_ch_refresh_"):
                chat_id = int(action.replace("user_ch_refresh_", ""))
                await refresh_user_single_channel(query, context, user_id, chat_id)
            elif action.startswith("user_toggle_reaction_"):
                chat_id = int(action.replace("user_toggle_reaction_", ""))
                await toggle_user_channel_reactions(query, context, user_id, chat_id)
            elif action.startswith("user_emoji_select_"):
                chat_id = int(action.replace("user_emoji_select_", ""))
                await show_user_emoji_selector(query, context, user_id, chat_id)
            elif action.startswith("user_emoji_toggle_"):
                parts = action.replace("user_emoji_toggle_", "").rsplit("_", 1)
                chat_id = int(parts[0])
                emoji = parts[1]
                await toggle_user_emoji_selection(query, context, user_id, chat_id, emoji)
            elif action.startswith("user_add_admin_all_"):
                chat_id = int(action.replace("user_add_admin_all_", ""))
                SELECTED_CHANNEL[user_id] = chat_id
                await query.answer()
                await query.message.reply_text("🌍 *সব চ্যানেলে এডমিন যোগ করুন*\n\nUsername (@) বা ID পাঠান:")
                context.user_data['waiting_for'] = 'user_add_admin_all_input'
            elif action.startswith("user_add_admin_"):
                chat_id = int(action.replace("user_add_admin_", ""))
                SELECTED_CHANNEL[user_id] = chat_id
                await query.edit_message_text(
                    "➕ *এডমিন যোগ করুন*\n\n"
                    "ব্যবহারকারীর numeric ID পাঠান (শুধুমাত্র সংখ্যা):\n\n"
                    "উদাহরণ: `1234567890`",
                    parse_mode="Markdown"
                )
                context.user_data['waiting_for'] = 'user_add_admin_input'
            elif action.startswith("user_ch_edit_name_"):
                chat_id = int(action.replace("user_ch_edit_name_", ""))
                channel = db.get_channel_by_id(chat_id)
                chat_type = (channel.get('chat_type') or 'unknown') if channel else 'unknown'
                type_label = "Group" if chat_type != 'channel' else "Channel"
                SELECTED_CHANNEL[user_id] = chat_id
                await query.edit_message_text(
                    f"✏️ *Change {type_label} Name*\n\n"
                    f"Send me the new name for this {type_label.lower()}:",
                    parse_mode="Markdown"
                )
                context.user_data['waiting_for'] = 'user_edit_channel_name'
            elif action.startswith("user_ch_edit_desc_"):
                chat_id = int(action.replace("user_ch_edit_desc_", ""))
                channel = db.get_channel_by_id(chat_id)
                chat_type = (channel.get('chat_type') or 'unknown') if channel else 'unknown'
                type_label = "Group" if chat_type != 'channel' else "Channel"
                SELECTED_CHANNEL[user_id] = chat_id
                await query.edit_message_text(
                    f"📄 *Change {type_label} Description*\n\n"
                    f"Send me the new description for this {type_label.lower()}:",
                    parse_mode="Markdown"
                )
                context.user_data['waiting_for'] = 'user_edit_channel_desc'
        except Exception as e:
            logger.error(f"User action '{action}' error: {e}", exc_info=True)
            await query.answer(f"❌ Error: {str(e)[:30]}")
    except Exception as e:
        logger.error(f"User panel callback error: {e}", exc_info=True)

async def show_main_user_menu(query, user_id: int):
    """Show main user panel menu"""
    keyboard = [
        [InlineKeyboardButton("📊 আমার চ্যানেল/গ্রুপ", callback_data="user_dashboard")],
        [InlineKeyboardButton("❌ Close", callback_data="user_close")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        "👤 *ইউজার প্যানেল*\n\n"
        "Choose an option:",
        parse_mode="Markdown",
        reply_markup=reply_markup
    )

async def show_user_dashboard(query, context, user_id: int):
    """Show user dashboard with channels/groups where user is member and bot is admin"""
    try:
        all_channels = db.get_all_channels()
        
        if not all_channels:
            text = "📊 *আমার চ্যানেল/গ্রুপ*\n\nকোনো চ্যানেল/গ্রুপ খুঁজে পাওয়া যায়নি।"
            keyboard = [[InlineKeyboardButton("« Back", callback_data="user_back")]]
        else:
            user_channels = []
            
            for ch in all_channels:
                chat_id = ch.get('chat_id')
                if not chat_id:
                    continue
                
                try:
                    member = await context.bot.get_chat_member(chat_id, user_id)
                    if member and member.status in ['administrator', 'creator']:
                        user_channels.append(ch)
                except Exception:
                    continue
            
            if not user_channels:
                text = "📊 *আমার চ্যানেল/গ্রুপ*\n\nআপনি যেকোনো চ্যানেল/গ্রুপের অ্যাডমিন নন।"
                keyboard = [[InlineKeyboardButton("« Back", callback_data="user_back")]]
            else:
                text = "📊 *আমার চ্যানেল/গ্রুপ*\n\n"
                keyboard = []
                
                for i, ch in enumerate(user_channels[:10]):
                    chat_type = ch.get('chat_type') or 'unknown'
                    icon = "📢" if chat_type == 'channel' else "👥"
                    name = (ch.get('name') or 'Unknown')[:20]
                    members = ch.get('total_members') or 0
                    reactions_on = "✅" if ch.get('reactions_enabled', True) else "❌"
                    
                    text += f"{i+1}. {icon} *{name}*\n"
                    text += f"   👥 {members:,} | Reactions: {reactions_on}\n\n"
                    
                    keyboard.append([
                        InlineKeyboardButton(f"⚙️ {name[:15]}", callback_data=f"user_manage_{ch['chat_id']}")
                    ])
                
                if len(user_channels) > 10:
                    text += f"\n_...and {len(user_channels) - 10} more_"
                
                keyboard.append([InlineKeyboardButton("« Back", callback_data="user_back")])
        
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
    except Exception as e:
        logger.error(f"User dashboard error: {e}")
        await query.answer(f"❌ Error: {str(e)[:50]}")

async def show_user_channel_management(query, context, user_id: int, chat_id: int):
    """Show management options for a specific channel"""
    channel = db.get_channel_by_id(chat_id)
    
    if not channel:
        await query.answer("Channel not found")
        await show_user_dashboard(query, context, user_id)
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
        [InlineKeyboardButton("📊 Stats দেখুন", callback_data=f"user_ch_stats_{chat_id}")],
        [InlineKeyboardButton("ℹ️ বিস্তারিত তথ্য", callback_data=f"user_ch_info_{chat_id}")],
        [
            InlineKeyboardButton(
                "❌ Reaction বন্ধ" if reactions_on else "✅ Reaction চালু",
                callback_data=f"user_toggle_reaction_{chat_id}"
            )
        ],
        [InlineKeyboardButton("🎨 emoji", callback_data=f"user_emoji_select_{chat_id}")],
        [InlineKeyboardButton("🔄 ডাটা রিফ্রেশ", callback_data=f"user_ch_refresh_{chat_id}")],
        [InlineKeyboardButton("« Back", callback_data="user_dashboard")]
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

async def show_user_channel_info(query, context, user_id: int, chat_id: int):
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
        [InlineKeyboardButton("✏️ নাম পরিবর্তন", callback_data=f"user_ch_edit_name_{chat_id}")],
        [InlineKeyboardButton("📄 বিবরণ পরিবর্তন", callback_data=f"user_ch_edit_desc_{chat_id}")],
        [InlineKeyboardButton("« Back", callback_data=f"user_manage_{chat_id}")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        text,
        parse_mode="Markdown",
        reply_markup=reply_markup,
        disable_web_page_preview=True
    )

async def show_user_channel_admins(query, context, user_id: int, chat_id: int):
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
        [InlineKeyboardButton("➕ এডমিন যোগ করুন", callback_data=f"user_add_admin_{chat_id}"),
         InlineKeyboardButton("🌍 সব চ্যানেলে যোগ করুন", callback_data=f"user_add_admin_all_{chat_id}")],
        [InlineKeyboardButton("🔄 রিফ্রেশ", callback_data=f"user_ch_refresh_{chat_id}")],
        [InlineKeyboardButton("« Back", callback_data=f"user_manage_{chat_id}")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        text,
        parse_mode="Markdown",
        reply_markup=reply_markup
    )

async def show_user_channel_stats(query, context, user_id: int, chat_id: int):
    """Show channel reaction stats"""
    channel = db.get_channel_by_id(chat_id)
    stats = db.get_channel_reaction_stats(chat_id)
    
    if not channel:
        await query.answer("Channel not found")
        return
    
    name = (channel.get('name') or 'Unknown')
    emoji_pool = channel.get('emoji_pool', DEFAULT_EMOJI_POOL)
    
    text = f"📊 *{name}* - স্ট্যাটিস্টিক্স\n\n"
    text += f"*Reaction Stats:*\n"
    text += f"• আজ: {stats['today']}\n"
    text += f"• মোট: {stats['total']}\n\n"
    text += f"*Current Emoji Pool:*\n"
    text += " ".join(emoji_pool) if emoji_pool else "Default emojis"
    
    keyboard = [
        [InlineKeyboardButton("« Back", callback_data=f"user_manage_{chat_id}")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        text,
        parse_mode="Markdown",
        reply_markup=reply_markup
    )

async def toggle_user_channel_reactions(query, context, user_id: int, chat_id: int):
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
    
    await show_user_channel_management(query, context, user_id, chat_id)

async def show_user_emoji_selector(query, context, user_id: int, chat_id: int):
    """Show emoji selector with preset emojis for user"""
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
        row.append(InlineKeyboardButton(btn_text, callback_data=f"user_emoji_toggle_{chat_id}_{emoji}"))
        
        if len(row) == 2:
            keyboard.append(row)
            row = []
    
    if row:
        keyboard.append(row)
    
    keyboard.append([InlineKeyboardButton("« Back", callback_data=f"user_manage_{chat_id}")])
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

async def toggle_user_emoji_selection(query, context, user_id: int, chat_id: int, emoji: str):
    """Toggle emoji selection for a channel (user version)"""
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
    await show_user_emoji_selector(query, context, user_id, chat_id)

async def refresh_user_single_channel(query, context, user_id: int, chat_id: int):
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
    
    await show_user_channel_management(query, context, user_id, chat_id)

async def handle_user_text_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle text input from user"""
    if not update.message or not update.effective_user:
        return
    
    user_id = update.effective_user.id
    
    waiting_for = context.user_data.get('waiting_for')
    if not waiting_for:
        return
    
    context.user_data['waiting_for'] = None
    text_input = update.message.text.strip()
    
    if waiting_for == 'user_edit_channel_name':
        await handle_user_edit_channel_name(update, context, text_input)
    elif waiting_for == 'user_edit_channel_desc':
        await handle_user_edit_channel_desc(update, context, text_input)
    elif waiting_for == 'user_add_admin_all_input':
        await handle_user_add_admin_all(update, context, text_input)
    elif waiting_for == 'user_add_admin_input':
        await handle_user_add_admin(update, context, text_input)

async def handle_user_edit_channel_name(update: Update, context: ContextTypes.DEFAULT_TYPE, new_name: str):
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

async def handle_user_add_admin_all(update: Update, context: ContextTypes.DEFAULT_TYPE, admin_input: str):
    """Handle adding admin to all channels where user is admin"""
    user_id = update.effective_user.id
    if not admin_input:
        await update.message.reply_text("❌ Empty")
        return
    
    try:
        await update.message.reply_text("⏳ Processing...")
        all_channels = db.get_all_channels() or []
        s = f = sk = 0
        
        # Parse the admin input - only numeric IDs
        target_user_id = None
        if admin_input.lstrip("-").isdigit():
            target_user_id = int(admin_input)
        
        if not target_user_id:
            await update.message.reply_text(
                "❌ *Invalid input*\n\n"
                "Please send only numeric user ID (e.g., `1234567890`)\n"
                "Username format not supported."
            )
            return
        
        for ch in all_channels[:15]:
            cid = ch.get('chat_id')
            try:
                m = await context.bot.get_chat_member(cid, user_id)
                if m.status not in ['creator', 'administrator']:
                    sk += 1
                    continue
                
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
        await update.message.reply_text(f"✅ Done\n\n✔ {s}\n❌ {f}\n⏭ {sk}")
    except Exception as e:
        await update.message.reply_text(f"❌ {str(e)[:30]}")

async def handle_user_edit_channel_desc(update: Update, context: ContextTypes.DEFAULT_TYPE, new_desc: str):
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

async def handle_user_add_admin(update: Update, context: ContextTypes.DEFAULT_TYPE, admin_input: str):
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

def get_user_panel_handlers():
    """Get user panel handlers"""
    return [
        CommandHandler("user_panel", user_panel_command),
        CallbackQueryHandler(user_panel_callback, pattern="^user_"),
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_user_text_input),
    ]
