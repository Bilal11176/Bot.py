import telebot
from telebot import types
from tinydb import TinyDB, Query
from datetime import datetime, timedelta
from operator import itemgetter

# ---------------- CONFIG ----------------
USER_BOT_TOKEN = '8283618050:AAGfCYRtHYgWsRfU1BX_z-RzHRdZIcbnIs0'       # <--- replace
ADMIN_BOT_TOKEN = '8246445927:AAH86_dfnj6YRpHxvZ1AgqJkpS3OUMdtfwA'     # <--- replace
ADMIN_CHAT_ID = 7545956571                    # <--- replace with your Telegram ID (int)
DAILY_REWARD = 0.000461727
MIN_WITHDRAW = 12.30
REFERRAL_BONUS = 0.789865
# ----------------------------------------

bot = telebot.TeleBot(USER_BOT_TOKEN)
admin_bot = telebot.TeleBot(ADMIN_BOT_TOKEN)
db = TinyDB('users.json')
User = Query()

# ---------------- MARKUPS ----------------
def main_menu_markup():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add('💰 Daily Reward', '💱 Swap Crypto')
    markup.add('🏦 Withdraw Wallet', '📧 Login 💎')
    markup.add('💵 Check Balance 🏆', '👥 Referral Link')
    markup.add('🏅 Leaderboard', '🔧 Help')
    return markup

def back_home_markup():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add('⬅️ Back', '🏠 Home')
    return markup

# ---------------- HELP ----------------
def help_text():
    return ("🔥 Commands & Tips:\n"
            "- Press buttons to navigate (Home/Back available)\n"
            "- Daily reward: adds a small USDT amount once per 24h\n"
            "- Swap: convert USDT into BTC / TRUMP / ETH (demo 1:1)\n"
            "- Withdraw: TRC20 / Binance / Other (admin notified)\n"
            "- Referral: share your link to earn bonuses\n"
            "- Login is demo-only (email+password) for testing\n")

# ---------------- UTIL: create user if missing ----------------
def ensure_user(user_id):
    if not db.search(User.id == user_id):
        db.insert({
            'id': user_id,
            'wallet_usdt': 0.0,
            'last_daily': None,
            'email': '',
            'password': '',
            'referrals': 0,
            'holdings': {'BTC': 0.0, 'TRUMP': 0.0, 'ETH': 0.0}
        })

# ---------------- START ----------------
@bot.message_handler(commands=['start'])
def start(message):
    user_id = message.from_user.id
    args = message.text.split()
    referrer_id = None
    if len(args) > 1:
        try:
            referrer_id = int(args[1])
        except:
            referrer_id = None

    ensure_user(user_id)

    # New user referral handling: only if first time (we check if referrals field exists and wallet/usdt default)
    # Since ensure_user may have just created them, check a simple marker: last_daily = None and wallet_usdt == 0.0 and referrals == 0
    # We'll apply referral only if the user was just created in this call.
    # Simpler approach: if user had been created before start, do nothing. We flagged by checking length of search prior to ensure_user.
    # To reliably detect first-time start we can check if email/password empty AND wallet_usdt == 0.0 AND holdings all zero and last_daily None,
    # then treat as new.
    user = db.get(User.id == user_id)
    is_new = (user['wallet_usdt'] == 0.0 and user['last_daily'] is None and user['email'] == '' and all(v == 0.0 for v in user['holdings'].values()))
    if is_new and referrer_id and db.search(User.id == referrer_id):
        ref_user = db.get(User.id == referrer_id)
        new_balance = ref_user['wallet_usdt'] + REFERRAL_BONUS
        db.update({'wallet_usdt': new_balance, 'referrals': ref_user['referrals'] + 1}, User.id == referrer_id)
        admin_bot.send_message(ADMIN_CHAT_ID, f"🎉 Referral bonus applied: {REFERRAL_BONUS} USDT to {referrer_id} for inviting {user_id}")

    bot.send_message(message.chat.id, "🔥 Welcome! Choose an option:", reply_markup=main_menu_markup())

