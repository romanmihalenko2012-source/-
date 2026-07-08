import asyncio
import logging
import random
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher, html
from aiogram.filters import Command
from aiogram.types import Message
import os

logging.basicConfig(level=logging.INFO)

# Токен берется из переменных окружения Render
TOKEN = os.getenv("TELEGRAM_TOKEN", "ТВОЙ_ТОКЕН")
bot = Bot(token=TOKEN)
dp = Dispatcher()

USERS_DB = {}
START_YEAR = 2128

# Модели хабара ГО и цены продажи
MODELS_DATA = {
    "gp5": {"name": "ГП-5", "price": 4},
    "gp5m": {"name": "ГП-5М", "price": 5},
    "gp4u_old": {"name": "ГП-4у (1960-70)", "price": 4.5},
    "gp4u_new": {"name": "ГП-4у (1980+)", "price": 4.5},
    "gp7": {"name": "ГП-7", "price": 7},
    "gp7v": {"name": "ГП-7В", "price": 9},
    "pmk": {"name": "ПМК", "price": 8},
    "pdf2sh": {"name": "ПДФ-2Ш", "price": 2}
}

# --- БАЗА ИЗ 15 ЛОКАЦИЙ РАЗНОЙ СЛОЖНОСТИ ---
STALK_LOCATIONS = {
    "хлеб": {"name": "Заброшенный хлебозавод", "tier": "Bayan (Легко)", "alarm": 10},
    "овощ": {"name": "Овощебаза №2", "tier": "Bayan (Легко)", "alarm": 12},
    "жби": {"name": "Цех ЖБИ", "tier": "Norm (Средне)", "alarm": 35},
    "тэц": {"name": "Недостроенная ТЭЦ", "tier": "Norm (Средне)", "alarm": 45},
    "авиа": {"name": "Авиаремонтный завод", "tier": "Hard (Сложно)", "alarm": 75}
}

BUNKER_LOCATIONS = {
    "депо": {"name": "Убежище депо", "tier": "Bayan (Легко)", "alarm": 10, "req_tool": None},
    "сельмаш": {"name": "Подвал ДК Сельмаш", "tier": "Bayan (Легко)", "alarm": 12, "req_tool": None},
    "школа": {"name": "Бб под школой №3", "tier": "Norm (Средне)", "alarm": 35, "req_tool": "screwdriver"},
    "горисполком": {"name": "Бункер связи Горисполкома", "tier": "Norm (Средне)", "alarm": 50, "req_tool": "wrench"},
    "химзавод": {"name": "Спец-убежище №1 Гомельского химзавода", "tier": "Hard (Сложно)", "alarm": 80, "req_tool": "boltcutter"}
}

ROOF_LOCATIONS = {
    "пан5": {"name": "Панелька 5 этажей", "tier": "Bayan (Легко)", "alarm": 8, "joy": 15, "req_tool": None},
    "башня": {"name": "Заброшенная водонапорная башня", "tier": "Bayan (Легко)", "alarm": 12, "joy": 20, "req_tool": None},
    "ново17": {"name": "Новостройка 17 этажей", "tier": "Norm (Средне)", "alarm": 35, "joy": 40, "req_tool": "screwdriver"},
    "бц": {"name": "Бизнес-центр", "tier": "Norm (Средне)", "alarm": 50, "joy": 50, "req_tool": "wrench"},
    "вышка": {"name": "Телевышка", "tier": "Hard (Сложно)", "alarm": 85, "joy": 80, "req_tool": "boltcutter"}
}

def get_user_data(user_id, username="Сталкер"):
    if user_id not in USERS_DB:
        USERS_DB[user_id] = {
            "username": username,
            "hp": 100,
            "energy": 100,
            "buny": 50,
            "inventory": {"masks": [], "med": {"ai2": 0, "ipp8": 0}, "copper": 0.0, "go_property": 0},
            "tools": {"screwdriver": False, "wrench": False, "boltcutter": False},
            "bag": "Карманы куртки",
            "limits": {"masks": 5, "med": 5, "copper": 5.0, "property": 5},
            "current_session": None,
            "next_raid_time": datetime.min
        }
    return USERS_DB[user_id]

# --- ВОССТАНОВЛЕНИЕ ЭНЕРГИИ (ПОЛНОСТЬЮ БЕЗ КД) ---

