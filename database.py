import os
from datetime import datetime
from sqlalchemy import create_engine, Column, Integer, String, DateTime, Boolean, BigInteger, JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from contextlib import contextmanager

Base = declarative_base()

class Admin(Base):
    __tablename__ = 'admins'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(BigInteger, unique=True, nullable=False)
    username = Column(String, nullable=True)
    added_date = Column(DateTime, default=datetime.utcnow)

class ReactionStat(Base):
    __tablename__ = 'reaction_stats'
    
    id = Column(Integer, primary_key=True)
    chat_id = Column(BigInteger, nullable=False)
    message_id = Column(BigInteger, nullable=False)
    reactions_sent = Column(JSON, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow)

class BotConfig(Base):
    __tablename__ = 'bot_config'
    
    key = Column(String, primary_key=True)
    value = Column(JSON, nullable=False)

class Channel(Base):
    __tablename__ = 'channels'
    
    id = Column(Integer, primary_key=True)
    chat_id = Column(BigInteger, unique=True, nullable=False)
    name = Column(String, nullable=True)
    username = Column(String, nullable=True)
    chat_type = Column(String, nullable=True)
    description = Column(String, nullable=True)
    invite_link = Column(String, nullable=True)
    photo_id = Column(String, nullable=True)
    total_messages = Column(Integer, default=0)
    total_members = Column(Integer, default=0)
    admin_list = Column(JSON, nullable=True)
    reactions_enabled = Column(Boolean, default=True)
    emoji_pool = Column(JSON, nullable=True)
    bot_permissions = Column(JSON, nullable=True)
    admin_added = Column(Boolean, default=False)
    collected_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class RequiredChannel(Base):
    __tablename__ = 'required_channels'
    
    id = Column(Integer, primary_key=True)
    chat_id = Column(BigInteger, unique=True, nullable=False)
    name = Column(String, nullable=True)
    username = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class UserSubscription(Base):
    __tablename__ = 'user_subscriptions'
    
    id = Column(Integer, primary_key=True)
    user_id = Column(BigInteger, nullable=False)
    username = Column(String, nullable=True)
    first_name = Column(String, nullable=True)
    last_name = Column(String, nullable=True)
    subscribed = Column(Boolean, default=False)
    first_start = Column(DateTime, default=datetime.utcnow)
    last_checked = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class FailedReaction(Base):
    __tablename__ = 'failed_reactions'
    
    id = Column(Integer, primary_key=True)
    chat_id = Column(BigInteger, nullable=False)
    message_id = Column(BigInteger, nullable=False)
    emoji = Column(String, nullable=False)
    reason = Column(String, nullable=False)
    retried = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

engine = create_engine(
    os.getenv('DATABASE_URL'),
    pool_size=20,
    max_overflow=30,
    pool_pre_ping=True,
    echo=False
)
SessionLocal = sessionmaker(bind=engine)

def init_db():
    """Initialize database tables"""
    Base.metadata.create_all(engine)

@contextmanager
def get_db():
    """Get database session"""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

def add_admin(user_id: int, username: str | None = None):
    """Add an admin user"""
    with get_db() as db:
        existing = db.query(Admin).filter(Admin.user_id == user_id).first()
        if not existing:
            admin = Admin(user_id=user_id, username=username)
            db.add(admin)
            return True
        return False

def is_admin(user_id: int) -> bool:
    """Check if user is admin"""
    with get_db() as db:
        return db.query(Admin).filter(Admin.user_id == user_id).first() is not None

def log_reaction(chat_id: int, message_id: int, reactions: list):
    """Log a reaction to stats"""
    with get_db() as db:
        stat = ReactionStat(
            chat_id=chat_id,
            message_id=message_id,
            reactions_sent=reactions
        )
        db.add(stat)

def update_channel_info(chat_id: int, name: str | None = None, username: str | None = None, 
                       total_members: int | None = None, admin_added: bool | None = None,
                       chat_type: str | None = None, description: str | None = None,
                       invite_link: str | None = None, photo_id: str | None = None,
                       admin_list: list | None = None, reactions_enabled: bool | None = None,
                       emoji_pool: list | None = None, bot_permissions: dict | None = None):
    """Update or create channel info with full details"""
    from config import DEFAULT_EMOJI_POOL
    with get_db() as db:
        channel = db.query(Channel).filter(Channel.chat_id == chat_id).first()
        if channel:
            if name is not None:
                channel.name = name
            if username is not None:
                channel.username = username
            if total_members is not None:
                channel.total_members = total_members
            if admin_added is not None:
                channel.admin_added = admin_added
            if chat_type is not None:
                channel.chat_type = chat_type
            if description is not None:
                channel.description = description
            if invite_link is not None:
                channel.invite_link = invite_link
            if photo_id is not None:
                channel.photo_id = photo_id
            if admin_list is not None:
                channel.admin_list = admin_list
            if reactions_enabled is not None:
                channel.reactions_enabled = reactions_enabled
            if emoji_pool is not None:
                channel.emoji_pool = emoji_pool
            if bot_permissions is not None:
                channel.bot_permissions = bot_permissions
            channel.collected_at = datetime.utcnow()
            channel.updated_at = datetime.utcnow()
        else:
            channel = Channel(
                chat_id=chat_id,
                name=name,
                username=username,
                chat_type=chat_type,
                description=description,
                invite_link=invite_link,
                photo_id=photo_id,
                total_members=total_members or 0,
                admin_list=admin_list,
                reactions_enabled=reactions_enabled if reactions_enabled is not None else True,
                emoji_pool=emoji_pool or DEFAULT_EMOJI_POOL,
                bot_permissions=bot_permissions,
                admin_added=admin_added or False,
                collected_at=datetime.utcnow()
            )
            db.add(channel)

