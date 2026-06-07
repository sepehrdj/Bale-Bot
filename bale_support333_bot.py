"""
ربات پشتیبانی بله - نسخه کامل
نصب: pip install python-bale-bot
اجرا: python bale_support_bot.py
"""

import sqlite3
import json
from datetime import datetime

from bale import Bot, Message, CallbackQuery
from bale import MenuKeyboardMarkup, MenuKeyboardButton
from bale import InlineKeyboardMarkup, InlineKeyboardButton

# ══════════════════════════════════════════════════════
#  تنظیمات
# ══════════════════════════════════════════════════════
TOKEN       = "1933254574:qZGd7qry3PPAhtomND3OeuPf_QZMLNNoUYg"
SUPER_OWNER = 434696164
OWNER_ID    = 246091390

CHANNELS = {
    "loa":      "@req_LOA1",
    "estefa":   "@req_estefa",
    "shekayat": "@shekayat_sherif",
    "porsesh":  "@porsesh_sherif",
}

SECTION_NAMES = {
    "loa":      "📋 L.O.A",
    "estefa":   "🚪 استعفا",
    "shekayat": "📣 شکایت/پیشنهاد",
    "porsesh":  "❓ پرسش",
}

ALL_SECTIONS = ["loa", "estefa", "shekayat", "porsesh"]

PERM_SECTION_BTNS = {
    "loa":      "🔎 بررسی L.O.A",
    "estefa":   "🔎 بررسی استعفا",
    "shekayat": "🔎 بررسی شکایت",
    "porsesh":  "🔎 بررسی پرسش",
}

client = Bot(token=TOKEN)
user_states: dict = {}

# ══════════════════════════════════════════════════════
#  پایگاه داده
# ══════════════════════════════════════════════════════
def db():
    c = sqlite3.connect("tickets.db")
    c.row_factory = sqlite3.Row
    return c

def init_db():
    con = db()
    con.executescript("""
        CREATE TABLE IF NOT EXISTS tickets (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id      INTEGER,
            username     TEXT,
            full_name    TEXT,
            type         TEXT,
            data         TEXT,
            status       TEXT DEFAULT 'open',
            group_msg_id INTEGER,
            note         TEXT DEFAULT NULL,
            created_at   TEXT DEFAULT (datetime('now','localtime'))
        );
        CREATE TABLE IF NOT EXISTS ticket_messages (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            ticket_id   INTEGER,
            sender_id   INTEGER,
            sender_name TEXT,
            is_admin    INTEGER DEFAULT 0,
            message     TEXT,
            created_at  TEXT DEFAULT (datetime('now','localtime'))
        );
        CREATE TABLE IF NOT EXISTS admins (
            user_id     INTEGER PRIMARY KEY,
            username    TEXT,
            full_name   TEXT,
            permissions TEXT DEFAULT '["loa","estefa","shekayat","porsesh"]',
            added_at    TEXT DEFAULT (datetime('now','localtime'))
        );
        CREATE TABLE IF NOT EXISTS banned_users (
            user_id   INTEGER PRIMARY KEY,
            banned_at TEXT DEFAULT (datetime('now','localtime'))
        );
        CREATE TABLE IF NOT EXISTS user_notes (
            user_id    INTEGER PRIMARY KEY,
            note       TEXT,
            updated_at TEXT DEFAULT (datetime('now','localtime'))
        );
        CREATE TABLE IF NOT EXISTS ticket_restrictions (
            user_id          INTEGER PRIMARY KEY,
            blocked_all      INTEGER DEFAULT 0,
            blocked_sections TEXT DEFAULT '[]'
        );
    """)
    # اضافه کردن ستون note به tickets اگر وجود نداشت
    try:
        con.execute("ALTER TABLE tickets ADD COLUMN note TEXT DEFAULT NULL")
        con.commit()
    except:
        pass
    con.commit()
    con.close()

# ══════════════════════════════════════════════════════
#  توابع کمکی
# ══════════════════════════════════════════════════════
def is_super_owner(uid): return int(uid) == SUPER_OWNER
def is_owner(uid): return int(uid) == OWNER_ID or is_super_owner(uid)

def is_admin(uid):
    if is_owner(uid): return True
    con = db()
    r = con.execute("SELECT 1 FROM admins WHERE user_id=?", (int(uid),)).fetchone()
    con.close()
    return r is not None

def is_banned(uid):
    if is_admin(uid): return False
    con = db()
    r = con.execute("SELECT 1 FROM banned_users WHERE user_id=?", (int(uid),)).fetchone()
    con.close()
    return r is not None

def get_perms(uid):
    if is_owner(uid): return ALL_SECTIONS[:]
    con = db()
    r = con.execute("SELECT permissions FROM admins WHERE user_id=?", (int(uid),)).fetchone()
    con.close()
    return json.loads(r["permissions"]) if r else []

def has_perm(uid, sec): return sec in get_perms(uid)

# ── محدودیت تیکت کاربر ──────────────────────────────
def get_restriction(uid):
    con = db()
    r = con.execute("SELECT * FROM ticket_restrictions WHERE user_id=?", (int(uid),)).fetchone()
    con.close()
    return r

def is_ticket_blocked(uid, section=None):
    """بررسی اینکه کاربر می‌تواند تیکت بدهد یا نه"""
    if is_admin(uid): return False
    r = get_restriction(uid)
    if not r: return False
    if r["blocked_all"]: return True
    if section:
        blocked = json.loads(r["blocked_sections"])
        return section in blocked
    return False

def set_restriction(uid, blocked_all=False, blocked_sections=None):
    if blocked_sections is None: blocked_sections = []
    con = db()
    con.execute(
        "INSERT OR REPLACE INTO ticket_restrictions(user_id,blocked_all,blocked_sections) VALUES(?,?,?)",
        (int(uid), int(blocked_all), json.dumps(blocked_sections))
    )
    con.commit(); con.close()

def remove_restriction(uid):
    con = db()
    con.execute("DELETE FROM ticket_restrictions WHERE user_id=?", (int(uid),))
    con.commit(); con.close()

def get_blocked_sections(uid):
    r = get_restriction(uid)
    if not r: return []
    return json.loads(r["blocked_sections"])

# ── یادداشت ─────────────────────────────────────────
def get_user_note(uid):
    con = db()
    r = con.execute("SELECT note FROM user_notes WHERE user_id=?", (int(uid),)).fetchone()
    con.close()
    return r["note"] if r else None

def set_user_note(uid, note):
    con = db()
    con.execute(
        "INSERT OR REPLACE INTO user_notes(user_id,note,updated_at) VALUES(?,?,datetime('now','localtime'))",
        (int(uid), note)
    )
    con.commit(); con.close()

def delete_user_note(uid):
    con = db()
    con.execute("DELETE FROM user_notes WHERE user_id=?", (int(uid),))
    con.commit(); con.close()

def get_ticket_note(tid):
    con = db()
    r = con.execute("SELECT note FROM tickets WHERE id=?", (int(tid),)).fetchone()
    con.close()
    return r["note"] if r else None