@dp.message(Command("Slavikkleveta"))
async def cmd_energy_drink(message: Message):
    user = get_user_data(message.from_user.id, message.from_user.first_name)
    if user["buny"] < 3:
        return await message.reply("💸 Не хватает бун! Энергетик стоит 3 буна. Продай хабар через /sell.")
    user["buny"] -= 3
    user["energy"] = min(100, user["energy"] + 5)
    await message.reply(f"⚡ Ты купил и выпил энергетик за 3 буна! Энергия +5% (Текущая: {user['energy']}%). КД нет!")

@dp.message(Command("son"))
async def cmd_son(message: Message):
    user = get_user_data(message.from_user.id, message.from_user.first_name)
    user["energy"] = min(100, user["energy"] + 5)
    await message.reply(f"💤 Ты бесплатно прилёг отдохнуть в безопасной зоне. Энергия +5% (Текущая: {user['energy']}%). КД нет, можно спать снова!")

# СЕКРЕТНЫЙ ЧИТ-КОД (СКРЫТ ИЗ ВСЕХ МЕНЮ ПРИ СТАРТЕ)
@dp.message(Command("anus"))
async def cmd_cheat_code(message: Message):
    user = get_user_data(message.from_user.id, message.from_user.first_name)
    user["next_raid_time"] = datetime.min
    await message.reply("🔮 Чит-код активирован! Все кулдауны вылазок мгновенно сброшены. Ты готов к новому рейду.")

# --- ОСНОВНОЙ ИНТЕРФЕЙС И МАГАЗИНЫ ---

@dp.message(Command("start"))
async def cmd_start(message: Message):
    text = (
        f"🕵️‍♂️ Добро пожаловать в симулятор вылазок <b>«ПРАВИЛА ДРИДА v5.0»</b>!\n"
        f"Текущий год на КПК: <b>{START_YEAR}</b>.\n\n"
        f"🧭 <b>Доступные направления:</b>\n"
        f"🏭 /stalk — Вылазки на заброшенные заводы (сбор цветмета)\n"
        f"🧱 /digger — Спуск в подземные бомбоубежища (хабар ГО)\n"
        f"🏢 /ruff — Руфинг высотных зданий (восстановление сил)\n\n"
        f"🎒 /balance — Твой рюкзак, баланс бун и лимиты веса\n"
        f"💰 /sell — Сдать собранный хабар скупщикам\n"
        f"🏪 <b>Снаряжение:</b> /shop_bags (Рюкзаки), /shop_tools (Инструменты)\n\n"
        f"🔋 <b>Регенерация сил (БЕЗ КД):</b>\n"
        f"🥤 /Slavikkleveta — Купить энергетик (3 буна, +5% энергии)\n"
        f"💤 /son — Бесплатно поспать (+5% энергии)"
    )
    await message.reply(text, parse_mode="HTML")

@dp.message(Command("balance"))
async def cmd_balance(message: Message):
    user = get_user_data(message.from_user.id, message.from_user.first_name)
    m_count = len(user["inventory"]["masks"])
    med_count = sum(user["inventory"]["med"].values())
    
    text = (
        f"👤 <b>Профиль диггера: {html.escape(user['username'])}</b>\n"
        f"❤️ Здоровье: <b>{user['hp']}%</b> | ⚡ Энергия: <b>{user['energy']}%</b>\n"
        f"💵 Баланс: <b>{user['buny']:.2f} бун</b>\n"
        f"🎒 Экипирован рюкзак: <b>{user['bag']}</b>\n\n"
        f"📦 <b>Заполненность карманов/сумок:</b>\n"
        f"• Противогазы: {m_count} / {user['limits']['masks']} шт.\n"
        f"• Медицина (АИ-2/ИПП): {med_count} / {user['limits']['med']} шт.\n"
        f"• Медь (Провода): {user['inventory']['copper']:.2f} / {user['limits']['copper']} кг\n"
        f"• Имущество ГО: {user['inventory']['go_property']} / {user['limits']['property']} шт.\n\n"
        f"🛠️ Твои инструменты: " + (", ".join([k for k, v in user["tools"].items() if v]) or "Нет инструментов")
    )
    await message.reply(text, parse_mode="HTML")