def increment_channel_messages(chat_id: int):
    """Increment message count for a channel"""
    from sqlalchemy.exc import IntegrityError
    
    max_retries = 3
    for attempt in range(max_retries):
        try:
            with get_db() as db:
                channel = db.query(Channel).filter(Channel.chat_id == chat_id).first()
                if channel:
                    channel.total_messages += 1
                    channel.updated_at = datetime.utcnow()
                else:
                    channel = Channel(chat_id=chat_id, total_messages=1)
                    db.add(channel)
            return
        except IntegrityError:
            if attempt < max_retries - 1:
                import time
                time.sleep(0.01 * (attempt + 1))
            else:
                with get_db() as db:
                    channel = db.query(Channel).filter(Channel.chat_id == chat_id).first()
                    if channel:
                        channel.total_messages += 1
                        channel.updated_at = datetime.utcnow()

def get_config(key: str, default=None):
    """Get config value"""
    with get_db() as db:
        config = db.query(BotConfig).filter(BotConfig.key == key).first()
        return config.value if config else default

def set_config(key: str, value):
    """Set config value"""
    with get_db() as db:
        config = db.query(BotConfig).filter(BotConfig.key == key).first()
        if config:
            config.value = value
        else:
            config = BotConfig(key=key, value=value)
            db.add(config)

def get_all_channels():
    """Get all channels - returns list of dicts (NOT ORM objects)"""
    from config import DEFAULT_EMOJI_POOL
    with get_db() as db:
        channels = db.query(Channel).all()
        return [
            {
                'chat_id': ch.chat_id,
                'name': ch.name,
                'username': ch.username,
                'chat_type': ch.chat_type,
                'description': ch.description,
                'invite_link': ch.invite_link,
                'photo_id': ch.photo_id,
                'total_messages': ch.total_messages,
                'total_members': ch.total_members,
                'admin_list': ch.admin_list,
                'reactions_enabled': ch.reactions_enabled,
                'emoji_pool': ch.emoji_pool or DEFAULT_EMOJI_POOL,
                'bot_permissions': ch.bot_permissions,
                'admin_added': ch.admin_added,
                'collected_at': ch.collected_at,
                'created_at': ch.created_at,
                'updated_at': ch.updated_at
            }
            for ch in channels
        ]

def get_channel_by_id(chat_id: int):
    """Get a single channel by chat_id"""
    import json
    from config import DEFAULT_EMOJI_POOL
    with get_db() as db:
        ch = db.query(Channel).filter(Channel.chat_id == chat_id).first()
        if ch:
            emoji_pool = DEFAULT_EMOJI_POOL
            if ch.emoji_pool:
                if isinstance(ch.emoji_pool, str):
                    try:
                        emoji_pool = json.loads(ch.emoji_pool)
                    except:
                        emoji_pool = DEFAULT_EMOJI_POOL
                elif isinstance(ch.emoji_pool, list):
                    emoji_pool = ch.emoji_pool
            
            return {
                'chat_id': ch.chat_id,
                'name': ch.name,
                'username': ch.username,
                'chat_type': ch.chat_type,
                'description': ch.description,
                'invite_link': ch.invite_link,
                'photo_id': ch.photo_id,
                'total_messages': ch.total_messages,
                'total_members': ch.total_members,
                'admin_list': ch.admin_list,
                'reactions_enabled': ch.reactions_enabled,
                'emoji_pool': emoji_pool,
                'bot_permissions': ch.bot_permissions,
                'admin_added': ch.admin_added,
                'collected_at': ch.collected_at,
                'created_at': ch.created_at,
                'updated_at': ch.updated_at
            }
        return None

def set_channel_reactions_enabled(chat_id: int, enabled: bool):
    """Toggle reactions for a channel"""
    with get_db() as db:
        channel = db.query(Channel).filter(Channel.chat_id == chat_id).first()
        if channel:
            channel.reactions_enabled = enabled
            channel.updated_at = datetime.utcnow()
            return True
        return False

