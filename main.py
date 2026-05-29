import telebot
from telebot import types
from telebot.types import LabeledPrice
import json
import os
from datetime import datetime
import requests
import re

# =========================
# CONFIG
# =========================
TOKEN = os.getenv("BOT_TOKEN", "8464064011:AAG1EErOPTfJs9zMNpSeYI62ZxFWBzq1EkU")
ADMIN_ID = int(os.getenv("ADMIN_ID", "8553716133"))
WALLET = "0x5c536ACd0Fbd00092EeF5D78a0a481B91822f28D"
BSCSCAN_API_KEY = "4ER5J385T6V42R481PIYKB2RQICVYYPZCA"

bot = telebot.TeleBot(TOKEN)

# =========================
# DATABASE FILES
# =========================

def init_db():
    files = {
        "products.json": {
            "Drip Client ApkMod": {
                "1 Day": {"price": 0.80, "keys": []},
                "3 Days": {"price": 1.50, "keys": []},
                "7 Days": {"price": 3.00, "keys": []},
                "15 Days": {"price": 5.00, "keys": []},
                "30 Days": {"price": 7.00, "keys": []}
            }
        },
        "users.json": {},
        "orders.json": [],
        "sales.json": [],
        "used_txids.json": [],
        "pending_balance.json": {}
    }
    for filename, default_data in files.items():
        if not os.path.exists(filename):
            with open(filename, "w", encoding="utf-8") as f:
                json.dump(default_data, f, indent=4, ensure_ascii=False)

init_db()

# =========================
# LOAD / SAVE HELPERS
# =========================

def load_json(filename):
    with open(filename, "r", encoding="utf-8") as f:
        return json.load(f)

def save_json(filename, data):
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)

def load_products(): return load_json("products.json")
def save_products(data): save_json("products.json", data)
def load_users(): return load_json("users.json")
def save_users(data): save_json("users.json", data)
def load_orders(): return load_json("orders.json")
def save_orders(data): save_json("orders.json", data)
def load_sales(): return load_json("sales.json")
def save_sales(data): save_json("sales.json", data)
def load_used_txids(): return load_json("used_txids.json")
def save_used_txids(data): save_json("used_txids.json", data)
def load_pending_balance(): return load_json("pending_balance.json")
def save_pending_balance(data): save_json("pending_balance.json", data)

# =========================
# USER HELPERS
# =========================

def get_user(user_id):
    users = load_users()
    user_id = str(user_id)
    if user_id not in users:
        users[user_id] = {"balance": 0.0, "orders": []}
        save_users(users)
    return users[user_id]

def update_user(user_id, key, value):
    users = load_users()
    user_id = str(user_id)
    if user_id not in users:
        users[user_id] = {"balance": 0.0, "orders": []}
    users[user_id][key] = value
    save_users(users)

def add_balance(user_id, amount):
    """اضافة رصيد للمستخدم"""
    users = load_users()
    user_id = str(user_id)
    if user_id not in users:
        users[user_id] = {"balance": 0.0, "orders": []}
    users[user_id]["balance"] = users[user_id].get("balance", 0.0) + amount
    save_users(users)
    return users[user_id]["balance"]

# =========================
# ORDER / SALE HELPERS
# =========================