def set_ticket_note(tid, note):
    con = db()
    con.execute("UPDATE tickets SET note=? WHERE id=?", (note, int(tid)))
    con.commit(); con.close()

def delete_ticket_note(tid):
    con = db()
    con.execute("UPDATE tickets SET note=NULL WHERE id=?", (int(tid),))
    con.commit(); con.close()

# ── کاربر ────────────────────────────────────────────
def find_user_by_identifier(identifier: str):
    identifier = identifier.strip().lstrip("@")
    con = db()
    if identifier.lstrip("-").isdigit():
        uid = int(identifier)
        r = con.execute("SELECT user_id,username,full_name FROM admins WHERE user_id=?", (uid,)).fetchone()
        if r: con.close(); return dict(r)
        r = con.execute("SELECT user_id,username,full_name FROM tickets WHERE user_id=? LIMIT 1", (uid,)).fetchone()
        if r: con.close(); return dict(r)
        con.close()
        return {"user_id": uid, "username": None, "full_name": str(uid)}
    else:
        r = con.execute("SELECT user_id,username,full_name FROM admins WHERE username=?", (identifier,)).fetchone()
        if r: con.close(); return dict(r)
        r = con.execute("SELECT user_id,username,full_name FROM tickets WHERE username=? LIMIT 1", (identifier,)).fetchone()
        if r: con.close(); return dict(r)
        con.close()
        return None

def format_user(uid, username=None, full_name=None):
    name = full_name or str(uid)
    uname = f" - @{username}" if username else ""
    return f"{name} ({uid}{uname})"

# ── تیکت ─────────────────────────────────────────────
def create_ticket(uid, uname, fname, ttype, data_dict):
    con = db(); cur = con.cursor()
    cur.execute(
        "INSERT INTO tickets(user_id,username,full_name,type,data) VALUES(?,?,?,?,?)",
        (uid, uname, fname, ttype, json.dumps(data_dict, ensure_ascii=False))
    )
    tid = cur.lastrowid; con.commit(); con.close(); return tid

def get_ticket(tid):
    con = db(); r = con.execute("SELECT * FROM tickets WHERE id=?", (int(tid),)).fetchone(); con.close(); return r

def get_user_tickets(uid):
    con = db(); rows = con.execute("SELECT * FROM tickets WHERE user_id=? ORDER BY id DESC", (int(uid),)).fetchall(); con.close(); return rows

def get_tickets_by_identifier(identifier: str):
    identifier = identifier.strip().lstrip("@")
    con = db()
    if identifier.lstrip("-").isdigit():
        rows = con.execute("SELECT * FROM tickets WHERE user_id=? ORDER BY id DESC", (int(identifier),)).fetchall()
    else:
        rows = con.execute("SELECT * FROM tickets WHERE username=? ORDER BY id DESC", (identifier,)).fetchall()
    con.close(); return rows

def add_msg(tid, sid, sname, is_adm, text):
    con = db()
    con.execute("INSERT INTO ticket_messages(ticket_id,sender_id,sender_name,is_admin,message) VALUES(?,?,?,?,?)",
                (int(tid), int(sid), sname, int(is_adm), text))
    con.commit(); con.close()

def get_msgs(tid):
    con = db(); rows = con.execute("SELECT * FROM ticket_messages WHERE ticket_id=? ORDER BY id", (int(tid),)).fetchall(); con.close(); return rows

def close_ticket(tid):
    con = db(); con.execute("UPDATE tickets SET status='closed' WHERE id=?", (int(tid),)); con.commit(); con.close()

def open_ticket(tid):
    con = db(); con.execute("UPDATE tickets SET status='open' WHERE id=?", (int(tid),)); con.commit(); con.close()

def set_gmid(tid, mid):
    con = db(); con.execute("UPDATE tickets SET group_msg_id=? WHERE id=?", (mid, int(tid))); con.commit(); con.close()

def calc_days(s, f):
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
        try: return str((datetime.strptime(f.strip(), fmt) - datetime.strptime(s.strip(), fmt)).days)
        except: pass
    return "فرمت نامعتبر"

def get_admin_info(uid):
    con = db(); r = con.execute("SELECT * FROM admins WHERE user_id=?", (int(uid),)).fetchone(); con.close(); return r

def set_admin_perms(uid, perms: list):
    con = db(); con.execute("UPDATE admins SET permissions=? WHERE user_id=?", (json.dumps(perms), int(uid))); con.commit(); con.close()

def get_admins_with_perm(section: str):
    con = db(); rows = con.execute("SELECT * FROM admins").fetchall(); con.close()
    return [a for a in rows if section in json.loads(a["permissions"])]

# ══════════════════════════════════════════════════════
#  State
# ══════════════════════════════════════════════════════
def st(uid): return user_states.get(int(uid), {})
def set_st(uid, step, data=None, back=None): user_states[int(uid)] = {"step": step, "data": data or {}, "back": back}
def clr(uid): user_states.pop(int(uid), None)

# ══════════════════════════════════════════════════════
#  کیبوردها
# ══════════════════════════════════════════════════════
def main_kb(uid):
    kb = MenuKeyboardMarkup()
    kb.add(MenuKeyboardButton("📋 L.O.A"))
    kb.add(MenuKeyboardButton("🚪 استعفا"))
    kb.add(MenuKeyboardButton("📣 شکایت و پیشنهاد"))
    kb.add(MenuKeyboardButton("❓ پرسش"))
    kb.add(MenuKeyboardButton("🎫 تیکت‌های من"))
    if is_admin(uid):
        kb.add(MenuKeyboardButton("⚙️ مدیریت"))
    return kb

def cancel_back_kb(has_back=True):
    kb = MenuKeyboardMarkup()
    if has_back:
        kb.add(MenuKeyboardButton("🔙 برگشت"))
    kb.add(MenuKeyboardButton("🏠 منوی اصلی"))
    return kb

def admin_kb(uid):
    kb = MenuKeyboardMarkup()
    kb.add(MenuKeyboardButton("🔍 جستجوی تیکت"))
    if is_owner(uid):
        kb.add(MenuKeyboardButton("🚫 بن کاربر"))
        kb.add(MenuKeyboardButton("✅ رفع بن"))
        kb.add(MenuKeyboardButton("🚧 محدودیت تیکت"))
    kb.add(MenuKeyboardButton("📌 یادداشت"))
    kb.add(MenuKeyboardButton("👥 لیست ادمین‌ها"))
    if is_owner(uid):
        kb.add(MenuKeyboardButton("👑 مدیریت ادمین‌ها"))
    kb.add(MenuKeyboardButton("🏠 منوی اصلی"))
    return kb

def owner_manage_kb():
    kb = MenuKeyboardMarkup()
    kb.add(MenuKeyboardButton("➕ افزودن ادمین"))
    kb.add(MenuKeyboardButton("➖ حذف ادمین"))
    kb.add(MenuKeyboardButton("🔑 مدیریت دسترسی‌ها"))
    kb.add(MenuKeyboardButton("🔙 برگشت"))
    kb.add(MenuKeyboardButton("🏠 منوی اصلی"))
    return kb