def set_channel_emoji_pool(chat_id: int, emoji_pool: list):
    """Set custom emoji pool for a channel"""
    import json
    with get_db() as db:
        channel = db.query(Channel).filter(Channel.chat_id == chat_id).first()
        if channel:
            channel.emoji_pool = json.dumps(emoji_pool) if isinstance(emoji_pool, list) else emoji_pool
            channel.updated_at = datetime.utcnow()
            db.commit()
            return True
        return False

def get_channel_reaction_stats(chat_id: int):
    """Get reaction stats for a specific channel"""
    with get_db() as db:
        today = datetime.utcnow().date()
        total = db.query(ReactionStat).filter(ReactionStat.chat_id == chat_id).count()
        today_count = db.query(ReactionStat).filter(
            ReactionStat.chat_id == chat_id,
            ReactionStat.timestamp >= today
        ).count()
        return {'total': total, 'today': today_count}

def delete_channel(chat_id: int):
    """Delete a channel from database"""
    with get_db() as db:
        channel = db.query(Channel).filter(Channel.chat_id == chat_id).first()
        if channel:
            db.delete(channel)
            return True
        return False

def get_total_reactions_today():
    """Get total reactions sent today"""
    with get_db() as db:
        today = datetime.utcnow().date()
        return db.query(ReactionStat).filter(
            ReactionStat.timestamp >= today
        ).count()

def get_total_reactions():
    """Get total reactions sent all time"""
    with get_db() as db:
        return db.query(ReactionStat).count()

# Required Channels Management
def add_required_channel(chat_id: int, name: str | None = None, username: str | None = None):
    """Add a required channel"""
    from typing import Optional
    with get_db() as db:
        existing = db.query(RequiredChannel).filter(RequiredChannel.chat_id == chat_id).first()
        if not existing:
            req_channel = RequiredChannel(chat_id=chat_id, name=name, username=username)
            db.add(req_channel)
            return True
        return False

def remove_required_channel(chat_id: int):
    """Remove a required channel"""
    with get_db() as db:
        channel = db.query(RequiredChannel).filter(RequiredChannel.chat_id == chat_id).first()
        if channel:
            db.delete(channel)
            return True
        return False

def get_all_required_channels():
    """Get all required channels - returns list of dicts (NOT ORM objects)"""
    with get_db() as db:
        channels = db.query(RequiredChannel).all()
        return [
            {
                'chat_id': ch.chat_id,
                'name': ch.name,
                'username': ch.username,
                'id': ch.id
            }
            for ch in channels
        ]

# User Subscription Management
def track_user(user_id: int, username = None, first_name = None, last_name = None):
    """Track or update user"""
    with get_db() as db:
        user = db.query(UserSubscription).filter(UserSubscription.user_id == user_id).first()
        if user:
            if username:
                user.username = username
            if first_name:
                user.first_name = first_name
            if last_name:
                user.last_name = last_name
            user.last_checked = datetime.utcnow()
        else:
            user = UserSubscription(
                user_id=user_id,
                username=username,
                first_name=first_name,
                last_name=last_name
            )
            db.add(user)

def set_user_subscription_status(user_id: int, subscribed: bool):
    """Set user subscription status"""
    with get_db() as db:
        user = db.query(UserSubscription).filter(UserSubscription.user_id == user_id).first()
        if user:
            user.subscribed = subscribed
            user.last_checked = datetime.utcnow()

def is_user_subscribed(user_id: int) -> bool:
    """Check if user is subscribed"""
    with get_db() as db:
        user = db.query(UserSubscription).filter(UserSubscription.user_id == user_id).first()
        return user.subscribed if user else False

def log_failed_reaction(chat_id: int, message_id: int, emoji: str, reason: str):
    """Log a failed reaction for later retry or manual review"""
    with get_db() as db:
        failed = FailedReaction(
            chat_id=chat_id,
            message_id=message_id,
            emoji=emoji,
            reason=reason
        )
        db.add(failed)

def get_failed_reactions(limit: int = 100):
    """Get failed reactions that haven't been retried"""
    with get_db() as db:
        failed = db.query(FailedReaction).filter(FailedReaction.retried == False).limit(limit).all()
        return [
            {
                'id': f.id,
                'chat_id': f.chat_id,
                'message_id': f.message_id,
                'emoji': f.emoji,
                'reason': f.reason,
                'created_at': f.created_at
            }
            for f in failed
        ]

def mark_failed_reaction_retried(reaction_id: int):
    """Mark a failed reaction as retried"""
    with get_db() as db:
        failed = db.query(FailedReaction).filter(FailedReaction.id == reaction_id).first()
        if failed:
            failed.retried = True