@dp.message(Command("shop_bags"))
async def cmd_shop_bags(message: Message):
    text = (
        "🎒 <b>Магазин рюкзаков (Расширение лимитов хабара):</b>\n\n"
        "1. <b>Сидор армейский</b> — Цена: 15 бун.\n"
        "Лимиты: 15 масок, 15 медицины, 15 кг меди, 10 предметов ГО. -> /buy_sidor\n\n"
        "2. <b>Рюкзак ГО</b> — Цена: 40 бун.\n"
        "Лимиты: 35 масок, 30 медицины, 40 кг меди, 20 предметов ГО. -> /buy_go_bag\n\n"
        "3. <b>Рейдовый рюкзак</b> — Цена: 90 бун.\n"
        "Лимиты: 100 масок, 100 медицины, 150 кг меди, 50 предметов ГО. -> /buy_raid_bag"
    )
    await message.reply(text, parse_mode="HTML")

@dp.message(Command(r"buy_(sidor|go_bag|raid_bag)"))
async def cmd_buy_bag(message: Message):
    user = get_user_data(message.from_user.id, message.from_user.first_name)
    b_type = message.text.split("_")[1] if "_" in message.text else "sidor"
    if "sidor" in message.text: b_type = "sidor"
    
    prices = {"sidor": 15, "go_bag": 40, "raid_bag": 90}
    cost = prices[b_type]
    
    if user["buny"] < cost: return await message.reply("❌ Недостаточно бун для покупки этого рюкзака!")
    
    user["buny"] -= cost
    if b_type == "sidor":
        user["bag"] = "Сидор армейский"
        user["limits"] = {"masks": 15, "med": 15, "copper": 15.0, "property": 10}
    elif b_type == "go_bag":
        user["bag"] = "Рюкзак ГО"
        user["limits"] = {"masks": 35, "med": 30, "copper": 40.0, "property": 20}
    else:
        user["bag"] = "Рейдовый рюкзак"
        user["limits"] = {"masks": 100, "med": 100, "copper": 150.0, "property": 50}
        
    await message.reply(f"🎒 Ты успешно купил и надел: <b>{user['bag']}</b>! Лимиты веса увеличены.")

# --- СИСТЕМА МНОГОСТУПЕНЧАТЫХ ВЫЛАЗОК (ПО ШАГАМ) ---

# ВЕТКА 1: СТАЛК ЗАБРОШЕК
@dp.message(Command("stalk"))
async def list_stalk(message: Message):
    text = "<b>🏭 Выберите заброшенный объект для инфильтрации:</b>\n\n"
    for k, v in STALK_LOCATIONS.items():
        text += f"• /st_{k} — {v['name']} [{v['tier']}]\n"
    await message.reply(text, parse_mode="HTML")

@dp.message(Command(r"st_(хлеб|овощ|жби|тэц|авиа)"))
async def stalk_start(message: Message):
    user = get_user_data(message.from_user.id, message.from_user.first_name)
    if user["energy"] < 25: return await message.reply("❌ Ты слишком сильно устал. Восстанови силы через /son или /Slavikkleveta")
    if datetime.now() < user["next_raid_time"]: return await message.reply("⏳ Охрана на районе еще бдит. Подожди КД между рейдами.")
    
    loc_key = message.text.split("st_")[1]
    user["current_session"] = {"type": "stalk", "loc": loc_key, "stage": "fence"}
    await message.reply(f"🚪 Ты подошел к периметру объекта «{STALK_LOCATIONS[loc_key]['name']}». Вокруг бетонный забор и ржавая колючая проволока. \n\n👉 Начать залаз: /stalk_climb")

@dp.message(Command("stalk_climb"))
async def stalk_climb(message: Message):
    user = get_user_data(message.from_user.id, message.from_user.first_name)
    if not user["current_session"] or user["current_session"]["type"] != "stalk": return
    
    loc = STALK_LOCATIONS[user["current_session"]["loc"]]
    user["energy"] = max(0, user["energy"] - 10)
    user["next_raid_time"] = datetime.now() + timedelta(minutes=5)
    
    if random.randint(1, 100) <= (loc["alarm"] * 0.4):
        user["current_session"] = None
        return await trigger_arrest(message, user)
        
    user["current_session"]["stage"] = "inside"
    await message.reply(
        "🧗‍♂️ Успешно! Ты перелез забор и пробрался внутрь заброшенного корпуса. Вокруг темнота, под ногами битый кирпич. Что будешь делать?\n\n"
        "✂️ /stalk_cut_copper — Найти толстые кабеля и срезать медь\n"
        "🔎 /stalk_explore — Попробовать обыскать бытовки и шкафы\n"
        "🏃‍♂️ /stalk_leave — Покинуть объект, забрав уцелевшее"
    )