def perm_search_kb():
    kb = MenuKeyboardMarkup()
    kb.add(MenuKeyboardButton("👤 جستجو با کاربر"))
    kb.add(MenuKeyboardButton("🔍 جستجو با دسترسی"))
    kb.add(MenuKeyboardButton("🔙 برگشت"))
    kb.add(MenuKeyboardButton("🏠 منوی اصلی"))
    return kb

def sections_search_kb():
    kb = MenuKeyboardMarkup()
    for s in ALL_SECTIONS:
        kb.add(MenuKeyboardButton(PERM_SECTION_BTNS[s]))
    kb.add(MenuKeyboardButton("🔙 برگشت"))
    kb.add(MenuKeyboardButton("🏠 منوی اصلی"))
    return kb

def note_menu_kb():
    kb = MenuKeyboardMarkup()
    kb.add(MenuKeyboardButton("📝 یادداشت برای کاربر"))
    kb.add(MenuKeyboardButton("🎫 یادداشت برای تیکت"))
    kb.add(MenuKeyboardButton("🗑️ حذف یادداشت کاربر"))
    kb.add(MenuKeyboardButton("🗑️ حذف یادداشت تیکت"))
    kb.add(MenuKeyboardButton("🔙 برگشت"))
    kb.add(MenuKeyboardButton("🏠 منوی اصلی"))
    return kb

def restriction_kb():
    kb = MenuKeyboardMarkup()
    kb.add(MenuKeyboardButton("🚫 بلاک کامل تیکت"))
    kb.add(MenuKeyboardButton("🔒 بلاک بخش خاص"))
    kb.add(MenuKeyboardButton("✅ رفع محدودیت"))
    kb.add(MenuKeyboardButton("🔙 برگشت"))
    kb.add(MenuKeyboardButton("🏠 منوی اصلی"))
    return kb

def restrict_sections_kb(uid_target, current_blocked):
    """InlineKeyboard برای toggle بلاک بخش‌ها"""
    kb = InlineKeyboardMarkup()
    for i, s in enumerate(ALL_SECTIONS, 1):
        blocked = s in current_blocked
        icon = "🔒" if blocked else "🔓"
        kb.add(InlineKeyboardButton(
            f"{icon} {SECTION_NAMES[s]}",
            callback_data=f"toggle_restrict:{uid_target}:{s}"
        ), row=i)
    return kb

def perm_toggle_kb(target_uid, current_perms: list):
    kb = InlineKeyboardMarkup()
    for i, s in enumerate(ALL_SECTIONS, 1):
        has = s in current_perms
        icon = "✅" if has else "❌"
        kb.add(InlineKeyboardButton(
            f"{icon} {SECTION_NAMES[s]}",
            callback_data=f"toggle_perm:{target_uid}:{s}"
        ), row=i)
    return kb

def ticket_inline_kb(tid, status, uid):
    kb = InlineKeyboardMarkup()
    if status == "open":
        kb.add(InlineKeyboardButton("✍️ ارسال پیام", callback_data=f"sendmsg:{tid}"), row=1)
        if is_admin(uid):
            kb.add(InlineKeyboardButton("🔒 بستن تیکت", callback_data=f"close:{tid}"), row=2)
    else:
        # فقط اونر و سوپر اونر می‌توانند تیکت بسته را باز کنند
        if is_owner(uid):
            kb.add(InlineKeyboardButton("🔓 باز کردن تیکت", callback_data=f"reopen:{tid}"), row=1)
    return kb

def reply_ticket_inline_kb(tid):
    kb = InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton("💬 پاسخ به تیکت", callback_data=f"reply_ticket:{tid}"), row=1)
    return kb

# ══════════════════════════════════════════════════════
#  منوی اصلی
# ══════════════════════════════════════════════════════
async def show_main(msg: Message, text="🏠 منوی اصلی\nگزینه‌ای را انتخاب کنید:"):
    uid = msg.author.id
    clr(uid)
    await msg.reply(text, components=main_kb(uid))

# ══════════════════════════════════════════════════════
#  on_ready
# ══════════════════════════════════════════════════════
@client.event
async def on_ready():
    init_db()
    print(f"✅ ربات {client.user} آماده است!")