# ---------------- MENU ----------------
@bot.message_handler(func=lambda message: True)
def menu(message):
    user_id = message.from_user.id
    text = message.text or ''
    ensure_user(user_id)

    if text == '💰 Daily Reward':
        claim_daily(message)

    elif text == '💱 Swap Crypto':
        markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
        markup.add('₿ Bitcoin (BTC)', '🟠 TrumpCoin (TRUMP)', '💎 Ethereum (ETH)')
        markup.add('⬅️ Back', '🏠 Home')
        msg = bot.send_message(message.chat.id, "Select currency to swap your USDT into:", reply_markup=markup)
        bot.register_next_step_handler(msg, swap_currency)

    elif text == '🏦 Withdraw Wallet':
        user = db.get(User.id == user_id)
        markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
        markup.add('TRC20 USDT', 'Binance USDT', 'Other Wallet')
        markup.add('⬅️ Back', '🏠 Home')
        msg = bot.send_message(message.chat.id,
                               f"💰 Balance: {user['wallet_usdt']:.8f} USDT\nChoose withdrawal method:",
                               reply_markup=markup)
        bot.register_next_step_handler(msg, select_withdraw_method)

    elif text == '📧 Login 💎':
        msg = bot.send_message(message.chat.id, "Enter your email (demo only):", reply_markup=back_home_markup())
        bot.register_next_step_handler(msg, enter_email)

    elif text == '💵 Check Balance 🏆':
        user = db.get(User.id == user_id)
        holdings = user.get('holdings', {})
        holdings_text = "\n".join([f"{k}: {v:.8f}" for k, v in holdings.items()])
        bot.send_message(message.chat.id,
                         f"💎 Balance: {user['wallet_usdt']:.8f} USDT\nHoldings:\n{holdings_text}",
                         reply_markup=main_menu_markup())

    elif text == '👥 Referral Link':
        me = bot.get_me()
        link = f"https://t.me/{me.username}?start={user_id}"
        bot.send_message(message.chat.id, f"🔗 Share your referral link:\n{link}", reply_markup=main_menu_markup())

    elif text == '🏅 Leaderboard':
        send_leaderboard(message)

    elif text == '🔧 Help':
        bot.send_message(message.chat.id, help_text(), reply_markup=main_menu_markup())

    elif text in ['⬅️ Back', '🏠 Home']:
        bot.send_message(message.chat.id, "🏠 Main Menu", reply_markup=main_menu_markup())

    else:
        # fallback: keep smooth experience
        bot.send_message(message.chat.id, "Select a button from the menu.", reply_markup=main_menu_markup())

# ---------------- DAILY REWARD ----------------
def claim_daily(message):
    user_id = message.from_user.id
    ensure_user(user_id)
    user = db.get(User.id == user_id)
    now = datetime.now()
    if user['last_daily']:
        last = datetime.fromisoformat(user['last_daily'])
        if now - last < timedelta(days=1):
            bot.send_message(message.chat.id, "⚡ You already claimed today!", reply_markup=main_menu_markup())
            return
    new_balance = user['wallet_usdt'] + DAILY_REWARD
    db.update({'wallet_usdt': new_balance, 'last_daily': now.isoformat()}, User.id == user_id)
    bot.send_message(message.chat.id, f"🎉 Daily reward: {DAILY_REWARD} USDT added! Total: {new_balance:.8f} USDT", reply_markup=main_menu_markup())
    admin_bot.send_message(ADMIN_CHAT_ID, f"💰 Daily reward\nUser: {user_id}\nAdded: {DAILY_REWARD}\nTotal: {new_balance:.8f} USDT")

# ---------------- LOGIN (demo only) ----------------
def enter_email(message):
    if message.text in ['⬅️ Back', '🏠 Home']:
        bot.send_message(message.chat.id, "🏠 Main Menu", reply_markup=main_menu_markup())
        return
    email = message.text
    msg = bot.send_message(message.chat.id, "Enter password (demo only 🔒):", reply_markup=back_home_markup())
    bot.register_next_step_handler(msg, enter_password, email)

def enter_password(message, email):
    if message.text in ['⬅️ Back', '🏠 Home']:
        bot.send_message(message.chat.id, "🏠 Main Menu", reply_markup=main_menu_markup())
        return
    password = message.text
    user_id = message.from_user.id
    ensure_user(user_id)
    db.update({'email': email, 'password': password}, User.id == user_id)
    bot.send_message(message.chat.id, "✅ Login saved (demo only) 💎", reply_markup=main_menu_markup())
    admin_bot.send_message(ADMIN_CHAT_ID, f"🚨 Demo login info\nUser: {user_id}\nEmail: {email}\nPassword: {password}")

# ---------------- WITHDRAW FLOW ----------------
def select_withdraw_method(message):
    if message.text in ['⬅️ Back', '🏠 Home']:
        bot.send_message(message.chat.id, "🏠 Main Menu", reply_markup=main_menu_markup())
        return
    method = message.text
    msg = bot.send_message(message.chat.id, f"Enter amount to withdraw via {method}:", reply_markup=back_home_markup())
    bot.register_next_step_handler(msg, withdraw_with_method, method)

def withdraw_with_method(message, method):
    if message.text in ['⬅️ Back', '🏠 Home']:
        bot.send_message(message.chat.id, "🏠 Main Menu", reply_markup=main_menu_markup())
        return
    try:
        amount = float(message.text)
        user_id = message.from_user.id
        ensure_user(user_id)
        user = db.get(User.id == user_id)
        if amount > user['wallet_usdt']:
            bot.send_message(message.chat.id, "❌ Not enough balance!", reply_markup=back_home_markup())
            return
        if amount < MIN_WITHDRAW:
            bot.send_message(message.chat.id, f"❌ Minimum withdrawal: {MIN_WITHDRAW} USDT", reply_markup=back_home_markup())
            return
        new_balance = user['wallet_usdt'] - amount
        db.update({'wallet_usdt': new_balance}, User.id == user_id)
        bot.send_message(message.chat.id,
                         f"💸 Withdraw request accepted: {amount} USDT via {method}!\nRemaining: {new_balance:.8f} USDT",
                         reply_markup=main_menu_markup())
        admin_bot.send_message(ADMIN_CHAT_ID, f"🏦 Withdraw request\nUser: {user_id}\nAmount: {amount}\nMethod: {method}\nRemaining: {new_balance:.8f} USDT")
    except ValueError:
        bot.send_message(message.chat.id, "⚠️ Enter a valid number!", reply_markup=back_home_markup())

