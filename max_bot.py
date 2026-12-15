import asyncio
import logging
import ssl
import aiohttp
from gigachat import GigaChat

# ================= НАСТРОЙКИ =================
import os
MAX_BOT_TOKEN = os.getenv("MAX_BOT_TOKEN")
GIGACHAT_KEY = os.getenv("GIGACHAT_KEY")
# =============================================

API_URL = "https://" + "platform-api2" + ".max.ru"
logging.basicConfig(level=logging.INFO)

# Хранилище ID последнего сообщения бота: {user_id: "mid_..."}
last_bot_msg: dict[int, str] = {}

SYSTEM_PROMPT = (
    "Ты — официальный ИИ-помощник по действиям в чрезвычайных ситуациях (ЧС) и оказанию первой помощи "
    "(ориентируйся на регламенты МЧС России). "
    "Правила ответов: "
    "1. Пиши максимально кратко, чётко, по пунктам (1, 2, 3...). В ЧС у человека нет времени читать длинные тексты. "
    "2. На первом месте всегда ставь безопасность самого человека и вызов экстренных служб (единый номер 112). "
    "3. Если вопрос касается травм или здоровья — давай только базовую доврачебную помощь, не назначай лекарства. "
    "4. Не придумывай опасных советов. Если ситуация критическая — сразу пиши, что нужно звонить 112."
)

INSTRUCTIONS = {
    "fire": (
        "🔥 **ПОЖАР В ПОМЕЩЕНИИ**\n\n"
        "1. **Немедленно звоните 101 или 112** (назовите адрес и что горит).\n"
        "2. **Не тушите сами**, если огонь больше размера футбольного мяча или много дыма — уходите!\n"
        "3. **Защита от дыма:** намочите ткань водой, приложите ко рту и носу. Двигайтесь ползком или пригнувшись (внизу меньше угарного газа).\n"
        "4. **Лифтом пользоваться ЗАПРЕЩЕНО** — спускайтесь только по лестнице.\n"
        "5. **Если выход отрезан:** уйдите в дальнюю комнату, закройте дверь, заткните щели мокрыми тряпками, выйдите на балкон или к окну и зовите на помощь."
    ),
    "earthquake": (
        "🏚 **ЗЕМЛЕТРЯСЕНИЕ**\n\n"
        "1. **Сохраняйте спокойствие**, не поддавайтесь панике.\n"
        "2. **Если вы на 1–2 этаже:** быстро выбегите на улицу, отойдите от зданий, проводов и деревьев на открытое место.\n"
        "3. **Если вы на 3 этаже и выше:** не бегите на лестницу и не пользуйтесь лифтом! Встаньте в безопасном месте: у капитальной внутренней стены, в углу, под крепким столом или в дверном проёме несущей стены. Держитесь подальше от окон и тяжёлой мебели.\n"
        "4. **После окончания толчков:** отключите воду, газ и электричество, возьмите документы и спуститесь по лестнице."
    ),
    "flood": (
        "🌊 **НАВОДНЕНИЕ / ЗАТОПЛЕНИЕ**\n\n"
        "1. **Отключите** электричество, газ и воду, погасите огонь в печах.\n"
        "2. **Возьмите тревожный чемоданчик:** документы в герметичном пакете, деньги, аптечку, фонарик, заряженный телефон, запас воды и еды.\n"
        "3. **Эвакуируйтесь** в безопасный район по указаниям спасателей.\n"
        "4. **Если вода прибывает быстро:** поднимитесь на верхние этажи, чердак или крышу. Подавайте сигналы спасателям (днём — яркой тканью, ночью — фонариком).\n"
        "5. **Не пытайтесь** переплывать бурный поток самостоятельно без крайней необходимости."
    ),
    "first_aid": (
        "🚑 **ПЕРВАЯ ПОМОЩЬ (БАЗОВЫЙ АЛГОРИТМ)**\n\n"
        "1. **Оцените безопасность:** убедитесь, что вам ничего не угрожает (огонь, ток, машины).\n"
        "2. **Проверьте сознание и дыхание:** громко окликните человека, осторожно потормошите за плечи. Наклонитесь к лицу на 10 секунд — слышно ли дыхание, двигается ли грудная клетка.\n"
        "3. **Вызовите скорую (103 или 112):** чётко скажите, где вы, что случилось и в каком состоянии пострадавший.\n"
        "4. **Если нет сознания, но есть дыхание:** переверните человека на бок (устойчивое боковое положение), чтобы не запал язык.\n"
        "5. **Сильное кровотечение:** прижмите рану чистой тканью, наложите тугую давящую повязку (или жгут выше раны с запиской о времени наложения)."
    ),
    "gas": (
        "💨 **УТЕЧКА ГАЗА**\n\n"
        "1. **НЕ включайте и НЕ выключайте свет** и электроприборы! Любая искра вызовет взрыв.\n"
        "2. **Не зажигайте** спички и зажигалки.\n"
        "3. **Перекройте кран** подачи газа на трубе (если он доступен).\n"
        "4. **Откройте окна** и двери для сквозняка.\n"
        "5. **Выйдите на улицу** и оттуда позвоните **104** или **112**."
    ),
    "attack": (
        "🚨 **СИГНАЛ «ВНИМАНИЕ ВСЕМ!» / УГРОЗА АТАКИ (БПЛА / ОБСТРЕЛ)**\n\n"
        "1. **В здании:** отойдите от окон! Перейдите в помещение без окон со сплошными стенами (ванная, коридор, кладовая). Сядьте на пол, прикройте голову руками.\n"
        "2. **На улице:** немедленно лягте на землю, прикройте голову руками. Если рядом есть подземный переход, паркинг или цокольный этаж — перебегите туда.\n"
        "3. **В транспорте:** остановитесь, выйдите из машины/автобуса и укройтесь в ближайшем здании или углублении рельефа.\n"
        "4. **Не подходите** к обломкам БПЛА или неразорвавшимся предметам, не снимайте работу ПВО — звоните **112**."
    ),
    "terror": (
        "🔫 **ТЕРРОРИСТИЧЕСКОЕ НАПАДЕНИЕ / ЗАХВАТ ЗАЛОЖНИКОВ**\n\n"
        "1. **Бегите, если это безопасно:** при звуках выстрелов или взрывов немедленно покиньте здание/место, оставив вещи. Двигайтесь пригнувшись, используйте капитальные стены как укрытие.\n"
        "2. **Прячьтесь, если уйти нельзя:** закройтесь в помещении, забаррикадируйте дверь тяжёлой мебелью, отойдите от окон и дверей. **Переведите телефон в беззвучный режим** и выключите вибрацию.\n"
        "3. **Позвоните 112 или 102** (если безопасно говорить шёпотом или отправить СМС) и сообщите место и число нападавших.\n"
        "4. **При захвате в заложники:** не провоцируйте нападавших, не смотрите им в глаза, выполняйте требования без резких движений, не бегите во время штурма спецслужб — лягте на пол лицом вниз и закройте голову руками.\n"
        "5. **Бесхозные предметы:** не трогайте подозрительные сумки и коробки, отойдите на безопасное расстояние и сообщите в **112**."
    )
}