# ══════════════════════════════════════════════════════
#  on_message - فقط پیوی
# ══════════════════════════════════════════════════════
@client.event
async def on_message(message: Message):
    if message.chat.type != "private":
        return

    uid  = message.author.id
    text = (message.content or "").strip()

    # بررسی بن
    if is_banned(uid):
        await message.reply("⛔ شما مسدود شده‌اید.\nبرای رفع مسدودیت با پشتیبانی ربات تماس بگیرید.")
        return

    # /start
    if text.startswith("/start"):
        parts = text.split(maxsplit=1)
        if len(parts) > 1 and parts[1].startswith("ticket_"):
            try:
                tid = int(parts[1].split("_")[1])
                await show_ticket(message, uid, tid)
            except: pass
            return
        await show_main(message, f"👋 سلام {message.author.first_name} عزیز!\nبه ربات پشتیبانی خوش آمدید.")
        return

    # ── دکمه‌های ثابت ──────────────────────────────────────────────
    if text == "🏠 منوی اصلی":
        await show_main(message); return

    if text == "🔙 برگشت":
        s = st(uid)
        await handle_back(message, uid, s.get("back"))
        return

    # ── منوی اصلی ──────────────────────────────────────────────────
    if text == "📋 L.O.A":
        if is_ticket_blocked(uid, "loa"):
            await message.reply("⛔ شما مجاز به ارسال تیکت در این بخش نیستید."); return
        set_st(uid, "loa_name", {}, back="main")
        await message.reply("📋 درخواست L.O.A\n\nلطفاً *نام IC* خود را وارد کنید:", components=cancel_back_kb())
        return

    if text == "🚪 استعفا":
        if is_ticket_blocked(uid, "estefa"):
            await message.reply("⛔ شما مجاز به ارسال تیکت در این بخش نیستید."); return
        set_st(uid, "est_ic", {}, back="main")
        await message.reply("🚪 درخواست استعفا\n\n*IC Name:*", components=cancel_back_kb())
        return

    if text == "📣 شکایت و پیشنهاد":
        if is_ticket_blocked(uid, "shekayat"):
            await message.reply("⛔ شما مجاز به ارسال تیکت در این بخش نیستید."); return
        set_st(uid, "shekayat_msg", {}, back="main")
        await message.reply("📣 شکایت و پیشنهاد\n\nپیام خود را در یک پیام خلاصه و جامع بفرستید:", components=cancel_back_kb())
        return

    if text == "❓ پرسش":
        if is_ticket_blocked(uid, "porsesh"):
            await message.reply("⛔ شما مجاز به ارسال تیکت در این بخش نیستید."); return
        set_st(uid, "porsesh_msg", {}, back="main")
        await message.reply("❓ پرسش\n\nسوال خود را در یک پیام بفرستید:", components=cancel_back_kb())
        return

    if text == "🎫 تیکت‌های من":
        await handle_my_tickets(message, uid); return

    if text == "⚙️ مدیریت":
        if not is_admin(uid): await show_main(message); return
        await message.reply("⚙️ پنل مدیریت:", components=admin_kb(uid)); return

    # ── دکمه‌های مدیریت ────────────────────────────────────────────
    if text == "🔍 جستجوی تیکت":
        if not is_admin(uid): return
        set_st(uid, "search_ticket", {}, back="admin")
        await message.reply(
            "🔍 وارد کنید:\n• شماره تیکت (مثال: 5 یا #5)\n• آیدی کاربر (مثال: 123456789)\n• یوزرنیم (مثال: @username)",
            components=cancel_back_kb()); return

    if text == "🚫 بن کاربر":
        if not is_owner(uid): return
        set_st(uid, "ban_id", {}, back="admin")
        await message.reply("🚫 آیدی عددی یا @یوزرنیم کاربر:", components=cancel_back_kb()); return

    if text == "✅ رفع بن":
        if not is_owner(uid): return
        set_st(uid, "unban_id", {}, back="admin")
        await message.reply("✅ آیدی عددی یا @یوزرنیم کاربر:", components=cancel_back_kb()); return

    if text == "🚧 محدودیت تیکت":
        if not is_owner(uid): return
        set_st(uid, "restrict_menu", {}, back="admin")
        await message.reply("🚧 مدیریت محدودیت تیکت:", components=restriction_kb()); return

    if text == "📌 یادداشت":
        if not is_admin(uid): return
        set_st(uid, "note_menu", {}, back="admin")
        await message.reply("📌 مدیریت یادداشت:", components=note_menu_kb()); return

    if text == "👥 لیست ادمین‌ها":
        if not is_admin(uid): return
        await show_admin_list(message); return

    if text == "👑 مدیریت ادمین‌ها":
        if not is_owner(uid): return
        set_st(uid, "owner_menu", {}, back="admin")
        await message.reply("👑 مدیریت ادمین‌ها:", components=owner_manage_kb()); return

    if text == "➕ افزودن ادمین":
        if not is_owner(uid): return
        set_st(uid, "add_admin", {}, back="owner_menu")
        await message.reply("➕ آیدی یا @یوزرنیم ادمین جدید:", components=cancel_back_kb()); return

    if text == "➖ حذف ادمین":
        if not is_owner(uid): return
        set_st(uid, "remove_admin", {}, back="owner_menu")
        await message.reply("➖ آیدی یا @یوزرنیم ادمین:", components=cancel_back_kb()); return

    if text == "🔑 مدیریت دسترسی‌ها":
        if not is_owner(uid): return
        set_st(uid, "perm_search_menu", {}, back="owner_menu")
        await message.reply("🔑 مدیریت دسترسی‌ها:", components=perm_search_kb()); return

    if text == "👤 جستجو با کاربر":
        if not is_owner(uid): return
        set_st(uid, "perm_by_user", {}, back="perm_search_menu")
        await message.reply("👤 آیدی یا @یوزرنیم:", components=cancel_back_kb()); return

    if text == "🔍 جستجو با دسترسی":
        if not is_owner(uid): return
        set_st(uid, "perm_by_section", {}, back="perm_search_menu")
        await message.reply("🔍 کدام بخش را جستجو می‌کنید؟", components=sections_search_kb()); return

    # ── یادداشت ────────────────────────────────────────────────────
    if text == "📝 یادداشت برای کاربر":
        if not is_admin(uid): return
        set_st(uid, "note_user_id", {}, back="note_menu")
        await message.reply("📝 آیدی یا @یوزرنیم کاربر:", components=cancel_back_kb()); return

    if text == "🎫 یادداشت برای تیکت":
        if not is_admin(uid): return
        set_st(uid, "note_ticket_id", {}, back="note_menu")
        await message.reply("🎫 شماره تیکت:", components=cancel_back_kb()); return

    if text == "🗑️ حذف یادداشت کاربر":
        if not is_admin(uid): return
        set_st(uid, "del_note_user_id", {}, back="note_menu")
        await message.reply("🗑️ آیدی یا @یوزرنیم کاربر برای حذف یادداشت:", components=cancel_back_kb()); return

    if text == "🗑️ حذف یادداشت تیکت":
        if not is_admin(uid): return
        set_st(uid, "del_note_ticket_id", {}, back="note_menu")
        await message.reply("🗑️ شماره تیکت برای حذف یادداشت:", components=cancel_back_kb()); return

    # ── محدودیت تیکت ───────────────────────────────────────────────
    if text == "🚫 بلاک کامل تیکت":
        if not is_owner(uid): return
        set_st(uid, "restrict_all_id", {}, back="restrict_menu")
        await message.reply("🚫 آیدی یا @یوزرنیم کاربر (تمام تیکت‌ها مسدود می‌شود):", components=cancel_back_kb()); return

    if text == "🔒 بلاک بخش خاص":
        if not is_owner(uid): return
        set_st(uid, "restrict_section_id", {}, back="restrict_menu")
        await message.reply("🔒 آیدی یا @یوزرنیم کاربر:", components=cancel_back_kb()); return

    if text == "✅ رفع محدودیت":
        if not is_owner(uid): return
        set_st(uid, "unrestrict_id", {}, back="restrict_menu")
        await message.reply("✅ آیدی یا @یوزرنیم کاربر:", components=cancel_back_kb()); return

    # ── جستجو با دسترسی - انتخاب بخش ──────────────────────────────
    for skey, sname in PERM_SECTION_BTNS.items():
        if text == sname:
            s = st(uid)
            if s.get("step") == "perm_by_section" and is_owner(uid):
                await show_users_with_perm(message, uid, skey)
                return

    # ══════════════════════════════════════════════════════
    #  State Machine
    # ══════════════════════════════════════════════════════
    s = st(uid); step = s.get("step", ""); data = s.get("data", {})

    # ── LOA ──────────────────────────────────────────────
    if step == "loa_name":
        data["ic_name"] = text; set_st(uid, "loa_rank", data, back="loa_name")
        await message.reply("🎖️ Rank:", components=cancel_back_kb())

    elif step == "loa_rank":
        data["rank"] = text; set_st(uid, "loa_time", data, back="loa_rank")
        await message.reply("⏳ مدت L.O.A (مثلاً ۷ روز):", components=cancel_back_kb())

    elif step == "loa_time":
        data["loa_time"] = text; set_st(uid, "loa_reason", data, back="loa_time")
        await message.reply("📝 دلیل L.O.A:", components=cancel_back_kb())

    elif step == "loa_reason":
        data["reason"] = text; set_st(uid, "loa_start", data, back="loa_reason")
        await message.reply("📅 تاریخ شروع (مثال: 2024-04-01):", components=cancel_back_kb())

    elif step == "loa_start":
        data["start_date"] = text; set_st(uid, "loa_finish", data, back="loa_start")
        await message.reply("📅 تاریخ پایان:", components=cancel_back_kb())

    elif step == "loa_finish":
        data["finish_date"] = text
        days = calc_days(data["start_date"], data["finish_date"])
        uname = message.author.username or ""; fname = message.author.first_name or str(uid)
        tid = create_ticket(uid, uname, fname, "loa", data)
        note = get_user_note(uid)
        user_str = format_user(uid, uname, fname)
        msg_text = (
            f"📋 درخواست L.O.A\n🎫 تیکت #{tid}\n\n"
            f"👤 Name IC: {data['ic_name']}\n"
            f"🎖️ Rank: {data['rank']}\n"
            f"⏳ L.O.A Time: {data['loa_time']}\n"
            f"📝 Reason: {data['reason']}\n"
            f"📅 Start: {data['start_date']}\n"
            f"📅 Finish: {data['finish_date']}\n"
            f"🔢 Total: {days} روز\n\n"
            f"👤 فرستنده: {user_str}"
        )
        if note: msg_text += f"\n\n📌 یادداشت کاربر: {note}"
        try:
            sent = await client.send_message(CHANNELS["loa"], msg_text, components=reply_ticket_inline_kb(tid))
            if sent: set_gmid(tid, sent.message_id)
        except Exception as e: print(f"خطا LOA گروه: {e}")
        clr(uid)
        await message.reply(f"✅ درخواست L.O.A ثبت شد!\n🎫 شماره تیکت: #{tid}", components=main_kb(uid))

    # ── استعفا ───────────────────────────────────────────
    elif step == "est_ic":
        data["ic_name"] = text; set_st(uid, "est_ooc", data, back="est_ic")
        await message.reply("👤 OOC Name:", components=cancel_back_kb())

    elif step == "est_ooc":
        data["ooc_name"] = text; set_st(uid, "est_action", data, back="est_ooc")
        await message.reply("⚡ Action (Fire / Transfer):", components=cancel_back_kb())

    elif step == "est_action":
        data["action"] = text; set_st(uid, "est_rank", data, back="est_action")
        await message.reply("🎖️ Rank:", components=cancel_back_kb())

    elif step == "est_rank":
        data["rank"] = text; set_st(uid, "est_reason", data, back="est_rank")
        await message.reply("📝 دلیل استعفا:", components=cancel_back_kb())

    elif step == "est_reason":
        data["reason"] = text
        uname = message.author.username or ""; fname = message.author.first_name or str(uid)
        tid = create_ticket(uid, uname, fname, "estefa", data)
        note = get_user_note(uid)
        user_str = format_user(uid, uname, fname)
        msg_text = (
            f"🚪 درخواست استعفا\n🎫 تیکت #{tid}\n\n"
            f"👤 IC Name: {data['ic_name']}\n"
            f"👤 OOC Name: {data['ooc_name']}\n"
            f"⚡ Action: {data['action']}\n"
            f"🎖️ Rank: {data['rank']}\n"
            f"📝 Reason: {data['reason']}\n\n"
            f"👤 فرستنده: {user_str}"
        )
        if note: msg_text += f"\n\n📌 یادداشت کاربر: {note}"
        try:
            sent = await client.send_message(CHANNELS["estefa"], msg_text, components=reply_ticket_inline_kb(tid))
            if sent: set_gmid(tid, sent.message_id)
        except Exception as e: print(f"خطا استعفا گروه: {e}")
        clr(uid)
        await message.reply(f"✅ درخواست استعفا ثبت شد!\n🎫 شماره تیکت: #{tid}", components=main_kb(uid))

    # ── شکایت / پرسش ─────────────────────────────────────
    elif step in ("shekayat_msg", "porsesh_msg"):
        ttype = "shekayat" if step == "shekayat_msg" else "porsesh"
        uname = message.author.username or ""; fname = message.author.first_name or str(uid)
        tid = create_ticket(uid, uname, fname, ttype, {"message": text})
        note = get_user_note(uid)
        user_str = format_user(uid, uname, fname)
        emoji = "📣" if ttype == "shekayat" else "❓"
        label = "شکایت و پیشنهاد" if ttype == "shekayat" else "پرسش"
        msg_text = (
            f"{emoji} {label}\n🎫 تیکت #{tid}\n\n"
            f"💬 {text}\n\n"
            f"👤 فرستنده: {user_str}"
        )
        if note: msg_text += f"\n\n📌 یادداشت کاربر: {note}"
        try:
            sent = await client.send_message(CHANNELS[ttype], msg_text, components=reply_ticket_inline_kb(tid))
            if sent: set_gmid(tid, sent.message_id)
        except Exception as e: print(f"خطا گروه {ttype}: {e}")
        clr(uid)
        await message.reply(f"✅ پیام ثبت شد!\n🎫 شماره تیکت: #{tid}", components=main_kb(uid))

    # ── چت تیکت ──────────────────────────────────────────
    elif step == "ticket_chat":
        tid = data.get("ticket_id")
        ticket = get_ticket(tid)
        if not ticket or ticket["status"] == "closed":
            clr(uid); await message.reply("❌ این تیکت بسته است.", components=main_kb(uid)); return
        uname = message.author.username or ""; fname = message.author.first_name or str(uid)
        add_msg(tid, uid, fname, is_admin(uid), text)
        if is_admin(uid):
            try:
                notify_kb = InlineKeyboardMarkup()
                notify_kb.add(InlineKeyboardButton(f"مشاهده تیکت #{tid}", callback_data=f"view_ticket:{tid}"), row=1)
                await client.send_message(ticket["user_id"],
                    f"📬 پاسخ روی تیکت #{tid}:\n\n🛡️ {format_user(uid, uname, fname)}:\n{text}",
                    components=notify_kb)
            except: pass
        else:
            await notify_admins_msg(tid, fname, uname, uid, text)
        clr(uid)
        await message.reply("✅ پیام ارسال شد.", components=main_kb(uid))

    # ── مدیریت: بن ───────────────────────────────────────
    elif step == "ban_id":
        if not is_owner(uid): return
        target = find_user_by_identifier(text)
        if not target: await message.reply("❌ کاربر پیدا نشد."); return
        bid = target["user_id"]
        if is_admin(bid): await message.reply("❌ نمی‌توان ادمین را بن کرد."); return
        con = db(); con.execute("INSERT OR IGNORE INTO banned_users(user_id) VALUES(?)", (bid,)); con.commit(); con.close()
        clr(uid)
        try: await client.send_message(bid, "⛔ شما مسدود شده‌اید.\nبرای رفع مسدودیت با پشتیبانی ربات تماس بگیرید.")
        except: pass
        await message.reply(f"✅ {format_user(bid, target['username'], target['full_name'])} مسدود شد.", components=admin_kb(uid))

    elif step == "unban_id":
        if not is_owner(uid): return
        target = find_user_by_identifier(text)
        if not target: await message.reply("❌ کاربر پیدا نشد."); return
        bid = target["user_id"]
        con = db(); con.execute("DELETE FROM banned_users WHERE user_id=?", (bid,)); con.commit(); con.close()
        clr(uid)
        try: await client.send_message(bid, "✅ مسدودیت شما برداشته شد. می‌توانید از ربات استفاده کنید.")
        except: pass
        await message.reply(f"✅ مسدودیت {format_user(bid, target['username'], target['full_name'])} برداشته شد.", components=admin_kb(uid))

    # ── مدیریت: یادداشت کاربر ────────────────────────────
    elif step == "note_user_id":
        target = find_user_by_identifier(text)
        if not target: await message.reply("❌ کاربر پیدا نشد."); return
        data["note_uid"] = target["user_id"]; data["note_uinfo"] = format_user(target["user_id"], target["username"], target["full_name"])
        set_st(uid, "note_user_text", data, back="note_menu")
        await message.reply(f"📝 یادداشت برای {data['note_uinfo']}:", components=cancel_back_kb())

    elif step == "note_user_text":
        set_user_note(data["note_uid"], text); clr(uid)
        await message.reply(f"✅ یادداشت برای {data.get('note_uinfo')} ذخیره شد.", components=admin_kb(uid))

    # ── مدیریت: یادداشت تیکت ─────────────────────────────
    elif step == "note_ticket_id":
        try:
            tid = int(text.lstrip("#"))
            ticket = get_ticket(tid)
            if not ticket: await message.reply("❌ تیکت پیدا نشد."); return
            data["note_tid"] = tid; set_st(uid, "note_ticket_text", data, back="note_menu")
            await message.reply(f"📝 یادداشت برای تیکت #{tid}:", components=cancel_back_kb())
        except: await message.reply("❌ شماره نامعتبر.")

    elif step == "note_ticket_text":
        set_ticket_note(data["note_tid"], text); clr(uid)
        await message.reply(f"✅ یادداشت برای تیکت #{data['note_tid']} ذخیره شد.", components=admin_kb(uid))

    # ── مدیریت: حذف یادداشت کاربر ───────────────────────
    elif step == "del_note_user_id":
        target = find_user_by_identifier(text)
        if not target: await message.reply("❌ کاربر پیدا نشد."); return
        delete_user_note(target["user_id"]); clr(uid)
        await message.reply(f"✅ یادداشت {format_user(target['user_id'], target['username'], target['full_name'])} حذف شد.", components=admin_kb(uid))

    # ── مدیریت: حذف یادداشت تیکت ────────────────────────
    elif step == "del_note_ticket_id":
        try:
            tid = int(text.lstrip("#"))
            delete_ticket_note(tid); clr(uid)
            await message.reply(f"✅ یادداشت تیکت #{tid} حذف شد.", components=admin_kb(uid))
        except: await message.reply("❌ شماره نامعتبر.")

    # ── مدیریت: جستجوی تیکت ──────────────────────────────
    elif step == "search_ticket":
        identifier = text.lstrip("#").strip()
        if identifier.isdigit() and len(identifier) <= 6:
            clr(uid); await show_ticket(message, uid, int(identifier))
        else:
            tickets = get_tickets_by_identifier(identifier)
            if not tickets: await message.reply("❌ تیکتی پیدا نشد."); return
            clr(uid); await show_ticket_list_admin(message, uid, tickets)

    # ── مدیریت: اضافه/حذف ادمین ──────────────────────────
    elif step == "add_admin":
        if not is_owner(uid): return
        target = find_user_by_identifier(text)
        aid = target["user_id"] if target else None
        if not aid:
            try: aid = int(text.strip().lstrip("@"))
            except: await message.reply("❌ نامعتبر."); return
        aname = target["username"] if target else ""; afname = target["full_name"] if target else str(aid)
        con = db(); con.execute("INSERT OR IGNORE INTO admins(user_id,username,full_name) VALUES(?,?,?)", (aid, aname, afname)); con.commit(); con.close()
        clr(uid)
        await message.reply(f"✅ {format_user(aid, aname, afname)} ادمین شد.", components=owner_manage_kb())

    elif step == "remove_admin":
        if not is_owner(uid): return
        target = find_user_by_identifier(text)
        aid = target["user_id"] if target else None
        if not aid:
            try: aid = int(text.strip().lstrip("@"))
            except: await message.reply("❌ نامعتبر."); return
        con = db(); con.execute("DELETE FROM admins WHERE user_id=?", (aid,)); con.commit(); con.close()
        clr(uid)
        await message.reply(f"✅ ادمین {aid} حذف شد.", components=owner_manage_kb())

    # ── مدیریت: دسترسی ───────────────────────────────────
    elif step == "perm_by_user":
        if not is_owner(uid): return
        target = find_user_by_identifier(text)
        if not target: await message.reply("❌ کاربر پیدا نشد."); return
        aid = target["user_id"]; admin_row = get_admin_info(aid)
        if not admin_row: await message.reply(f"❌ {format_user(aid, target['username'], target['full_name'])} ادمین نیست."); return
        current_perms = json.loads(admin_row["permissions"])
        clr(uid)
        await message.reply(
            f"🔑 دسترسی‌های {format_user(aid, target['username'], target['full_name'])}:\nبرای تغییر کلیک کنید:",
            components=perm_toggle_kb(aid, current_perms))

    # ── مدیریت: محدودیت تیکت ─────────────────────────────
    elif step == "restrict_all_id":
        if not is_owner(uid): return
        target = find_user_by_identifier(text)
        if not target: await message.reply("❌ کاربر پیدا نشد."); return
        rid = target["user_id"]
        if is_admin(rid): await message.reply("❌ نمی‌توان ادمین را محدود کرد."); return
        set_restriction(rid, blocked_all=True)
        clr(uid)
        try: await client.send_message(rid, "⚠️ دسترسی شما برای ارسال تیکت محدود شده است.")
        except: pass
        await message.reply(f"✅ {format_user(rid, target['username'], target['full_name'])} از ارسال همه تیکت‌ها مسدود شد.", components=admin_kb(uid))

    elif step == "restrict_section_id":
        if not is_owner(uid): return
        target = find_user_by_identifier(text)
        if not target: await message.reply("❌ کاربر پیدا نشد."); return
        rid = target["user_id"]
        if is_admin(rid): await message.reply("❌ نمی‌توان ادمین را محدود کرد."); return
        r = get_restriction(rid)
        current_blocked = json.loads(r["blocked_sections"]) if r else []
        data["restrict_uid"] = rid; data["restrict_uinfo"] = format_user(rid, target["username"], target["full_name"])
        clr(uid)
        await message.reply(
            f"🔒 بخش‌های مسدود {data['restrict_uinfo']}:\nبرای تغییر کلیک کنید:",
            components=restrict_sections_kb(rid, current_blocked))

    elif step == "unrestrict_id":
        if not is_owner(uid): return
        target = find_user_by_identifier(text)
        if not target: await message.reply("❌ کاربر پیدا نشد."); return
        rid = target["user_id"]
        remove_restriction(rid); clr(uid)
        try: await client.send_message(rid, "✅ محدودیت تیکت شما برداشته شد.")
        except: pass
        await message.reply(f"✅ محدودیت {format_user(rid, target['username'], target['full_name'])} برداشته شد.", components=admin_kb(uid))

    else:
        await show_main(message)