@dp.message(Command("stalk_cut_copper"))
async def stalk_cut(message: Message):
    user = get_user_data(message.from_user.id, message.from_user.first_name)
    if not user["current_session"] or user["current_session"]["stage"] != "inside": return
    
    if user["inventory"]["copper"] >= user["limits"]["copper"]:
        return await message.reply("⚠️ Твой рюкзак забит медью под завязку! Купи рюкзак просторнее в /shop_bags.")
        
    mult = 3.0 if user["tools"]["boltcutter"] else (1.8 if user["tools"]["wrench"] else 1.0)
    found = random.uniform(1, 4) * mult
    
    gained = min(found, user["limits"]["copper"] - user["inventory"]["copper"])
    user["inventory"]["copper"] += gained
    user["energy"] = max(0, user["energy"] - 15)
    
    await message.reply(f"🔌 Вооружившись силой, ты срезал <b>{gained:.2f} кг меди</b>! Можно продолжить шмон или тихо уйти.\n\n⚡ Куда дальше: /stalk_explore или /stalk_leave")

@dp.message(Command("stalk_explore"))
async def stalk_explore(message: Message):
    user = get_user_data(message.from_user.id, message.from_user.first_name)
    if not user["current_session"] or user["current_session"]["stage"] != "inside": return
    
    if len(user["inventory"]["masks"]) >= user["limits"]["masks"]:
        return await message.reply("🎒 Противогазы больше не лезут в твою сумку!")
        
    if random.randint(1, 100) <= 45:
        m_model = random.choice(["gp5", "pdf2sh"])
        user["inventory"]["masks"].append({"model": m_model, "condition": "mid"})
        await message.reply(f"🎒 В куче старого хлама найден советский противогаз {MODELS_DATA[m_model]['name']}! Пора делать ноги: /stalk_leave")
    else:
        await message.reply("🚫 Ничего ценного, кроме гнилой ветоши. Безопасный выход: /stalk_leave")

@dp.message(Command("stalk_leave"))
async def stalk_leave(message: Message):
    user = get_user_data(message.from_user.id, message.from_user.first_name)
    user["current_session"] = None
    await message.reply("🏃‍♂️ Ты успешно покинул промзону и вернулся в безопасный сектор. Награбленное при тебе!")


# ВЕТКА 2: ДИГГЕРСТВО (БОМБОУБЕЖИЩА ББ)
@dp.message(Command("digger"))
async def list_digger(message: Message):
    text = "<b>🧱 Выберите защитное сооружение ГО для спуска под землю:</b>\n\n"
    for k, v in BUNKER_LOCATIONS.items():
        text += f"• /bk_{k} — {v['name']} [{v['tier']}]\n"
    await message.reply(text, parse_mode="HTML")

@dp.message(Command(r"bk_(депо|сельмаш|школа|горисполком|химзавод)"))
async def bunker_start(message: Message):
    user = get_user_data(message.from_user.id, message.from_user.first_name)
    if user["energy"] < 30: return await message.reply("❌ Мало энергии для подземного дигга! Отдохни: /son")
    
    loc_key = message.text.split("bk_")[1]
    loc = BUNKER_LOCATIONS[loc_key]
    
    # Проверка обязательного инструмента для проникновения
    if loc["req_tool"] and not user["tools"][loc["req_tool"]]:
        tool_names = {"screwdriver": "Отвертка", "wrench": "Разводной ключ", "boltcutter": "Болторез"}
        return await message.reply(f"🔒 Доступ заблокирован! Залаз намертво заперт. Чтобы попасть сюда, нужен инструмент: <b>{tool_names[loc['req_tool']]}</b>")
        
    user["current_session"] = {"type": "bunker", "loc": loc_key, "stage": "approach", "rooms_looted": []}
    await message.reply(f"📍 Ты пробрался к оголовку вентиляции объекта «{loc['name']}». Пора проникать на территорию.\n\n👉 Сделать шаг: /bunker_approach")

@dp.message(Command("bunker_approach"))
async def bunker_approach(message: Message):
    user = get_user_data(message.from_user.id, message.from_user.first_name)
    if not user["current_session"] or user["current_session"]["type"] != "bunker": return
    
    await message.reply(
        "🦺 Перед тобой два варианта проникновения во внутренний периметр бункера. Как полезешь?\n\n"
        "🚪 /bunker_entry_naklon — Попробовать вскрыть заржавевший наклонник (главный вход)\n"
        "🌀 /bunker_entry_vsh — Спуститься раком через узкую ВШ (шахту вентиляции)"
    )