def add_order(user_id, product, duration, price, key):
    orders = load_orders()
    order = {
        "user_id": user_id,
        "username": "",
        "product": product,
        "duration": duration,
        "price": price,
        "key": key,
        "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    orders.append(order)
    save_orders(orders)
    users = load_users()
    user_id = str(user_id)
    if user_id not in users:
        users[user_id] = {"balance": 0.0, "orders": []}
    users[user_id]["orders"].append(order)
    save_users(users)

def add_sale(user_id, username, product, duration, price, key):
    sales = load_sales()
    sale = {
        "user_id": user_id,
        "username": username or "No Username",
        "product": product,
        "duration": duration,
        "price": price,
        "key": key,
        "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    sales.append(sale)
    save_sales(sales)

# =========================
# TXID HELPERS (مستخدم مرة واحدة فقط)
# =========================

def is_txid_used(txid):
    used = load_used_txids()
    return txid.lower() in [t.lower() for t in used]

def mark_txid_used(txid):
    used = load_used_txids()
    used.append(txid.lower())
    save_used_txids(used)

# =========================
# BSCSCAN TX VERIFICATION (للشراء)
# =========================

def verify_bsc_tx(txid, expected_amount_usd, tolerance=0.01):
    """
    يتحقق من معاملة USDT BEP20 على BSC
    يعيد: (success: bool, message: str, actual_value: float)
    """
    txid = txid.strip()

    if not re.match(r"^0x[a-fA-F0-9]{64}$", txid):
        return False, "❌ TXID غير صالح! يجب أن يكون 66 حرفاً تبدأ بـ 0x", 0.0

    if is_txid_used(txid):
        return False, "❌ هذا TXID مستخدم مسبقاً!", 0.0

    try:
        url = "https://api.bscscan.com/api"

        # 1. جلب تفاصيل المعاملة
        params = {
            "module": "proxy",
            "action": "eth_getTransactionByHash",
            "txhash": txid,
            "apikey": BSCSCAN_API_KEY
        }
        resp = requests.get(url, params=params, timeout=30)
        resp.raise_for_status()
        tx_data = resp.json()

        result = tx_data.get("result")
        if not result or result == "0x" or isinstance(result, str):
            return False, "❌ المعاملة غير موجودة على blockchain", 0.0

        tx = result
        to_address = tx.get("to", "").lower()

        # 2. التحقق من أن المعاملة موجهة لمحفظتنا
        if to_address != WALLET.lower():
            return False, f"❌ المعاملة ليست موجهة لمحفظة المتجر!\nالمحفظة المتوقعة: {WALLET}\nالمحفظة المستلمة: {to_address}", 0.0

        # 3. جلب receipt للتحقق من نجاح المعاملة
        receipt_params = {
            "module": "proxy",
            "action": "eth_getTransactionReceipt",
            "txhash": txid,
            "apikey": BSCSCAN_API_KEY
        }
        receipt_resp = requests.get(url, params=receipt_params, timeout=30)
        receipt_resp.raise_for_status()
        receipt_data = receipt_resp.json()

        receipt_result = receipt_data.get("result")
        if not receipt_result or receipt_result == "0x" or isinstance(receipt_result, str):
            return False, "❌ لا يمكن جلب بيانات المعاملة", 0.0

        receipt = receipt_result
        status = receipt.get("status")

        if status != "0x1":
            return False, "❌ المعاملة فاشلة أو لم تكتمل!", 0.0

        # 4. جلب logs لفك تشفير قيمة التحويل (USDT BEP20)
        logs = receipt.get("logs", [])

        # USDT BEP20 contract address
        USDT_CONTRACT = "0x55d398326f99059ff775485246999027b3197955"

        transfer_found = False
        transfer_value = 0.0

        for log in logs:
            log_address = log.get("address", "").lower()
            if log_address == USDT_CONTRACT.lower():
                # فك تشفير data (قيمة التحويل)
                data_hex = log.get("data", "0x")
                if len(data_hex) >= 66:
                    # القيمة في آخر 32 بايت
                    value_hex = data_hex[2:]  # إزالة 0x
                    value_wei = int(value_hex, 16)
                    transfer_value = value_wei / 10**18  # USDT has 18 decimals on BSC
                    transfer_found = True
                    break

        if not transfer_found:
            # إذا لم نجد USDT transfer، نتحقق من BNB value
            value_hex = tx.get("value", "0x0")
            value_wei = int(value_hex, 16) if value_hex != "0x" else 0
            if value_wei > 0:
                # هذا تحويل BNB وليس USDT
                return False, "❌ المعاملة تحويل BNB وليست USDT! يجب إرسال USDT BEP20", 0.0
            return False, "❌ لا يمكن العثور على قيمة التحويل في المعاملة", 0.0

        # 5. التحقق من المبلغ
        if transfer_value < expected_amount_usd - tolerance:
            return False, f"❌ المبلغ غير كافٍ!\nالمطلوب: ${expected_amount_usd:.2f}\nالمستلم: ${transfer_value:.2f}", transfer_value

        # 6. كل شيء صحيح - تعليم TXID كمستخدم
        mark_txid_used(txid)

        return True, f"✅ تم التحقق بنجاح!\nالمبلغ المستلم: ${transfer_value:.2f} USDT", transfer_value

    except requests.exceptions.RequestException as e:
        return False, f"❌ خطأ في الاتصال بـ BscScan: {str(e)}", 0.0
    except Exception as e:
        return False, f"❌ خطأ غير متوقع: {str(e)}", 0.0


# =========================
# BSCSCAN TX VERIFICATION (لإضافة رصيد)
# =========================

def verify_bsc_tx_balance(txid, min_amount=1.0):
    """
    يتحقق من معاملة USDT BEP20 لإضافة رصيد
    لا يحتاج مبلغ متوقع، يتحقق فقط من:
    - صحة TXID
    - عدم الاستخدام السابق
    - موجهة لمحفظة المتجر
    - نجاح المعاملة
    - USDT (وليس BNB)
    - المبلغ >= min_amount ($1)

    يعيد: (success: bool, message: str, actual_value: float)
    """
    txid = txid.strip()

    # التحقق من صحة TXID
    if not re.match(r"^0x[a-fA-F0-9]{64}$", txid):
        return False, "❌ TXID غير صالح! يجب أن يكون 66 حرفاً تبدأ بـ 0x", 0.0

    # التحقق من عدم استخدامه من قبل
    if is_txid_used(txid):
        return False, "❌ هذا TXID مستخدم مسبقاً!", 0.0

    try:
        url = "https://api.bscscan.com/api"

        # 1. جلب تفاصيل المعاملة
        params = {
            "module": "proxy",
            "action": "eth_getTransactionByHash",
            "txhash": txid,
            "apikey": BSCSCAN_API_KEY
        }
        resp = requests.get(url, params=params, timeout=30)
        resp.raise_for_status()
        tx_data = resp.json()

        result = tx_data.get("result")
        if not result or result == "0x" or isinstance(result, str):
            return False, "❌ المعاملة غير موجودة على blockchain", 0.0

        tx = result
        to_address = tx.get("to", "").lower()

        # 2. التحقق من أن المعاملة موجهة لمحفظتنا
        if to_address != WALLET.lower():
            return False, f"❌ المعاملة ليست موجهة لمحفظة المتجر!\nالمحفظة المتوقعة: {WALLET}\nالمحفظة المستلمة: {to_address}", 0.0

        # 3. جلب receipt للتحقق من نجاح المعاملة
        receipt_params = {
            "module": "proxy",
            "action": "eth_getTransactionReceipt",
            "txhash": txid,
            "apikey": BSCSCAN_API_KEY
        }
        receipt_resp = requests.get(url, params=receipt_params, timeout=30)
        receipt_resp.raise_for_status()
        receipt_data = receipt_resp.json()

        receipt_result = receipt_data.get("result")
        if not receipt_result or receipt_result == "0x" or isinstance(receipt_result, str):
            return False, "❌ لا يمكن جلب بيانات المعاملة", 0.0

        receipt = receipt_result
        status = receipt.get("status")

        if status != "0x1":
            return False, "❌ المعاملة فاشلة أو لم تكتمل!", 0.0

        # 4. جلب logs لفك تشفير قيمة التحويل (USDT BEP20)
        logs = receipt.get("logs", [])

        # USDT BEP20 contract address
        USDT_CONTRACT = "0x55d398326f99059ff775485246999027b3197955"

        transfer_found = False
        transfer_value = 0.0

        for log in logs:
            log_address = log.get("address", "").lower()
            if log_address == USDT_CONTRACT.lower():
                # فك تشفير data (قيمة التحويل)
                data_hex = log.get("data", "0x")
                if len(data_hex) >= 66:
                    # القيمة في آخر 32 بايت
                    value_hex = data_hex[2:]  # إزالة 0x
                    value_wei = int(value_hex, 16)
                    transfer_value = value_wei / 10**18  # USDT has 18 decimals on BSC
                    transfer_found = True
                    break

        if not transfer_found:
            # إذا لم نجد USDT transfer، نتحقق من BNB value
            value_hex = tx.get("value", "0x0")
            value_wei = int(value_hex, 16) if value_hex != "0x" else 0
            if value_wei > 0:
                # هذا تحويل BNB وليس USDT
                return False, "❌ المعاملة تحويل BNB وليست USDT! يجب إرسال USDT BEP20", 0.0
            return False, "❌ لا يمكن العثور على قيمة التحويل في المعاملة", 0.0

        # 5. التحقق من الحد الأدنى
        if transfer_value < min_amount:
            return False, f"❌ المبلغ أقل من الحد الأدنى!\nالحد الأدنى: ${min_amount:.2f}\nالمستلم: ${transfer_value:.2f}", transfer_value

        # 6. كل شيء صحيح - تعليم TXID كمستخدم
        mark_txid_used(txid)

        return True, f"✅ تم التحقق بنجاح!\nالمبلغ المستلم: ${transfer_value:.2f} USDT", transfer_value

    except requests.exceptions.RequestException as e:
        return False, f"❌ خطأ في الاتصال بـ BscScan: {str(e)}", 0.0
    except Exception as e:
        return False, f"❌ خطأ غير متوقع: {str(e)}", 0.0


# =========================
# START
# =========================

@bot.message_handler(commands=['start'])
def start(message):
    get_user(message.from_user.id)

    text = f"""
💵 ━━ RAMI STORE ━━ 💵

👋 Welcome, {message.from_user.first_name}!

⭐ ━ STORE HIGHLIGHTS ━ ⭐

🔑 Premium Game Keys
⚡ Instant Delivery 24/7
🔒 100% Secure Payment
💸 Best Prices Guaranteed
📞 Professional Support

━━━━━━━━━━━━━━

🚀 Tap Shop Now to Start!
"""

    markup = types.InlineKeyboardMarkup(row_width=2)

    shop = types.InlineKeyboardButton("💎 Shop Now", callback_data="shop")
    orders = types.InlineKeyboardButton("📄 My Orders", callback_data="orders")
    profile = types.InlineKeyboardButton("👑 Profile", callback_data="profile")
    balance = types.InlineKeyboardButton("💳 Add Balance", callback_data="balance")
    support = types.InlineKeyboardButton("💻 Contact Support", callback_data="support")

    markup.add(shop)
    markup.add(orders, profile)
    markup.add(balance, support)

    bot.send_message(message.chat.id, text, reply_markup=markup)


# =========================
# USER STATES (لإدارة الحالات)
# =========================

user_states = {}

# =========================
# CALLBACKS
# =========================

@bot.callback_query_handler(func=lambda call: True)
def callback(call):
    data = load_products()
    user_id = call.from_user.id
    username = call.from_user.username

    # =====================
    # SHOP
    # =====================

    if call.data == "shop":
        markup = types.InlineKeyboardMarkup()
        for product in data:
            btn = types.InlineKeyboardButton(product, callback_data=f"product_{product}")
            markup.add(btn)
        bot.edit_message_text("🛒 Choose Product", call.message.chat.id, call.message.message_id, reply_markup=markup)

    # =====================
    # PRODUCT
    # =====================

    elif call.data.startswith("product_"):
        product = call.data.replace("product_", "")
        markup = types.InlineKeyboardMarkup()
        for duration in data[product]:
            price = data[product][duration]["price"]
            btn = types.InlineKeyboardButton(f"{duration} - ${price:.2f}", callback_data=f"buy_{product}|{duration}")
            markup.add(btn)
        back = types.InlineKeyboardButton("🔙 Back", callback_data="shop")
        markup.add(back)
        bot.edit_message_text(f"⏳ {product}\n\nChoose Duration", call.message.chat.id, call.message.message_id, reply_markup=markup)

    # =====================
    # BUY
    # =====================

    elif call.data.startswith("buy_"):
        info = call.data.replace("buy_", "")
        product, duration = info.split("|")
        price = data[product][duration]["price"]
        user = get_user(user_id)

        text = f"""
💳 PAYMENT

🎮 Product: {product}
⏳ Duration: {duration}
💵 Price: ${price:.2f}
💰 Your Balance: ${user['balance']:.2f}

━━━━━━━━━━━━━━

Choose Payment Method:
"""
        markup = types.InlineKeyboardMarkup(row_width=1)

        if user["balance"] >= price:
            wallet_btn = types.InlineKeyboardButton("💰 Pay With Wallet Balance", callback_data=f"walletpay_{product}|{duration}")
            markup.add(wallet_btn)

        usdt_btn = types.InlineKeyboardButton("💳 Pay With USDT BEP20", callback_data=f"usdtpay_{product}|{duration}")

        stars_btn = types.InlineKeyboardButton(
            "⭐ Pay With Telegram Stars",
            callback_data=f"starpay_{product}|{duration}"
        )
        back = types.InlineKeyboardButton("🔙 Back", callback_data=f"product_{product}")
        markup.add(usdt_btn)
        markup.add(stars_btn)
        markup.add(back)

        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)

    # =====================
    # WALLET PAYMENT
    # =====================

    elif call.data.startswith("walletpay_"):
        info = call.data.replace("walletpay_", "")
        product, duration = info.split("|")
        price = data[product][duration]["price"]
        keys = data[product][duration]["keys"]
        user = get_user(user_id)

        if user["balance"] < price:
            bot.answer_callback_query(call.id, "❌ Insufficient Balance")
            return

        if len(keys) == 0:
            bot.answer_callback_query(call.id, "❌ Out Of Stock")
            return

        # Deduct balance
        new_balance = user["balance"] - price
        update_user(user_id, "balance", new_balance)

        # Give key
        key = keys.pop(0)
        save_products(data)

        # Record order and sale
        add_order(user_id, product, duration, price, key)
        add_sale(user_id, username, product, duration, price, key)

        text = f"""
✅ Payment Successful!

🎮 Game: 🛒{product}
⏳ Duration: {duration}
📦 Quantity: 1
🔑 Key: {key}
💳 Paid: ${price:.2f} (Wallet)
💰 Remaining Balance: ${new_balance:.2f}

🙏 Thank you for your purchase!
"""
        bot.send_message(call.message.chat.id, text)
        bot.answer_callback_query(call.id, "✅ Purchase Complete!")

    # =====================
    # USDT PAYMENT (للشراء)
    # =====================

    elif call.data.startswith("usdtpay_"):
        info = call.data.replace("usdtpay_", "")
        product, duration = info.split("|")
        price = data[product][duration]["price"]
        keys = data[product][duration]["keys"]

        if len(keys) == 0:
            bot.answer_callback_query(call.id, "❌ Out Of Stock")
            return

        # حفظ بيانات الشراء مؤقتاً
        temp_data = {
            "user_id": user_id,
            "username": username,
            "product": product,
            "duration": duration,
            "price": price,
            "keys": keys
        }

        text = f"""
💳 USDT BEP20 PAYMENT

🎮 Product: {product}
⏳ Duration: {duration}
💵 Price: ${price:.2f}

━━━━━━━━━━━━━━

📍 Send ${price:.2f} USDT (BEP20) to:
`{WALLET}`

━━━━━━━━━━━━━━

⚠️ بعد الإرسال، أرسل TX ID (Hash) هنا

📝 مثال TX ID:
`0x1234...abcd`

⏳ سيتم التحقق تلقائياً من المعاملة
"""
        markup = types.InlineKeyboardMarkup()
        back = types.InlineKeyboardButton("🔙 Cancel", callback_data=f"buy_{product}|{duration}")
        markup.add(back)

        # حفظ في حالة المستخدم
        user_states[user_id] = {"action": "waiting_txid_purchase", "data": temp_data}

        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup, parse_mode="Markdown")
        bot.answer_callback_query(call.id, "📤 أرسل TX ID الآن")


    # =====================
    # TELEGRAM STARS PAYMENT
    # =====================

    elif call.data.startswith("starpay_"):

        info = call.data.replace("starpay_", "")
        product, duration = info.split("|")

        price = data[product][duration]["price"]

        # سعر النجوم
        stars_amount = int(price * 70)

        prices = [
            LabeledPrice(
                label=f"{product} - {duration}",
                amount=stars_amount
            )
        ]

        payload = f"{product}|{duration}"

        bot.send_invoice(
            chat_id=call.message.chat.id,
            title="RAMI STORE",
            description=f"{product} | {duration}",
            invoice_payload=payload,
            provider_token="",
            currency="XTR",
            prices=prices,
            start_parameter="stars-payment"
        )

    # =====================
    # BALANCE MENU
    # =====================

    elif call.data == "balance":
        user = get_user(user_id)
        text = f"""
💰 YOUR BALANCE

💳 Current Balance: ${user['balance']:.2f}

Choose Method To Add Balance:
"""
        markup = types.InlineKeyboardMarkup(row_width=1)
        owner = types.InlineKeyboardButton("👑 Add Balance Via Owner", callback_data="owner_balance")
        bep20 = types.InlineKeyboardButton("💳 Add Balance Via USDT BEP20", callback_data="bep20_balance")
        back = types.InlineKeyboardButton("🔙 Back", callback_data="start_menu")
        markup.add(owner, bep20, back)
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)

    # =====================
    # ADD BALANCE VIA OWNER
    # =====================

    elif call.data == "owner_balance":
        text = """
👑 OWNER PAYMENT

Contact Owner To Add Balance

📩 @Rami_king1

💵 Amount:
From $1 To $50
"""
        markup = types.InlineKeyboardMarkup()
        back = types.InlineKeyboardButton("🔙 Back", callback_data="balance")
        markup.add(back)
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)

    # =====================
    # ADD BALANCE VIA USDT BEP20 (مع TXID)
    # =====================

    elif call.data == "bep20_balance":
        text = f"""
💳 USDT BEP20 PAYMENT

Send USDT To:

`{WALLET}`

━━━━━━━━━━━━━━

💵 Amount:
From $1 To $50

⚠️ بعد الإرسال، أرسل TX ID (Hash) هنا
"""
        markup = types.InlineKeyboardMarkup()
        back = types.InlineKeyboardButton("🔙 Back", callback_data="balance")
        markup.add(back)

        # حفظ حالة انتظار TXID لإضافة رصيد
        user_states[user_id] = {"action": "waiting_txid_balance", "data": {}}

        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup, parse_mode="Markdown")
        bot.answer_callback_query(call.id, "📤 أرسل TX ID للتحقق من الدفع")

    # =====================
    # PROFILE
    # =====================

    elif call.data == "profile":
        user = get_user(user_id)
        orders_count = len(user.get("orders", []))
        text = f"""
👑 YOUR PROFILE

🆔 User ID: {user_id}
👤 Name: {call.from_user.first_name}
💳 Balance: ${user['balance']:.2f}
📦 Total Orders: {orders_count}

━━━━━━━━━━━━━━

⭐ Thank you for being with us!
"""
        markup = types.InlineKeyboardMarkup()
        back = types.InlineKeyboardButton("🔙 Back", callback_data="start_menu")
        markup.add(back)
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)

    # =====================
    # ORDERS
    # =====================

    elif call.data == "orders":
        user = get_user(user_id)
        orders = user.get("orders", [])

        if not orders:
            text = "📄 MY ORDERS\n\n❌ You have no orders yet."
        else:
            text = "📄 MY ORDERS\n\n"
            for i, order in enumerate(orders[-10:], 1):
                text += f"{i}. 🎮 {order['product']} | {order['duration']} | ${order['price']:.2f}\n"
                text += f"   🔑 {order['key']}\n"
                text += f"   📅 {order['date']}\n\n"

        markup = types.InlineKeyboardMarkup()
        back = types.InlineKeyboardButton("🔙 Back", callback_data="start_menu")
        markup.add(back)
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)

    # =====================
    # START MENU (BACK)
    # =====================

    elif call.data == "start_menu":
        user = get_user(user_id)
        text = f"""
💵 ━━ RAMI STORE ━━ 💵

👋 Welcome, {call.from_user.first_name}!

⭐ ━ STORE HIGHLIGHTS ━ ⭐

🔑 Premium Game Keys
⚡ Instant Delivery 24/7
🔒 100% Secure Payment
💸 Best Prices Guaranteed
📞 Professional Support

━━━━━━━━━━━━━━

🚀 Tap Shop Now to Start!
"""
        markup = types.InlineKeyboardMarkup(row_width=2)
        shop = types.InlineKeyboardButton("💎 Shop Now", callback_data="shop")
        orders = types.InlineKeyboardButton("📄 My Orders", callback_data="orders")
        profile = types.InlineKeyboardButton("👑 Profile", callback_data="profile")
        balance = types.InlineKeyboardButton("💳 Add Balance", callback_data="balance")
        support = types.InlineKeyboardButton("💻 Contact Support", callback_data="support")
        markup.add(shop)
        markup.add(orders, profile)
        markup.add(balance, support)
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)

    # =====================
    # SUPPORT
    # =====================

    elif call.data == "support":
        text = """
💻 CONTACT SUPPORT

Need Help? Contact Our Support Team!

📩 @Rami_king1

━━━━━━━━━━━━━━

⏰ Response Time: 24/7
🚀 Fast & Professional Support
"""
        markup = types.InlineKeyboardMarkup()
        contact = types.InlineKeyboardButton("📩 Contact @Rami_king1", url="https://t.me/Rami_king1")
        back = types.InlineKeyboardButton("🔙 Back", callback_data="start_menu")
        markup.add(contact)
        markup.add(back)
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)

    # =====================
    # ADMIN PANEL
    # =====================

    elif call.data == "admin_add_product":
        if user_id != ADMIN_ID:
            bot.answer_callback_query(call.id, "⛔ Access Denied")
            return
        msg = bot.send_message(call.message.chat.id, "📦 Send Product Name")
        bot.register_next_step_handler(msg, create_product)

    elif call.data == "admin_delete_product":
        if user_id != ADMIN_ID:
            bot.answer_callback_query(call.id, "⛔ Access Denied")
            return
        markup = types.InlineKeyboardMarkup()
        for product in data:
            btn = types.InlineKeyboardButton(f"❌ {product}", callback_data=f"delprod_{product}")
            markup.add(btn)
        back = types.InlineKeyboardButton("🔙 Back", callback_data="admin_menu")
        markup.add(back)
        bot.edit_message_text("🗑️ Choose Product To Delete", call.message.chat.id, call.message.message_id, reply_markup=markup)

    elif call.data.startswith("delprod_"):
        if user_id != ADMIN_ID:
            bot.answer_callback_query(call.id, "⛔ Access Denied")
            return
        product = call.data.replace("delprod_", "")
        if product in data:
            del data[product]
            save_products(data)
            bot.answer_callback_query(call.id, f"✅ {product} Deleted!")
            markup = types.InlineKeyboardMarkup()
            for p in data:
                btn = types.InlineKeyboardButton(f"❌ {p}", callback_data=f"delprod_{p}")
                markup.add(btn)
            back = types.InlineKeyboardButton("🔙 Back", callback_data="admin_menu")
            markup.add(back)
            bot.edit_message_text("🗑️ Choose Product To Delete", call.message.chat.id, call.message.message_id, reply_markup=markup)

    elif call.data == "admin_add_keys":
        if user_id != ADMIN_ID:
            bot.answer_callback_query(call.id, "⛔ Access Denied")
            return
        markup = types.InlineKeyboardMarkup()
        for product in data:
            btn = types.InlineKeyboardButton(product, callback_data=f"addkeys_{product}")
            markup.add(btn)
        back = types.InlineKeyboardButton("🔙 Back", callback_data="admin_menu")
        markup.add(back)
        bot.edit_message_text("🔑 Choose Product", call.message.chat.id, call.message.message_id, reply_markup=markup)

    elif call.data.startswith("addkeys_"):
        if user_id != ADMIN_ID:
            bot.answer_callback_query(call.id, "⛔ Access Denied")
            return
        product = call.data.replace("addkeys_", "")
        markup = types.InlineKeyboardMarkup()
        for duration in data[product]:
            btn = types.InlineKeyboardButton(duration, callback_data=f"duration_{product}|{duration}")
            markup.add(btn)
        back = types.InlineKeyboardButton("🔙 Back", callback_data="admin_add_keys")
        markup.add(back)
        bot.edit_message_text("⏳ Choose Duration", call.message.chat.id, call.message.message_id, reply_markup=markup)

    elif call.data.startswith("duration_"):
        if user_id != ADMIN_ID:
            bot.answer_callback_query(call.id, "⛔ Access Denied")
            return
        info = call.data.replace("duration_", "")
        product, duration = info.split("|")
        msg = bot.send_message(call.message.chat.id, f"🔑 Send Keys For\n\n{product}\n{duration}\n\nOne Key Per Line\n\n✅ يمكنك إرسال أكثر من كود في نفس الوقت!")
        bot.register_next_step_handler(msg, save_keys, product, duration)

    # =====================
    # STOCK
    # =====================

    elif call.data == "admin_stock":
        if user_id != ADMIN_ID:
            bot.answer_callback_query(call.id, "⛔ Access Denied")
            return
        text = "📦 STOCK\n\n"
        for product in data:
            text += f"🎮 {product}\n"
            for duration in data[product]:
                amount = len(data[product][duration]["keys"])
                text += f"• {duration}: {amount} Keys\n"
            text += "\n"
        back = types.InlineKeyboardButton("🔙 Back", callback_data="admin_menu")
        markup = types.InlineKeyboardMarkup()
        markup.add(back)
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)

    # =====================
    # PRICES
    # =====================

    elif call.data == "admin_prices":
        if user_id != ADMIN_ID:
            bot.answer_callback_query(call.id, "⛔ Access Denied")
            return
        text = "💰 PRICES\n\n"
        for product in data:
            text += f"🎮 {product}\n"
            for duration in data[product]:
                price = data[product][duration]["price"]
                text += f"• {duration}: ${price:.2f}\n"
            text += "\n"
        back = types.InlineKeyboardButton("🔙 Back", callback_data="admin_menu")
        markup = types.InlineKeyboardMarkup()
        markup.add(back)
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)

    # =====================
    # STATS
    # =====================

    elif call.data == "admin_stats":
        if user_id != ADMIN_ID:
            bot.answer_callback_query(call.id, "⛔ Access Denied")
            return
        sales = load_sales()
        total_sales = len(sales)
        total_revenue = sum(s["price"] for s in sales)
        text = f"""
📊 STATS

💰 Total Sales: {total_sales}
💵 Total Revenue: ${total_revenue:.2f}

━━━━━━━━━━━━━━

🎉 Keep up the good work!
"""
        back = types.InlineKeyboardButton("🔙 Back", callback_data="admin_menu")
        markup = types.InlineKeyboardMarkup()
        markup.add(back)
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)

    # =====================
    # BROADCAST
    # =====================

    elif call.data == "admin_broadcast":
        if user_id != ADMIN_ID:
            bot.answer_callback_query(call.id, "⛔ Access Denied")
            return
        msg = bot.send_message(call.message.chat.id, "📢 Send Message To Broadcast To All Users:")
        bot.register_next_step_handler(msg, broadcast_message)

    # =====================
    # SALES DONE
    # =====================

    elif call.data == "admin_sales":
        if user_id != ADMIN_ID:
            bot.answer_callback_query(call.id, "⛔ Access Denied")
            return
        sales = load_sales()
        if not sales:
            text = "✅ SALES DONE\n\n❌ No sales yet."
        else:
            text = "✅ SALES DONE\n\n"
            for i, sale in enumerate(sales[-20:], 1):
                text += f"{i}. 🎮 {sale['product']} | {sale['duration']}\n"
                text += f"   💵 ${sale['price']:.2f}\n"
                text += f"   👤 @{sale['username']} | ID: {sale['user_id']}\n"
                text += f"   📅 {sale['date']}\n\n"

        back = types.InlineKeyboardButton("🔙 Back", callback_data="admin_menu")
        markup = types.InlineKeyboardMarkup()
        markup.add(back)
        bot.edit_message_text(text, call.message.chat.id, call.message.message_id, reply_markup=markup)

    # =====================
    # ADMIN MENU
    # =====================

    elif call.data == "admin_menu":
        if user_id != ADMIN_ID:
            bot.answer_callback_query(call.id, "⛔ Access Denied")
            return
        markup = types.InlineKeyboardMarkup(row_width=2)
        add_product = types.InlineKeyboardButton("➕ Add Product", callback_data="admin_add_product")
        del_product = types.InlineKeyboardButton("🗑️ Delete Product", callback_data="admin_delete_product")
        add_keys = types.InlineKeyboardButton("🔑 Add Keys", callback_data="admin_add_keys")
        stock = types.InlineKeyboardButton("📦 Stock", callback_data="admin_stock")
        prices = types.InlineKeyboardButton("💰 Prices", callback_data="admin_prices")
        stats = types.InlineKeyboardButton("📊 Stats", callback_data="admin_stats")
        sales = types.InlineKeyboardButton("✅ Sales", callback_data="admin_sales")
        broadcast = types.InlineKeyboardButton("📢 Broadcast", callback_data="admin_broadcast")

        markup.add(add_product, del_product)
        markup.add(add_keys, stock)
        markup.add(prices, stats)
        markup.add(sales, broadcast)

        bot.edit_message_text("🔧 Admin Panel", call.message.chat.id, call.message.message_id, reply_markup=markup)