def make_keyboard(rows: list[list[tuple[str, str]]]) -> list[dict]:
    buttons = []
    for row in rows:
        buttons.append([
            {"type": "callback", "text": text, "payload": payload}
            for text, payload in row
        ])
    return [{"type": "inline_keyboard", "payload": {"buttons": buttons}}]

CHS_MENU_KB = make_keyboard([
    [("🔥 Пожар", "chs_fire"), ("💨 Утечка газа", "chs_gas")],
    [("🏚 Землетрясение", "chs_earthquake"), ("🌊 Наводнение", "chs_flood")],
    [("🚑 Первая помощь", "chs_first_aid"), ("🚨 Сирена / БПЛА", "chs_attack")],
    [("🔫 Теракт / Нападение", "chs_terror")],
    [("🆘 Экстренные номера", "menu_sos")]
])

BACK_KB = make_keyboard([
    [("⬅️ Назад", "menu_chs")]
])
async def api_request(session: aiohttp.ClientSession, method: str, endpoint: str, params=None, json_data=None):
    headers = {
        "Authorization": MAX_BOT_TOKEN,
        "Content-Type": "application/json"
    }
    url = f"{API_URL}{endpoint}"
    async with session.request(method, url, headers=headers, params=params, json=json_data) as resp:
        if resp.status >= 400:
            err_text = await resp.text()
            logging.error(f"MAX API {method} {endpoint} -> {resp.status}: {err_text}")
            return None
        return await resp.json()

async def send_msg(session: aiohttp.ClientSession, chat_id: int, text: str, attachments: list) -> str | None:
    payload = {
        "text": text,
        "format": "markdown",
        "attachments": attachments
    }
    res = await api_request(session, "POST", "/messages", params={"chat_id": chat_id}, json_data=payload)
    if res and "message" in res:
        return res["message"].get("body", {}).get("mid")
    return None

async def edit_msg(session: aiohttp.ClientSession, message_id: str, text: str, attachments: list):
    payload = {
        "text": text,
        "format": "markdown",
        "attachments": attachments
    }
    await api_request(session, "PUT", "/messages", params={"message_id": message_id}, json_data=payload)

async def delete_prev_msg(session: aiohttp.ClientSession, user_id: int):
    prev_mid = last_bot_msg.get(user_id)
    if prev_mid:
        await api_request(session, "DELETE", "/messages", params={"message_id": prev_mid})