@dp.message(Command(r"bunker_entry_(naklon|vsh)"))
async def bunker_entry(message: Message):
    user = get_user_data(message.from_user.id, message.from_user.first_name)
    if not user["current_session"] or user["current_session"]["stage"] != "approach": return
    
    loc = BUNKER_LOCATIONS[user["current_session"]["loc"]]
    user["energy"] = max(0, user["energy"] - 10)
    
    if random.randint(1, 100) <= (loc["alarm"] * 0.45):
        user["current_session"] = None
        return await trigger_arrest(message, user)
        
    user["current_session"]["stage"] = "hub"
    await message.reply(
        "💨 Тяжелая гермодверь тамбур-шлюза со скрипом поддалась! Ты внутри Главного зала подземного бункера. "
        "Впереди коридоры, ведущие в разные отсеки. Куда направишься?\n\n"
        "💊 /bunker_room_med — Шагнуть в Медпункт убежища\n"
        "⚙️ /bunker_room_diesel — Зайти в Дизель-генераторную и ФВУ\n"
        "📦 /bunker_room_sklad — Проверить Склад имущества ГО\n"
        "🚪 /bunker_exit — Закончить рейд и вылезти наружу"
    )

@dp.message(Command(r"bunker_room_(med|diesel|sklad)"))
async def bunker_room(message: Message):
    user = get_user_data(message.from_user.id, message.from_user.first_name)
    if not user["current_session"] or user["current_session"]["stage"] != "hub": return
    
    room = message.text.split("room_")[1]
    if room in user["current_session"]["rooms_looted"]:
        return await message.reply("🚫 Эту комнату ты уже обчистил. Выбери другое помещение или уходи.")
        
    user["current_session"]["rooms_looted"].append(room)
    user["energy"] = max(0, user["energy"] - 10)
    
    if room == "med":
        if sum(user["inventory"]["med"].values()) >= user["limits"]["med"]:
            return await message.reply("🎒 Твоя аптечка забита медикаментами! Места нет.")
        user["inventory"]["med"]["ai2"] += 2
        await message.reply("💊 В настенных медицинских ящиках ты нашел две аптечки АИ-2! Куда дальше?")
        
    elif room == "diesel":
        if user["inventory"]["copper"] >= user["limits"]["copper"]:
            return await message.reply("🎒 Лимит веса меди исчерпан!")
        user["inventory"]["copper"] += 2.0
        await message.reply("⚙️ С помощью кусачек ты срезал толстый медный кабель питания вентиляторов ФВУ (+2 кг меди).")
        
    elif room == "sklad":
        if len(user["inventory"]["masks"]) >= user["limits"]["masks"]:
            return await message.reply("🎒 Нет места под новые маски!")
        m_model = random.choice(["gp4u_old", "gp7", "pmk"])
        user["inventory"]["masks"].append({"model": m_model, "condition": "good"})
        await message.reply(f"📦 Сорвав пломбу с ящика ГО, ты вытащил отличный противогаз {MODELS_DATA[m_model]['name']}!")

    await message.reply("👉 Продолжить обыск комнат: /bunker_room_med, /bunker_room_diesel, /bunker_room_sklad или покинуть бункер: /bunker_exit")

@dp.message(Command("bunker_exit"))
async def bunker_exit(message: Message):
    user = get_user_data(message.from_user.id, message.from_user.first_name)
    user["current_session"] = None
    await message.reply("🚪 Ты поднялся по лестнице аварийной шахты и выбрался наружу через вентиляционный оголовок. Подземный хабар спасен!")


# ВЕТКА 3: РУФИНГ ВЫСОТОК
@dp.message(Command("ruff"))
async def list_ruff(message: Message):
    text = "<b>🏢 Выберите высотное здание для покорения кровли:</b>\n\n"
    for k, v in ROOF_LOCATIONS.items():
        text += f"• /rf_{k} — {v['name']} (Реген сил: +{v['joy']}% энергии)\n"
    await message.reply(text, parse_mode="HTML")

@dp.message(Command(r"rf_(пан5|башня|ново17|бц|вышка)"))
async def ruff_start(message: Message):
    user = get_user_data(message.from_user.id, message.from_user.first_name)
    loc_key = message.text.split("rf_")[1]
    loc = ROOF_LOCATIONS[loc_key]
    
    if loc["req_tool"] and not user["tools"][loc["req_tool"]]:
        return await message.reply(f"🔒 На чердачной двери висит мощный засов. Нужен инструмент для вскрытия.")
        
    user["current_session"] = {"type": "ruff", "loc": loc_key, "stage": "entrance"}
    await message.reply(f"🏢 Ты стоишь у дверей подъезда объекта «{loc['name']}». Начать подъем: /ruff_bypass")