# =========================
# TXID MESSAGE HANDLER (للشراء + إضافة رصيد)
# =========================

@bot.message_handler(func=lambda message: user_states.get(message.from_user.id, {}).get("action", "").startswith("waiting_txid"))
def handle_txid(message):
    user_id = message.from_user.id
    state = user_states.get(user_id)

    if not state:
        return

    txid = message.text.strip()
    action = state.get("action")

    # إرسال رسالة انتظار
    wait_msg = bot.send_message(message.chat.id, "⏳ جاري التحقق من المعاملة على blockchain...")

    if action == "waiting_txid_purchase":
        # ========== شراء منتج ==========
        temp_data = state["data"]
        product = temp_data["product"]
        duration = temp_data["duration"]
        price = temp_data["price"]
        keys = temp_data["keys"]
        username = temp_data["username"]

        # التحقق من TXID
        success, msg, actual_value = verify_bsc_tx(txid, price)

        bot.delete_message(message.chat.id, wait_msg.message_id)

        if not success:
            markup = types.InlineKeyboardMarkup()
            retry = types.InlineKeyboardButton("🔄 إعادة المحاولة", callback_data=f"usdtpay_{product}|{duration}")
            back = types.InlineKeyboardButton("🔙 Back", callback_data=f"buy_{product}|{duration}")
            markup.add(retry)
            markup.add(back)
            bot.send_message(message.chat.id, f"{msg}\n\n❌ فشل الدفع", reply_markup=markup)
            del user_states[user_id]
            return

        # نجاح - تسليم المنتج
        if len(keys) == 0:
            bot.send_message(message.chat.id, "❌ نفد المخزون أثناء المعالجة! تواصل مع الدعم.")
            del user_states[user_id]
            return

        key = keys.pop(0)
        data = load_products()
        save_products(data)

        add_order(user_id, product, duration, price, key)
        add_sale(user_id, username, product, duration, price, key)

        text = f"""
✅ Payment Successful!

🎮 Game: 🛒{product}
⏳ Duration: {duration}
📦 Quantity: 1
🔑 Key: {key}
💳 Paid: ${price:.2f} (USDT BEP20)
📋 TX ID: `{txid}`

🙏 Thank you for your purchase!
"""
        bot.send_message(message.chat.id, text, parse_mode="Markdown")
        del user_states[user_id]

    elif action == "waiting_txid_balance":
        # ========== إضافة رصيد ==========
        success, msg, actual_value = verify_bsc_tx_balance(txid)

        bot.delete_message(message.chat.id, wait_msg.message_id)

        if not success:
            markup = types.InlineKeyboardMarkup()
            retry = types.InlineKeyboardButton("🔄 إعادة المحاولة", callback_data="bep20_balance")
            back = types.InlineKeyboardButton("🔙 Back", callback_data="balance")
            markup.add(retry)
            markup.add(back)
            bot.send_message(message.chat.id, f"{msg}\n\n❌ فشل التحقق", reply_markup=markup)
            del user_states[user_id]
            return

        # نجاح - إضافة الرصيد
        new_balance = add_balance(user_id, actual_value)

        text = f"""
✅ Balance Added Successfully!

💵 Amount Added: ${actual_value:.2f} USDT
💰 New Balance: ${new_balance:.2f}
📋 TX ID: `{txid}`

🙏 Thank you!
"""
        markup = types.InlineKeyboardMarkup()
        shop = types.InlineKeyboardButton("💎 Shop Now", callback_data="shop")
        profile = types.InlineKeyboardButton("👑 Profile", callback_data="profile")
        markup.add(shop)
        markup.add(profile)

        bot.send_message(message.chat.id, text, reply_markup=markup, parse_mode="Markdown")
        del user_states[user_id]