# ══════════════════════════════════════════════════════
#  برگشت
# ══════════════════════════════════════════════════════
async def handle_back(message: Message, uid: int, back_to: str):
    if not back_to or back_to == "main":
        await show_main(message)
    elif back_to == "admin":
        clr(uid); await message.reply("⚙️ پنل مدیریت:", components=admin_kb(uid))
    elif back_to == "owner_menu":
        set_st(uid, "owner_menu", {}, back="admin")
        await message.reply("👑 مدیریت ادمین‌ها:", components=owner_manage_kb())
    elif back_to == "perm_search_menu":
        set_st(uid, "perm_search_menu", {}, back="owner_menu")
        await message.reply("🔑 مدیریت دسترسی‌ها:", components=perm_search_kb())
    elif back_to == "note_menu":
        set_st(uid, "note_menu", {}, back="admin")
        await message.reply("📌 مدیریت یادداشت:", components=note_menu_kb())
    elif back_to == "restrict_menu":
        set_st(uid, "restrict_menu", {}, back="admin")
        await message.reply("🚧 مدیریت محدودیت تیکت:", components=restriction_kb())
    else:
        await show_main(message)

# ══════════════════════════════════════════════════════
#  تیکت‌های من
# ══════════════════════════════════════════════════════
async def handle_my_tickets(message: Message, uid: int):
    tickets = get_user_tickets(uid)
    if not tickets:
        await message.reply("📭 شما هیچ تیکتی ندارید.", components=main_kb(uid)); return
    labels = {"loa":"L.O.A","estefa":"استعفا","shekayat":"شکایت/پیشنهاد","porsesh":"پرسش"}
    kb = InlineKeyboardMarkup()
    for i, t in enumerate(tickets[:10], 1):
        icon = "🟢" if t["status"] == "open" else "🔴"
        lbl = labels.get(t["type"], t["type"])
        kb.add(InlineKeyboardButton(f"{icon} #{t['id']} | {lbl} | {t['created_at'][:10]}", callback_data=f"view_ticket:{t['id']}"), row=i)
    await message.reply("🎫 تیکت‌های شما:", components=kb)

