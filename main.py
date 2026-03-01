import logging
import asyncio
import time
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler, filters,
    ContextTypes, CallbackQueryHandler, ConversationHandler
)
import config
import database as db

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

# ----------------- Yordamchi funksiyalar -----------------
async def is_subscribed(user_id, channel, context):
    try:
        member = await context.bot.get_chat_member(chat_id=channel, user_id=user_id)
        return member.status in ['member', 'administrator', 'creator']
    except:
        return False

async def check_channels(user_id, context):
    for ch in config.REQUIRED_CHANNELS:
        if not await is_subscribed(user_id, ch, context):
            return False
    return True

# ----------------- Anime kodini qayta ishlash (asosiy mantiq) -----------------
async def process_code(user_id, code, context, message=None, query=None):
    movie = await db.get_movie(code)
    if not movie:
        if message:
            await message.reply_text("❌ Bunday anime kodi mavjud emas.")
        elif query:
            await query.message.reply_text("❌ Bunday anime kodi mavjud emas.")
        return

    # indekslar: 0-id,1-code,2-file_id,3-poster,4-title,5-episodes,6-country,7-language,8-year,9-genre,10-views,11-created_at
    file_id, poster, title, episodes, country, language, year, genre = movie[2], movie[3], movie[4], movie[5], movie[6], movie[7], movie[8], movie[9]
    caption = (
        f"🎬 *Nomi:* {title}\n"
        f"🎥 *Qismi:* {episodes}\n"
        f"🌍 *Davlat:* {country}\n"
        f"🇺🇿 *Tili:* {language}\n"
        f"📆 *Yili:* {year}\n"
        f"🎞 *Janri:* {genre}"
    )

    if await db.check_premium(user_id):
        await db.increment_views(code)
        if message:
            await message.reply_video(file_id, caption=caption, parse_mode='Markdown')
        elif query:
            await query.message.reply_video(file_id, caption=caption, parse_mode='Markdown')
        return

    if await check_channels(user_id, context):
        await db.increment_views(code)
        if message:
            await message.reply_video(file_id, caption=caption, parse_mode='Markdown')
        elif query:
            await query.message.reply_video(file_id, caption=caption, parse_mode='Markdown')
    else:
        keyboard = [
            [InlineKeyboardButton("📢 Kanalga o‘tish", url=f"https://t.me/{config.REQUIRED_CHANNELS[0].lstrip('@')}")],
            [InlineKeyboardButton("✅ Obuna bo‘ldim", callback_data=f"check_sub:{code}")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        text = "❗️ Anime olish uchun quyidagi kanalga obuna bo‘ling:"
        if message:
            await message.reply_text(text, reply_markup=reply_markup)
        elif query:
            await query.message.reply_text(text, reply_markup=reply_markup)

# ----------------- /start (parametr bilan) -----------------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    await db.add_user(user.id, user.username, user.full_name)

    if context.args:
        code = context.args[0]
        await process_code(user.id, code, context, message=update.message)
        return

    text = (
        f"👋 *Assalomu alaykum, {user.first_name}!*\n\n"
        "🎌 *Anime Bot* ga xush kelibsiz!\n\n"
        "🔍 *Anime qidirish:* oddiygina anime kodini yuboring.\n"
        "🌟 *Anime Premium:* /buy yoki /premium\n\n"
        "Quyidagi kanalga obuna bo'lishni unutmang:"
    )
    if config.REQUIRED_CHANNELS:
        btn = InlineKeyboardButton("📢 Kanalga obuna bo‘lish", url=f"https://t.me/{config.REQUIRED_CHANNELS[0].lstrip('@')}")
        reply_markup = InlineKeyboardMarkup([[btn]])
    else:
        reply_markup = None
    await update.message.reply_text(text, parse_mode='Markdown', reply_markup=reply_markup)

# ----------------- /premium -----------------
async def premium_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    price = await db.get_setting('monthly_price', config.DEFAULT_MONTHLY_PRICE)
    text = (
        "✨ *ANIME PREMIUM AFZALLIKLARI* ✨\n\n"
        "✅ *Kanallarga obuna bo‘lmasdan* anime yuklab olish\n"
        "✅ *Reklamalarsiz* tez va qulay foydalanish\n"
        "✅ *Yangi anime* birinchi bo‘lib ko‘rish\n\n"
        f"💳 *Oylik to‘lov:* {price} so‘m\n"
        "⏳ *Muddati:* 30 kun\n\n"
        "Premium sotib olish uchun /buy"
    )
    await update.message.reply_text(text, parse_mode='Markdown')

# ----------------- /buy -----------------
async def buy(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    price = await db.get_setting('monthly_price', config.DEFAULT_MONTHLY_PRICE)
    card = await db.get_setting('card_number', config.DEFAULT_CARD_NUMBER)
    holder = await db.get_setting('card_holder', config.DEFAULT_CARD_HOLDER)
    payment_id = await db.add_payment(user_id, price)
    text = (
        f"💳 *ANIME PREMIUM SOTIB OLISH* – {price} so‘m\n\n"
        f"📌 *Karta:* `{card}`\n"
        f"📌 *Karta egasi:* {holder}\n\n"
        "To‘lovni amalga oshirgach, quyidagi tugmani bosing. Admin tekshirib, sizga Premium faollashtirib beradi."
    )
    keyboard = [[InlineKeyboardButton("✅ To‘ladim", callback_data=f"confirm_payment:{payment_id}")]]
    await update.message.reply_text(text, parse_mode='Markdown', reply_markup=InlineKeyboardMarkup(keyboard))

# ----------------- To‘lovni tasdiqlash (foydalanuvchi) -----------------
async def payment_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data.split(':')
    if data[0] != "confirm_payment":
        return
    payment_id = int(data[1])
    user = query.from_user
    price = await db.get_setting('monthly_price', config.DEFAULT_MONTHLY_PRICE)
    keyboard = [
        [InlineKeyboardButton("✅ Tasdiqlash (30 kun)", callback_data=f"confirm_payment_admin:{payment_id}:{user.id}:30")],
        [InlineKeyboardButton("❌ Rad etish", callback_data=f"reject_payment:{payment_id}")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    text = (
        f"🔔 *Yangi Premium so‘rovi*\n"
        f"👤 *Foydalanuvchi:* {user.full_name} (@{user.username})\n"
        f"🆔 *ID:* {user.id}\n"
        f"🧾 *To‘lov ID:* {payment_id}\n"
        f"💰 *Summa:* {price} so‘m"
    )
    for admin_id in config.ADMIN_IDS:
        try:
            await context.bot.send_message(admin_id, text, parse_mode='Markdown', reply_markup=reply_markup)
        except Exception as e:
            logger.error(f"Admin {admin_id} ga xabar yuborilmadi: {e}")
    await query.edit_message_text("✅ So‘rovingiz adminga yuborildi. Tez orada Premium faollashtiriladi.")

# ----------------- Admin tasdiqlash tugmalari -----------------
async def confirm_payment_admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if query.from_user.id not in config.ADMIN_IDS:
        await query.message.reply_text("Siz admin emassiz.")
        return
    data = query.data.split(':')
    if data[0] != "confirm_payment_admin":
        return
    payment_id = int(data[1])
    user_id = int(data[2])
    days = int(data[3])
    new_until = await db.set_premium(user_id, days)
    await db.confirm_payment(payment_id)
    try:
        await context.bot.send_message(
            user_id,
            f"🎉 *Anime Premium faollashtirildi!*\n\nSizga {days} kunlik Premium berildi.\nYangi muddat: {datetime.fromtimestamp(new_until).strftime('%Y-%m-%d')}",
            parse_mode='Markdown'
        )
    except Exception as e:
        logger.error(f"Xabar yuborishda xatolik: {e}")
    await query.message.edit_text(query.message.text + "\n\n✅ Premium tasdiqlandi.")

async def reject_payment_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if query.from_user.id not in config.ADMIN_IDS:
        return
    data = query.data.split(':')
    if data[0] != "reject_payment":
        return
    payment_id = int(data[1])
    await query.message.edit_text(query.message.text + "\n\n❌ To‘lov rad etildi.")

# ----------------- /status -----------------
async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    remaining = await db.premium_remaining(user_id)
    is_premium = await db.check_premium(user_id)
    status_text = "🌟 *Premium foydalanuvchi*" if is_premium else "👤 *Oddiy foydalanuvchi*"
    text = f"📊 *Holatingiz:* {status_text}\n⏳ *Qolgan muddat:* {remaining}"
    await update.message.reply_text(text, parse_mode='Markdown')

# ----------------- Anime kodini qayta ishlash (oddiy xabar) -----------------
async def handle_code(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    code = update.message.text.strip()
    await process_code(user_id, code, context, message=update.message)

# ----------------- "Obuna bo‘ldim" tugmasi -----------------
async def check_sub_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data.split(':')
    if data[0] != "check_sub":
        return
    code = data[1]
    user_id = query.from_user.id
    if await check_channels(user_id, context):
        await process_code(user_id, code, context, query=query)
        await query.message.delete()
    else:
        await query.message.reply_text("❌ Hali ham obuna bo‘lmagansiz. Iltimos, kanalga a’zo bo‘ling va qayta urinib ko‘ring.")

# ----------------- Rasm (chek) yuborilganda -----------------
async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    for admin_id in config.ADMIN_IDS:
        try:
            await context.bot.forward_message(admin_id, user.id, update.message.message_id)
        except Exception as e:
            logger.error(f"Admin {admin_id} ga forward xatosi: {e}")
    price = await db.get_setting('monthly_price', config.DEFAULT_MONTHLY_PRICE)
    payment_id = await db.add_payment(user.id, price)
    keyboard = [
        [InlineKeyboardButton("✅ Tasdiqlash (30 kun)", callback_data=f"confirm_payment_admin:{payment_id}:{user.id}:30")],
        [InlineKeyboardButton("❌ Rad etish", callback_data=f"reject_payment:{payment_id}")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    text = f"👤 *Foydalanuvchi:* {user.full_name} (@{user.username})\n🆔 ID: {user.id}\n📸 Chek rasmi yubordi.\n🧾 To‘lov ID: {payment_id}"
    for admin_id in config.ADMIN_IDS:
        try:
            await context.bot.send_message(admin_id, text, parse_mode='Markdown', reply_markup=reply_markup)
        except Exception as e:
            logger.error(f"Admin {admin_id} ga xabar xatosi: {e}")
    await update.message.reply_text("✅ Chek adminga yuborildi. Tez orada Premium faollashtiriladi.")

# ----------------- Admin buyruqlari -----------------
async def admin_add_premium(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in config.ADMIN_IDS:
        return
    try:
        user_id = int(context.args[0])
        days = int(context.args[1])
    except:
        await update.message.reply_text("❌ /add_premium <user_id> <kun>")
        return
    new_until = await db.set_premium(user_id, days)
    await update.message.reply_text(f"✅ Foydalanuvchi {user_id} ga {days} kun Premium berildi.")
    try:
        await context.bot.send_message(
            user_id,
            f"🎉 *Anime Premium faollashtirildi!*\n\nSizga {days} kunlik Premium berildi.\nYangi muddat: {datetime.fromtimestamp(new_until).strftime('%Y-%m-%d')}",
            parse_mode='Markdown'
        )
    except Exception as e:
        logger.error(f"Xabar yuborishda xatolik: {e}")

async def admin_set_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in config.ADMIN_IDS:
        return
    try:
        price = int(context.args[0])
    except:
        await update.message.reply_text("❌ /set_price <yangi_narx>")
        return
    await db.set_setting('monthly_price', str(price))
    await update.message.reply_text(f"✅ Oylik narx {price} so‘m qilib belgilandi.")

async def admin_set_card(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in config.ADMIN_IDS:
        return
    if len(context.args) < 2:
        await update.message.reply_text("❌ /set_card <karta> <ega_ismi>")
        return
    card = context.args[0]
    holder = ' '.join(context.args[1:])
    await db.set_setting('card_number', card)
    await db.set_setting('card_holder', holder)
    await update.message.reply_text(f"✅ Karta ma'lumotlari yangilandi:\n{card}\n{holder}")

async def admin_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in config.ADMIN_IDS:
        return
    async with aiosqlite.connect(config.DB_PATH) as conn:
        async with conn.execute('SELECT COUNT(*) FROM users') as cur:
            total_users = (await cur.fetchone())[0]
        async with conn.execute('SELECT COUNT(*) FROM users WHERE premium_until > ?', (int(time.time()),)) as cur:
            premium_users = (await cur.fetchone())[0]
        async with conn.execute('SELECT COUNT(*) FROM movies') as cur:
            total_anime = (await cur.fetchone())[0]
        async with conn.execute('SELECT SUM(views) FROM movies') as cur:
            total_views = (await cur.fetchone())[0] or 0
    text = (
        f"📊 *ANIME BOT STATISTIKASI*\n\n"
        f"👥 *Jami foydalanuvchilar:* {total_users}\n"
        f"🌟 *Premium foydalanuvchilar:* {premium_users}\n"
        f"🎬 *Anime soni:* {total_anime}\n"
        f"👀 *Ko‘rishlar soni:* {total_views}"
    )
    await update.message.reply_text(text, parse_mode='Markdown')

async def admin_list_movies(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in config.ADMIN_IDS:
        return
    movies = await db.list_movies()
    if not movies:
        await update.message.reply_text("Hali anime qo‘shilmagan.")
        return
    text = "🎬 *ANIME RO‘YXATI:*\n\n"
    for code, title, views in movies:
        text += f"🔹 *Kod:* `{code}` | 👀 {views} | {title or '—'}\n"
    await update.message.reply_text(text, parse_mode='Markdown')

async def admin_delete_movie(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in config.ADMIN_IDS:
        return
    try:
        code = context.args[0]
    except:
        await update.message.reply_text("❌ /del_movie <kod>")
        return
    await db.delete_movie(code)
    await update.message.reply_text(f"✅ `{code}` kodli anime o‘chirildi.", parse_mode='Markdown')

# ----------------- Anime qo‘shish (interaktiv) + poster -----------------
ASK_CODE, ASK_TITLE, ASK_EPISODES, ASK_COUNTRY, ASK_LANG, ASK_YEAR, ASK_GENRE, ASK_POSTER, ASK_VIDEO = range(9)

async def admin_add_movie_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in config.ADMIN_IDS:
        return ConversationHandler.END
    await update.message.reply_text("Yangi anime qo‘shish. Anime kodini yuboring (masalan: `naruto1`):", parse_mode='Markdown')
    return ASK_CODE

async def admin_add_movie_code(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['code'] = update.message.text.strip()
    await update.message.reply_text("Endi anime nomini yuboring:")
    return ASK_TITLE

async def admin_add_movie_title(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['title'] = update.message.text.strip()
    await update.message.reply_text("Nechi qismli? (masalan: 12/12 yoki 24):")
    return ASK_EPISODES

async def admin_add_movie_episodes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['episodes'] = update.message.text.strip()
    await update.message.reply_text("Qaysi davlat animesi? (masalan: Yaponiya):")
    return ASK_COUNTRY

async def admin_add_movie_country(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['country'] = update.message.text.strip()
    await update.message.reply_text("Tili: (masalan: Oʻzbek tilida):")
    return ASK_LANG

async def admin_add_movie_lang(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['language'] = update.message.text.strip()
    await update.message.reply_text("Yili: (masalan: 2025):")
    return ASK_YEAR

async def admin_add_movie_year(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['year'] = update.message.text.strip()
    await update.message.reply_text("Janri: (masalan: Fantastika, Sarguzasht):")
    return ASK_GENRE

async def admin_add_movie_genre(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data['genre'] = update.message.text.strip()
    await update.message.reply_text("Endi anime posterini (rasm) yuboring (rasm sifatida):")
    return ASK_POSTER

async def admin_add_movie_poster(update: Update, context: ContextTypes.DEFAULT_TYPE):
    photo = update.message.photo
    if not photo:
        await update.message.reply_text("Iltimos, rasm yuboring.")
        return ASK_POSTER
    # eng katta o‘lchamdagi rasmni olamiz
    poster_file_id = photo[-1].file_id
    context.user_data['poster'] = poster_file_id
    await update.message.reply_text("Endi anime videosini yuboring (video fayl sifatida):")
    return ASK_VIDEO

async def admin_add_movie_video(update: Update, context: ContextTypes.DEFAULT_TYPE):
    video = update.message.video
    if not video:
        await update.message.reply_text("Iltimos, video fayl yuboring.")
        return ASK_VIDEO
    file_id = video.file_id
    code = context.user_data['code']
    title = context.user_data['title']
    episodes = context.user_data['episodes']
    country = context.user_data['country']
    language = context.user_data['language']
    year = context.user_data['year']
    genre = context.user_data['genre']
    poster = context.user_data.get('poster', None)  # poster bo'lmasa None

    success = await db.add_movie(code, file_id, poster, title, episodes, country, language, year, genre)
    if success:
        await update.message.reply_text(f"✅ Anime qo‘shildi! Kodi: `{code}`", parse_mode='Markdown')

        # Kanalga post yuborish (agar poster bo'lsa rasm bilan, bo'lmasa matn bilan)
        try:
            channel = config.REQUIRED_CHANNELS[0]
            bot_username = context.bot.username
            post_text = (
                f"🎬 *Yangi anime qo'shildi!*\n\n"
                f"*Nomi:* {title}\n"
                f"*Qismi:* {episodes}\n"
                f"*Davlat:* {country}\n"
                f"*Tili:* {language}\n"
                f"*Yili:* {year}\n"
                f"*Janri:* {genre}\n\n"
                f"👇 Tomosha qilish uchun tugmani bosing"
            )
            keyboard = InlineKeyboardMarkup([[
                InlineKeyboardButton("🎬 Tomosha qilish", url=f"https://t.me/{bot_username}?start={code}")
            ]])
            if poster:
                await context.bot.send_photo(chat_id=channel, photo=poster, caption=post_text, parse_mode='Markdown', reply_markup=keyboard)
            else:
                await context.bot.send_message(chat_id=channel, text=post_text, parse_mode='Markdown', reply_markup=keyboard)
        except Exception as e:
            logger.error(f"Kanalga post yuborishda xatolik: {e}")
            await update.message.reply_text("⚠️ Anime bazaga qo‘shildi, lekin kanalga post yuborishda muammo yuz berdi.")
    else:
        await update.message.reply_text("❌ Bunday kod allaqachon mavjud. Boshqa kod tanlang.")
    return ConversationHandler.END

async def admin_add_movie_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Bekor qilindi.")
    return ConversationHandler.END

# ----------------- Broadcast (oddiy) -----------------
async def admin_broadcast(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in config.ADMIN_IDS:
        return
    await update.message.reply_text("📢 Broadcast funksiyasi hali to‘liq emas. Iltimos, qo‘lda xabar yuboring.")

# ----------------- Xatolik handleri -----------------
async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    logger.error(msg="Exception while handling an update:", exc_info=context.error)

# ----------------- Asosiy -----------------
def main():
    asyncio.run(db.init_db())
    app = Application.builder().token(config.BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("premium", premium_info))
    app.add_handler(CommandHandler("buy", buy))
    app.add_handler(CommandHandler("status", status))

    app.add_handler(CommandHandler("add_premium", admin_add_premium))
    app.add_handler(CommandHandler("set_price", admin_set_price))
    app.add_handler(CommandHandler("set_card", admin_set_card))
    app.add_handler(CommandHandler("stats", admin_stats))
    app.add_handler(CommandHandler("movies", admin_list_movies))
    app.add_handler(CommandHandler("del_movie", admin_delete_movie))
    app.add_handler(CommandHandler("broadcast", admin_broadcast))

    conv_handler = ConversationHandler(
        entry_points=[CommandHandler('add_movie', admin_add_movie_start)],
        states={
            ASK_CODE: [MessageHandler(filters.TEXT & ~filters.COMMAND, admin_add_movie_code)],
            ASK_TITLE: [MessageHandler(filters.TEXT & ~filters.COMMAND, admin_add_movie_title)],
            ASK_EPISODES: [MessageHandler(filters.TEXT & ~filters.COMMAND, admin_add_movie_episodes)],
            ASK_COUNTRY: [MessageHandler(filters.TEXT & ~filters.COMMAND, admin_add_movie_country)],
            ASK_LANG: [MessageHandler(filters.TEXT & ~filters.COMMAND, admin_add_movie_lang)],
            ASK_YEAR: [MessageHandler(filters.TEXT & ~filters.COMMAND, admin_add_movie_year)],
            ASK_GENRE: [MessageHandler(filters.TEXT & ~filters.COMMAND, admin_add_movie_genre)],
            ASK_POSTER: [MessageHandler(filters.PHOTO, admin_add_movie_poster)],
            ASK_VIDEO: [MessageHandler(filters.VIDEO, admin_add_movie_video)],
        },
        fallbacks=[CommandHandler('cancel', admin_add_movie_cancel)],
    )
    app.add_handler(conv_handler)

    app.add_handler(CallbackQueryHandler(payment_callback, pattern="^confirm_payment:"))
    app.add_handler(CallbackQueryHandler(confirm_payment_admin_callback, pattern="^confirm_payment_admin:"))
    app.add_handler(CallbackQueryHandler(reject_payment_callback, pattern="^reject_payment:"))
    app.add_handler(CallbackQueryHandler(check_sub_callback, pattern="^check_sub:"))

    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_code))

    app.add_error_handler(error_handler)

    logger.info("Anime Bot ishga tushdi...")
    app.run_polling()

if __name__ == "__main__":
    main()