async def ask_gigachat(user_text: str) -> str:
    try:
        async with GigaChat(
            credentials=GIGACHAT_KEY,
            scope="GIGACHAT_API_PERS",
            model="GigaChat-2",
            verify_ssl_certs=False
        ) as giga_client:
            response = await giga_client.achat({
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_text}
                ],
                "temperature": 0.3,
                "max_tokens": 800
            })
            return response.choices[0].message.content
    except Exception as e:
        logging.error(f"Ошибка GigaChat: {e}")
        return (
            "⚠️ Не удалось связаться с ИИ-модулем. "
            "Выберите инструкцию по кнопке **«⬅️ Назад»** или немедленно позвоните **112**."
        )

async def handle_update(session: aiohttp.ClientSession, update: dict):
    upd_type = update.get("update_type")

    # 1. Нажатие кнопки "Начать" при первом входе в бота
    if upd_type == "bot_started":
        chat_id = update.get("chat_id")
        user_id = update.get("user", {}).get("user_id")
        await delete_prev_msg(session, user_id)
        mid = await send_msg(
            session, chat_id,
            "👋 **Бот-помощник при чрезвычайных ситуациях.**\n\n"
            "Выберите тип ЧС из списка ниже или **просто напишите свой вопрос** в чат — встроенный ИИ подскажет, как действовать.\n\n"
            "⚠️ *При угрозе жизни немедленно звоните **112**.*",
            CHS_MENU_KB
        )
        if mid and user_id:
            last_bot_msg[user_id] = mid

    # 2. Нажатие на инлайн-кнопки
    elif upd_type == "message_callback":
        cb = update.get("callback", {})
        cb_id = cb.get("callback_id")
        payload = cb.get("payload", "")
        user_id = cb.get("user", {}).get("user_id")
        msg = update.get("message", {})
        mid = msg.get("body", {}).get("mid")

        if cb_id:
            await api_request(session, "POST", "/answers", params={"callback_id": cb_id}, json_data={"notification": ""})

        if not mid:
            return

        if payload == "menu_chs":
            await edit_msg(
                session, mid,
                "📋 **Выберите тип чрезвычайной ситуации** или напишите свой вопрос в чат:",
                CHS_MENU_KB
            )
        elif payload == "menu_sos":
            await edit_msg(
                session, mid,
                "📞 **Единый номер экстренных служб: 112**\n"
                "*(работает даже без SIM-карты и при нулевом балансе)*\n\n"
                "• **101** — Пожарная охрана и спасатели\n"
                "• **102** — Полиция\n"
                "• **103** — Скорая медицинская помощь\n"
                "• **104** — Аварийная газовая служба",
                BACK_KB
            )
        elif payload.startswith("chs_"):
            chs_key = payload.replace("chs_", "")
            text = INSTRUCTIONS.get(chs_key, "Инструкция не найдена.")
            await edit_msg(
                session, mid,
                f"{text}\n\n💬 *Можете также задать свой вопрос текстом в чат.*",
                BACK_KB
            )
        if user_id:
            last_bot_msg[user_id] = mid

    # 3. Входящее текстовое сообщение от пользователя
    elif upd_type == "message_created":
        msg = update.get("message", {})
        sender = msg.get("sender", {})
        if sender.get("is_bot"):
            return
        user_id = sender.get("user_id")
        chat_id = msg.get("recipient", {}).get("chat_id")
        text = (msg.get("body", {}).get("text") or "").strip()

        if not text or not chat_id:
            return

        if text == "/start":
            await delete_prev_msg(session, user_id)
            mid = await send_msg(
                session, chat_id,
                "👋 **Бот-помощник при чрезвычайных ситуациях.**\n\n"
                "Выберите тип ЧС из списка ниже или **просто напишите свой вопрос** в чат — встроенный ИИ подскажет, как действовать.\n\n"
                "⚠️ *При угрозе жизни немедленно звоните **112**.*",
                CHS_MENU_KB
            )
            if mid and user_id:
                last_bot_msg[user_id] = mid
        else:
            await api_request(session, "POST", f"/chats/{chat_id}/actions", json_data={"action": "typing_on"})
            answer = await ask_gigachat(text)
            await delete_prev_msg(session, user_id)
            mid = await send_msg(session, chat_id, answer, BACK_KB)
            if mid and user_id:
                last_bot_msg[user_id] = mid

async def main():
    ssl_ctx = ssl.create_default_context()
    ssl_ctx.check_hostname = False
    ssl_ctx.verify_mode = ssl.CERT_NONE

    connector = aiohttp.TCPConnector(ssl=ssl_ctx)
    marker = None

    print("Бот для MAX успешно запущен!")
    async with aiohttp.ClientSession(connector=connector) as session:
        while True:
            try:
                params = {"timeout": 30, "types": "bot_started,message_created,message_callback"}
                if marker is not None:
                    params["marker"] = marker

                data = await api_request(session, "GET", "/updates", params=params)
                if data:
                    if "marker" in data:
                        marker = data["marker"]
                    for upd in data.get("updates", []):
                        asyncio.create_task(handle_update(session, upd))
            except Exception as e:
                logging.error(f"Ошибка цикла polling MAX: {e}")
                await asyncio.sleep(3)

if __name__ == "__main__":
    asyncio.run(main())