# ══════════════════════════════════════════════════════
#  لیست تیکت‌ها برای ادمین
# ══════════════════════════════════════════════════════
async def show_ticket_list_admin(message: Message, uid: int, tickets):
    labels = {"loa":"L.O.A","estefa":"استعفا","shekayat":"شکایت/پیشنهاد","porsesh":"پرسش"}
    kb = InlineKeyboardMarkup()
    for i, t in enumerate(tickets[:15], 1):
        icon = "🟢" if t["status"] == "open" else "🔴"
        lbl = labels.get(t["type"], t["type"])
        kb.add(InlineKeyboardButton(f"{icon} #{t['id']} | {lbl} | {t['created_at'][:10]}", callback_data=f"view_ticket:{t['id']}"), row=i)
    user_str = format_user(tickets[0]["user_id"], tickets[0]["username"], tickets[0]["full_name"])
    await message.reply(f"🎫 تیکت‌های {user_str}:", components=kb)

# ══════════════════════════════════════════════════════
#  لیست ادمین‌ها
# ══════════════════════════════════════════════════════
async def show_admin_list(message: Message):
    con = db(); admins = con.execute("SELECT * FROM admins").fetchall(); con.close()
    try:
        oc = await client.get_chat(OWNER_ID)
        owner_str = format_user(OWNER_ID, oc.username, oc.first_name)
    except:
        owner_str = format_user(OWNER_ID)
    txt = f"👑 Owner:\n{owner_str}\n\n🛡️ Admins:\n"
    if admins:
        for a in admins:
            perms = json.loads(a["permissions"])
            pnames = [SECTION_NAMES.get(p, p) for p in perms]
            txt += f"• {format_user(a['user_id'], a['username'], a['full_name'])}\n  دسترسی: {', '.join(pnames) or 'هیچ'}\n\n"
    else:
        txt += "هنوز ادمینی اضافه نشده."
    await message.reply(txt, components=admin_kb(message.author.id))