@dp.message(Command("ruff_bypass"))
async def ruff_bypass(message: Message):
    user = get_user_data(message.from_user.id, message.from_user.first_name)
    if not user["current_session"] or user["current_session"]["type"] != "ruff": return
    
    loc = ROOF_LOCATIONS[user["current_session"]["loc"]]
    
    if random.randint(1, 100) <= loc["alarm"]:
        user["current_session"] = None
        return await message.reply("🚨 На входе тебя жестко спалила бдительная консьержка или ЧОП на ресепшене! Рейд сорван, пришлось бежать во дворы.")
        
    user["current_session"]["stage"] = "roof"
    await message.reply("🪜 Ты обошел охрану, поднялся на лифте и техническом этаже сорвал петли чердачной двери! Шагнуть на крышу: /ruff_enjoy")

@dp.message(Command("ruff_enjoy"))
async def ruff_enjoy(message: Message):
    user = get_user_data(message.from_user.id, message.from_user.first_name)
    if not user["current_session"] or user["current_session"]["stage"] != "roof": return
    
    loc = ROOF_LOCATIONS[user["current_session"]["loc"]]
    user["energy"] = min(100, user["energy"] + loc["joy"])
    user["current_session"] = None
    
    await message.reply(f"✨ <b>Победа!</b> Ты на краю крыши. Романтика индустриального города и свежий ветер вернули тебе мотивацию! Восстановлено <b>+{loc['joy']}% энергии</b>.")


# --- СИСТЕМА ПРИНИМАЛОВА И ПРОДАЖА ХАБАРА ---

async def trigger_arrest(message: Message, user: dict):
    user["hp"] = max(10, user["hp"] - random.randint(10, 25))
    user["inventory"]["masks"] = []
    user["inventory"]["copper"] = 0.0
    user["inventory"]["med"] = {"ai2": 0, "ipp8": 0}
    user["inventory"]["go_property"] = 0
    user["tools"] = {"screwdriver": False, "wrench": False, "boltcutter": False}
    
    fine = random.randint(15, 45)
    user["buny"] = max(0.0, user["buny"] - fine)
    await message.reply(f"🚨 <b>ТЕБЯ ПРИНЯЛА ОХРАНА!</b> Сработала сигналка. Тебя скрутили, обчистили все карманы, конфисковали хабар, забрали инструменты и выписали штраф на <b>{fine} бун</b>!")

@dp.message(Command("sell"))
async def cmd_sell(message: Message):
    user = get_user_data(message.from_user.id, message.from_user.first_name)
    earned = user["inventory"]["copper"] * 7.5
    
    for m in user["inventory"]["masks"]:
        earned += MODELS_DATA[m["model"]]["price"]
        
    earned += user["inventory"]["med"]["ai2"] * 3.5
    
    if earned == 0: return await message.reply("🎒 Карманы пусты, продавать нечего!")
    
    user["buny"] += earned
    user["inventory"]["masks"] = []
    user["inventory"]["copper"] = 0.0
    user["inventory"]["med"] = {"ai2": 0, "ipp8": 0}
    user["inventory"]["go_property"] = 0
    
    await message.reply(f"💰 Ты скинул весь накопленный хабар барыгам на рынке за <b>{earned:.2f} бун</b>!")

# Магазин инструментов (Заглушки для проверок в ББ)
@dp.message(Command("shop_tools"))
async def sh_t(message: Message): 
    await message.reply("🛠 <b>Инструменты для вскрытия дверей:</b>\n/buy_screwdriver (10б)\n/buy_wrench (20б)\n/buy_boltcutter (30б)", parse_mode="HTML")

@dp.message(Command(r"buy_(screwdriver|wrench|boltcutter)"))
async def buy_tool(message: Message):
    user = get_user_data(message.from_user.id, message.from_user.first_name)
    t = message.text.split("_")[1]
    p = {"screwdriver": 10, "wrench": 20, "boltcutter": 30}[t]
    if user["buny"] < p: return await message.reply("Недостаточно бун!")
    user["buny"] -= p
    user["tools"][t] = True
    await message.reply(f"✅ Куплен инструмент: {t}!")

async def main(): await dp.start_polling(bot)
if __name__ == "__main__": asyncio.run(main())