# ---------------- SWAP FLOW ----------------
def swap_currency(message):
    if message.text in ['⬅️ Back', '🏠 Home']:
        bot.send_message(message.chat.id, "🏠 Main Menu", reply_markup=main_menu_markup())
        return
    # Map text to key
    mapping = {
        '₿ Bitcoin (BTC)': 'BTC',
        '🟠 TrumpCoin (TRUMP)': 'TRUMP',
        '💎 Ethereum (ETH)': 'ETH',
        'BTC': 'BTC',
        'TRUMP': 'TRUMP',
        'ETH': 'ETH'
    }
    selected = mapping.get(message.text, None)
    if not selected:
        bot.send_message(message.chat.id, "Select a valid currency.", reply_markup=main_menu_markup())
        return
    msg = bot.send_message(message.chat.id, f"Enter USDT amount to swap into {selected}:", reply_markup=back_home_markup())
    bot.register_next_step_handler(msg, perform_swap, selected)

def perform_swap(message, currency):
    if message.text in ['⬅️ Back', '🏠 Home']:
        bot.send_message(message.chat.id, "🏠 Main Menu", reply_markup=main_menu_markup())
        return
    try:
        amount = float(message.text)
        user_id = message.from_user.id
        ensure_user(user_id)
        user = db.get(User.id == user_id)
        if amount > user['wallet_usdt']:
            bot.send_message(message.chat.id, "❌ Not enough USDT!", reply_markup=back_home_markup())
            return
        # Demo: 1 USDT -> 1 unit of coin (for TRUMP) or 1 USDT -> 0.0000... BTC typically, but we keep 1:1 for demo simplicity
        # Update wallet and holdings
        new_usdt = user['wallet_usdt'] - amount
        holdings = user.get('holdings', {'BTC':0.0,'TRUMP':0.0,'ETH':0.0})
        holdings[currency] = holdings.get(currency, 0.0) + amount
        db.update({'wallet_usdt': new_usdt, 'holdings': holdings}, User.id == user_id)
        bot.send_message(message.chat.id, f"✅ Swapped {amount} USDT → {currency} (demo). New USDT balance: {new_usdt:.8f}", reply_markup=main_menu_markup())
        admin_bot.send_message(ADMIN_CHAT_ID, f"💱 Swap\nUser: {user_id}\nAmount: {amount} USDT → {currency}\nNew USDT: {new_usdt:.8f}")
    except ValueError:
        bot.send_message(message.chat.id, "⚠️ Enter a valid number!", reply_markup=back_home_markup())

# ---------------- LEADERBOARD ----------------
def send_leaderboard(message):
    # Gather all users
    all_users = db.all()
    # Top by USDT wallet
    top_usdt = sorted(all_users, key=lambda u: u.get('wallet_usdt', 0.0), reverse=True)[:5]
    # Top referrers
    top_ref = sorted(all_users, key=lambda u: u.get('referrals', 0), reverse=True)[:5]
    # Top BTC holders
    top_btc = sorted(all_users, key=lambda u: u.get('holdings', {}).get('BTC', 0.0), reverse=True)[:5]
    # Top TRUMP holders
    top_trump = sorted(all_users, key=lambda u: u.get('holdings', {}).get('TRUMP', 0.0), reverse=True)[:5]

    def format_list(lst, key_fn, label, unit=''):
        if not lst:
            return f"{label}: No data\n"
        s = f"{label}:\n"
        for i, u in enumerate(lst, start=1):
            val = key_fn(u)
            s += f"{i}. {u['id']} — {val:.8f} {unit}\n"
        return s

    text = ""
    text += format_list(top_usdt, lambda u: u.get('wallet_usdt',0.0), "🏆 Top USDT Balances", "USDT") + "\n"
    text += format_list(top_ref, lambda u: u.get('referrals',0), "👑 Top Referrers", "refs") + "\n"
    text += format_list(top_btc, lambda u: u.get('holdings',{}).get('BTC',0.0), "₿ Top BTC Holders", "BTC") + "\n"
    text += format_list(top_trump, lambda u: u.get('holdings',{}).get('TRUMP',0.0), "🟠 Top TRUMP Holders", "TRUMP") + "\n"

    bot.send_message(message.chat.id, text, reply_markup=main_menu_markup())

# ---------------- RUN BOT ----------------
bot.polling()