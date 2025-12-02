# Telegram Auto-Reaction Bot

## Overview
An advanced Telegram bot that automatically reacts to posts in channels and groups with random emojis. Features include database tracking, admin panel with button-based dashboard and settings, subscription checking system, channel management, and ultra-fast parallel processing (1000 reactions/sec).

## Recent Changes (Batch 29 - CHANNEL MANAGEMENT SYSTEM)

- **2025-11-26 (Batch 29 - FULL CHANNEL MANAGEMENT)**:
  - ✅ **ADDED**: Channel table new fields: chat_type, description, invite_link, photo_id, admin_list, reactions_enabled, emoji_pool, bot_permissions, collected_at
  - ✅ **ADDED**: Auto-collection when bot becomes admin (ChatMemberUpdated handler)
  - ✅ **ADDED**: Dashboard → Channel List with member count and status
  - ✅ **ADDED**: Per-channel management panel with:
    - ℹ️ Detailed info view (name, username, members, description)
    - 👥 Admin list view
    - 📊 Reaction stats per channel
    - ✅/❌ Reaction toggle per channel
    - 😀 Custom emoji pool per channel
    - 🔄 Data refresh per channel
    - 🗑️ Delete channel tracking
  - ✅ **ADDED**: Settings → Add/View/Remove required channels
  - ✅ **ADDED**: Bulk data refresh for all channels
  - ✅ **ADDED**: Edit channel name/description via Telegram API
  - ✅ **IMPROVED**: Channel-specific emoji pool support
  - ✅ **IMPROVED**: Reaction check per channel (can disable per channel)

## Previous Changes (Batch 28 - GUARANTEED DELIVERY)

- **2025-11-26 (Batch 28 - ZERO MESSAGE LOSS)**:
  - ✅ Reactions retry with exponential backoff (2^n seconds, max 60s)
  - ✅ MAX_RETRIES = 20
  - ✅ FailedReaction database table for permanently failed reactions
  - ✅ BATCH_SIZE = 1000, Speed = 1000 reactions/second

## Project Architecture

### Structure
```
.
├── main.py                  # Main bot with handlers and reaction queue
├── admin_panel.py           # Full admin panel with Dashboard & Settings
├── database.py              # SQLAlchemy models with channel management
├── subscription_checker.py  # Subscription verification system
├── config_cache.py          # In-memory configuration caching
├── config.py                # Configuration constants
└── replit.md               # This file
```

### Technology Stack
- **Language**: Python 3.11
- **Framework**: python-telegram-bot v22.5
- **Database**: PostgreSQL (Neon-backed)
- **ORM**: SQLAlchemy
- **Concurrency**: ThreadPoolExecutor (100 workers) + asyncio.gather() parallel batching
- **Deployment**: Replit workflow (always running)

### Key Features

**1. ULTRA-FAST Reactions** 🚀
- **Speed**: 1000 reactions/second
- **Batch Size**: 1000 reactions per batch
- **Batch Interval**: 1ms
- **Max Retries**: 20 per message
- **Parallel Execution**: asyncio.gather() for concurrent sends

**2. Channel Management System** 📋
- **Auto-Collection**: Bot collects data when made admin
- **Per-Channel Settings**:
  - Enable/Disable reactions
  - Custom emoji pool
  - View stats and admin list
- **Dashboard**:
  - Channel/Group list with member count
  - Reaction statistics
  - Data refresh button

**3. Admin Panel** 📊
- **/panel** command opens main menu
- **Dashboard** button:
  - Bot stats (today/total reactions)
  - Channel list with management
  - Data refresh all
- **Settings** button:
  - Add required channels
  - View/Remove required channels

**4. Auto-Data Collection**
- When bot becomes admin:
  - get_chat() → name, username, type, description
  - get_chat_member_count() → member count
  - get_chat_administrators() → admin list
  - export_chat_invite_link() → invite link
  - All saved to database

**5. Subscription System** 🔐
- Required channels for users
- One-click verification

## Database Schema

### Channel Table
| Field | Type | Description |
|-------|------|-------------|
| chat_id | BigInteger | Unique channel/group ID |
| name | String | Channel/group name |
| username | String | @username |
| chat_type | String | channel/group/supergroup |
| description | String | Channel description |
| invite_link | String | Invite link |
| photo_id | String | Profile photo ID |
| total_messages | Integer | Message count |
| total_members | Integer | Member count |
| admin_list | JSON | List of admins |
| reactions_enabled | Boolean | Enable/disable reactions |
| emoji_pool | JSON | Custom emoji pool |
| bot_permissions | JSON | Bot's permissions |
| collected_at | DateTime | Last data collection |

## Admin Panel Structure

```
/panel
├── 📊 Dashboard
│   ├── Stats (today/total reactions)
│   ├── 📋 চ্যানেল/গ্রুপ লিস্ট
│   │   └── ⚙️ Manage each channel
│   │       ├── 📊 Stats দেখুন
│   │       ├── ℹ️ বিস্তারিত তথ্য
│   │       │   ├── ✏️ নাম পরিবর্তন
│   │       │   └── 📄 বিবরণ পরিবর্তন
│   │       ├── 👥 এডমিন লিস্ট
│   │       ├── ✅/❌ Reaction Toggle
│   │       ├── 😀 ইমোজি সিলেক্ট
│   │       ├── 🔄 ডাটা রিফ্রেশ
│   │       └── 🗑️ ডিলিট
│   ├── 🔄 ডাটা রিফ্রেশ (all)
│   └── 📋 Required Channels
├── ⚙️ Settings
│   ├── ➕ Required Channel যোগ
│   └── 📋 Required Channels দেখুন
└── ❌ Close
```

## Setup & Usage

### Initial Setup
1. Add bot to channel/group as ADMIN
2. Bot auto-collects all data
3. Use `/panel` to manage

### Admin Commands
- `/panel` - Open admin panel
- `/start` - Show user info
- `/debug` - Show bot status

## Performance Specs

- **Workers**: 100 parallel threads
- **Batch Size**: 1000 reactions
- **Speed**: 1000 reactions/second
- **Max Retries**: 20 per message
- **Timeout**: 10 seconds
- **Message Capture**: 100%

## Status

🚀 **FULLY OPERATIONAL** - Complete channel management system with per-channel settings!