# ══════════════════════════════════════════════════════
#  کاربران دارای یک دسترسی
# ══════════════════════════════════════════════════════
async def show_users_with_perm(message: Message, uid: int, section: str):
    admins_list = get_admins_with_perm(section)
    if not admins_list:
        await message.reply(f"❌ هیچ ادمینی دسترسی {SECTION_NAMES[section]} ندارد."); return
    kb = InlineKeyboardMarkup()
    txt = f"👥 ادمین‌های دارای دسترسی {SECTION_NAMES[section]}:\n\n"
    for i, a in enumerate(admins_list, 1):
        txt += f"{i}. {format_user(a['user_id'], a['username'], a['full_name'])}\n"
        kb.add(InlineKeyboardButton(f"❌ گرفتن از {a['full_name'] or a['user_id']}", callback_data=f"revoke_perm:{a['user_id']}:{section}"), row=i)
    await message.reply(txt, components=kb)

# ══════════════════════════════════════════════════════
#  نمایش تیکت
# ══════════════════════════════════════════════════════
async def show_ticket(message: Message, uid: int, tid: int):
    ticket = get_ticket(tid)
    if not ticket:
        await message.reply("❌ تیکت پیدا نشد.", components=main_kb(uid)); return
    if not is_admin(uid) and int(ticket["user_id"]) != int(uid):
        await message.reply("❌ این تیکت برای شما نیست.", components=main_kb(uid)); return
    if is_admin(uid) and not is_owner(uid) and not has_perm(uid, ticket["type"]):
        await message.reply("⛔ دسترسی کافی برای این بخش را ندارید.", components=main_kb(uid)); return

    data = json.loads(ticket["data"])
    data_text = "\n".join([f"• {k}: {v}" for k, v in data.items()])
    status = "🟢 باز" if ticket["status"] == "open" else "🔴 بسته"
    msgs = get_msgs(tid)
    chat_text = "".join([f"{'🛡️' if m['is_admin'] else '👤'} {m['sender_name']}: {m['message']}\n" for m in msgs])
    user_str = format_user(ticket["user_id"], ticket["username"], ticket["full_name"])

    out = (
        f"🎫 تیکت #{tid}\n📊 {status}\n"
        f"👤 {user_str}\n"
        f"📅 {ticket['created_at'][:10]}\n\n"
        f"📋 اطلاعات:\n{data_text}"
    )
    # یادداشت کاربر (فقط برای ادمین)
    if is_admin(uid):
        user_note = get_user_note(ticket["user_id"])
        if user_note: out += f"\n\n📌 یادداشت کاربر: {user_note}"
    # یادداشت اختصاصی تیکت
    ticket_note = get_ticket_note(tid)
    if ticket_note: out += f"\n\n📝 یادداشت تیکت: {ticket_note}"
    if chat_text: out += f"\n\n💬 مکالمات:\n{chat_text}"

    await message.reply(out, components=ticket_inline_kb(tid, ticket["status"], uid))