# =========================
# PRE CHECKOUT
# =========================

@bot.pre_checkout_query_handler(func=lambda q: True)
def checkout(pre_checkout_q):
    bot.answer_pre_checkout_query(
        pre_checkout_q.id,
        ok=True
    )


# =========================
# SUCCESSFUL PAYMENT
# =========================

@bot.message_handler(content_types=['successful_payment'])
def successful_payment(message):

    payload = message.successful_payment.invoice_payload

    product, duration = payload.split("|")

    data = load_products()

    keys = data[product][duration]["keys"]

    if len(keys) == 0:
        bot.send_message(
            message.chat.id,
            "❌ Out Of Stock"
        )
        return

    key = keys.pop(0)

    save_products(data)

    add_order(
        message.from_user.id,
        product,
        duration,
        data[product][duration]["price"],
        key
    )

    add_sale(
        message.from_user.id,
        message.from_user.username,
        product,
        duration,
        data[product][duration]["price"],
        key
    )

    text = f"""
✅ Payment Successful!

⭐ Paid With Telegram Stars

🎮 Product: {product}
⏳ Duration: {duration}

🔑 Key:
`{key}`

🙏 Thank you for your purchase!
"""

    bot.send_message(
        message.chat.id,
        text,
        parse_mode="Markdown"
    )