# ══════════════════════════════════════════════════════
#  اطلاع‌رسانی ادمین‌ها
# ══════════════════════════════════════════════════════
async def notify_admins_msg(tid, fname, uname, sender_uid, text):
    con = db(); admins = con.execute("SELECT user_id FROM admins").fetchall(); con.close()
    ids = list(set([a["user_id"] for a in admins] + [OWNER_ID]))
    kb = InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton(f"مشاهده تیکت #{tid}", callback_data=f"view_ticket:{tid}"), row=1)
    for aid in ids:
        try:
            await client.send_message(aid,
                f"📬 پیام جدید در تیکت #{tid}:\n👤 {format_user(sender_uid, uname, fname)}:\n{text}",
                components=kb)
        except: pass

# ══════════════════════════════════════════════════════
#  on_callback
# ══════════════════════════════════════════════════════
@client.event
async def on_callback(callback: CallbackQuery):
    uid  = callback.from_user.id
    data = callback.data or ""

    if is_banned(uid):
        await callback.message.reply("⛔ شما مسدود شده‌اید.\nبرای رفع مسدودیت با پشتیبانی ربات تماس بگیرید.")
        return

    if data.startswith("view_ticket:"):
        tid = int(data.split(":")[1])
        await show_ticket(callback.message, uid, tid)

    elif data.startswith("sendmsg:"):
        tid = int(data.split(":")[1])
        ticket = get_ticket(tid)
        if not ticket or ticket["status"] == "closed":
            await callback.message.reply("❌ تیکت بسته است."); return
        set_st(uid, "ticket_chat", {"ticket_id": tid}, back="main")
        await callback.message.reply(f"✍️ پیام برای تیکت #{tid}:", components=cancel_back_kb())

    elif data.startswith("close:"):
        tid = int(data.split(":")[1])
        if not is_admin(uid):
            await callback.message.reply("⛔ دسترسی ندارید."); return
        ticket = get_ticket(tid)
        if not ticket: await callback.message.reply("❌ تیکت پیدا نشد."); return
        if not is_owner(uid) and not has_perm(uid, ticket["type"]):
            await callback.message.reply("⛔ دسترسی کافی برای این بخش ندارید."); return
        close_ticket(tid)
        try: await client.send_message(ticket["user_id"], f"🔴 تیکت #{tid} شما بسته شد.")
        except: pass
        await callback.message.reply(f"✅ تیکت #{tid} بسته شد.")

    elif data.startswith("reopen:"):
        tid = int(data.split(":")[1])
        # فقط اونر و سوپر اونر
        if not is_owner(uid):
            await callback.message.reply("⛔ فقط اونر می‌تواند تیکت بسته را باز کند."); return
        open_ticket(tid)
        await callback.message.reply(f"✅ تیکت #{tid} باز شد.")

    elif data.startswith("reply_ticket:"):
        tid = int(data.split(":")[1])
        ticket = get_ticket(tid)
        if not is_admin(uid):
            await callback.message.reply("⛔ شما ادمین نیستید."); return
        if not ticket: await client.send_message(uid, "❌ تیکت پیدا نشد."); return
        if not is_owner(uid) and not has_perm(uid, ticket["type"]):
            await client.send_message(uid, "⛔ دسترسی کافی برای این بخش ندارید."); return
        if ticket["status"] == "closed":
            await client.send_message(uid, f"❌ تیکت #{tid} بسته است."); return
        set_st(uid, "ticket_chat", {"ticket_id": tid}, back="main")
        try:
            await client.send_message(uid, f"✍️ پاسخ برای تیکت #{tid}:", components=cancel_back_kb())
        except Exception as e:
            print(f"خطا پیوی ادمین: {e}")
            await callback.message.reply("⚠️ ابتدا ربات را استارت کنید.")

    elif data.startswith("toggle_perm:"):
        if not is_owner(uid):
            await callback.message.reply("⛔ دسترسی ندارید."); return
        parts = data.split(":")
        target_uid = int(parts[1]); section = parts[2]
        admin_row = get_admin_info(target_uid)
        if not admin_row: await callback.message.reply("❌ ادمین نیست."); return
        current_perms = json.loads(admin_row["permissions"])
        if section in current_perms: current_perms.remove(section); action = "گرفته شد ❌"
        else: current_perms.append(section); action = "داده شد ✅"
        set_admin_perms(target_uid, current_perms)
        try:
            await client.edit_message(
                callback.message.chat_id, callback.message.message_id,
                f"🔑 دسترسی‌های {format_user(target_uid, admin_row['username'], admin_row['full_name'])}:\n"
                f"دسترسی {SECTION_NAMES.get(section, section)} {action}\nبرای تغییر کلیک کنید:",
                components=perm_toggle_kb(target_uid, current_perms)
            )
        except:
            await callback.message.reply(
                f"✅ دسترسی {SECTION_NAMES.get(section, section)} {action}",
                components=perm_toggle_kb(target_uid, current_perms))

    elif data.startswith("revoke_perm:"):
        if not is_owner(uid): await callback.message.reply("⛔ دسترسی ندارید."); return
        parts = data.split(":"); target_uid = int(parts[1]); section = parts[2]
        admin_row = get_admin_info(target_uid)
        if not admin_row: await callback.message.reply("❌ ادمین نیست."); return
        current_perms = json.loads(admin_row["permissions"])
        if section in current_perms:
            current_perms.remove(section); set_admin_perms(target_uid, current_perms)
            await callback.message.reply(f"✅ دسترسی {SECTION_NAMES.get(section, section)} از {format_user(target_uid, admin_row['username'], admin_row['full_name'])} گرفته شد.")
        else:
            await callback.message.reply("⚠️ این دسترسی را نداشت.")

    elif data.startswith("toggle_restrict:"):
        if not is_owner(uid): await callback.message.reply("⛔ دسترسی ندارید."); return
        parts = data.split(":"); target_uid = int(parts[1]); section = parts[2]
        r = get_restriction(target_uid)
        current_blocked = json.loads(r["blocked_sections"]) if r else []
        if section in current_blocked: current_blocked.remove(section); action = "برداشته شد 🔓"
        else: current_blocked.append(section); action = "مسدود شد 🔒"
        set_restriction(target_uid, blocked_all=False, blocked_sections=current_blocked)
        try:
            await client.edit_message(
                callback.message.chat_id, callback.message.message_id,
                f"🔒 محدودیت بخش‌ها:\nبخش {SECTION_NAMES.get(section, section)} {action}\nبرای تغییر کلیک کنید:",
                components=restrict_sections_kb(target_uid, current_blocked)
            )
        except:
            await callback.message.reply(
                f"✅ بخش {SECTION_NAMES.get(section, section)} {action}",
                components=restrict_sections_kb(target_uid, current_blocked))

# ══════════════════════════════════════════════════════
#  اجرا
# ══════════════════════════════════════════════════════
client.run()