# =========================
# ADMIN FUNCTIONS
# =========================

def create_product(message):
    if message.from_user.id != ADMIN_ID:
        bot.send_message(message.chat.id, "⛔ Access Denied")
        return
    product_name = message.text.strip()
    data = load_products()
    if product_name in data:
        bot.send_message(message.chat.id, "❌ Product already exists!")
        return
    data[product_name] = {
        "1 Day": {"price": 1.00, "keys": []},
        "7 Days": {"price": 5.00, "keys": []},
        "30 Days": {"price": 15.00, "keys": []}
    }
    save_products(data)
    bot.send_message(message.chat.id, f"✅ Product '{product_name}' created!")


def save_keys(message, product, duration):
    if message.from_user.id != ADMIN_ID:
        bot.send_message(message.chat.id, "⛔ Access Denied")
        return

    keys = [k.strip() for k in message.text.split('\n') if k.strip()]

    if not keys:
        bot.send_message(message.chat.id, "❌ لم يتم العثور على أكواد! أرسل أكواداً صالحة.")
        return

    data = load_products()
    if product not in data or duration not in data[product]:
        bot.send_message(message.chat.id, "❌ Invalid product/duration")
        return

    data[product][duration]["keys"].extend(keys)
    save_products(data)

    total_keys = len(data[product][duration]["keys"])
    bot.send_message(
        message.chat.id, 
        f"✅ تمت الإضافة بنجاح!\n\n"
        f"📦 المنتج: {product}\n"
        f"⏳ المدة: {duration}\n"
        f"🔑 الأكواد المضافة: {len(keys)}\n"
        f"📊 إجمالي الأكواد: {total_keys}"
    )


def broadcast_message(message):
    if message.from_user.id != ADMIN_ID:
        bot.send_message(message.chat.id, "⛔ Access Denied")
        return
    users = load_users()
    sent = 0
    failed = 0
    for uid in users:
        try:
            bot.send_message(int(uid), f"📢 Broadcast:\n\n{message.text}")
            sent += 1
        except:
            failed += 1
    bot.send_message(message.chat.id, f"✅ Sent: {sent}\n❌ Failed: {failed}")


# =========================
# ADMIN COMMAND
# =========================

@bot.message_handler(commands=['admin'])
def admin_command(message):
    if message.from_user.id != ADMIN_ID:
        bot.send_message(message.chat.id, "⛔ Access Denied")
        return

    markup = types.InlineKeyboardMarkup(row_width=2)
    add_product = types.InlineKeyboardButton("➕ Add Product", callback_data="admin_add_product")
    del_product = types.InlineKeyboardButton("🗑️ Delete Product", callback_data="admin_delete_product")
    add_keys = types.InlineKeyboardButton("🔑 Add Keys", callback_data="admin_add_keys")
    stock = types.InlineKeyboardButton("📦 Stock", callback_data="admin_stock")
    prices = types.InlineKeyboardButton("💰 Prices", callback_data="admin_prices")
    stats = types.InlineKeyboardButton("📊 Stats", callback_data="admin_stats")
    sales = types.InlineKeyboardButton("✅ Sales", callback_data="admin_sales")
    broadcast = types.InlineKeyboardButton("📢 Broadcast", callback_data="admin_broadcast")

    markup.add(add_product, del_product)
    markup.add(add_keys, stock)
    markup.add(prices, stats)
    markup.add(sales, broadcast)

    bot.send_message(message.chat.id, "🔧 Admin Panel", reply_markup=markup)


# =========================
# START BOT
# =========================

if __name__ == "__main__":
    print("🤖 Bot is running...")
    bot.polling(none_stop=True)
