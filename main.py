import os
import uuid
import sqlite3
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Updater, CommandHandler, CallbackQueryHandler, MessageHandler, Filters, CallbackContext
import schedule
import time
import threading

# دریافت مقادیر از Secret Keys
OWNER_ID = int(os.environ['OWNER_ID'])
CHANNEL_ID = int(os.environ['CHANNEL_ID'])
TOKEN = os.environ['TELEGRAM_TOKEN']

# اتصال به دیتابیس SQLite
conn = sqlite3.connect('bot.db', check_same_thread=False)
cursor = conn.cursor()
cursor.execute('''CREATE TABLE IF NOT EXISTS scheduled_posts
                  (id INTEGER PRIMARY KEY, post_text TEXT, post_time TEXT)''')
cursor.execute('''CREATE TABLE IF NOT EXISTS uploads
                  (id TEXT PRIMARY KEY, content TEXT, content_type TEXT)''')
conn.commit()

def send_scheduled_posts():
    while True:
        schedule.run_pending()
        time.sleep(1)

def send_post_job(post_text, post_time, context: CallbackContext):
    context.bot.send_message(chat_id=CHANNEL_ID, text=post_text)
    cursor.execute("DELETE FROM scheduled_posts WHERE post_time=?", (post_time,))
    conn.commit()

def main_menu(update: Update, context: CallbackContext):
    keyboard = [
        [InlineKeyboardButton("📅 زمان‌بندی پست", callback_data='schedule_post')],
        [InlineKeyboardButton("📤 آپلود محتوا", callback_data='upload_content')],
        [InlineKeyboardButton("🔗 مشاهده لینک‌ها", callback_data='list_uploads')]
    ]
    update.message.reply_text("🎧 منوی مدیریت:", reply_markup=InlineKeyboardMarkup(keyboard))

def button_handler(update: Update, context: CallbackContext):
    query = update.callback_query
    query.answer()
    data = query.data

    if data == 'schedule_post':
        query.message.reply_text('📝 متن پست رو بفرست:')
        context.user_data['step'] = 'schedule_post_text'
    elif data == 'upload_content':
        query.message.reply_text('🗂 فایل یا متن رو بفرست:')
        context.user_data['step'] = 'upload_content'
    elif data == 'list_uploads':
        cursor.execute("SELECT id FROM uploads")
        uploads = cursor.fetchall()
        if uploads:
            msg = "📋 لینک‌های آپلود شده:\n"
            for upload in uploads:
                link = f"https://t.me/{context.bot.username}?start={upload[0]}"
                msg += f"🔗 {link}\n"
            query.message.reply_text(msg)
        else:
            query.message.reply_text("⚠️ موردی یافت نشد.")

def message_handler(update: Update, context: CallbackContext):
    user_id = update.message.from_user.id
    if user_id != OWNER_ID:
        update.message.reply_text("⛔ دسترسی نداری.")
        return

    step = context.user_data.get('step')
    if step == 'schedule_post_text':
        context.user_data['post_text'] = update.message.text
        update.message.reply_text('🕒 زمان ارسال (YYYY-MM-DD HH:MM):')
        context.user_data['step'] = 'schedule_post_time'
    elif step == 'schedule_post_time':
        post_time = update.message.text
        post_text = context.user_data['post_text']
        try:
            datetime.strptime(post_time, '%Y-%m-%d %H:%M')
            cursor.execute("INSERT INTO scheduled_posts (post_text, post_time) VALUES (?, ?)", (post_text, post_time))
            conn.commit()
            schedule.every().day.at(post_time.split(' ')[1]).do(send_post_job, post_text, post_time, context)
            update.message.reply_text("✅ پست با موفقیت زمان‌بندی شد!")
        except ValueError:
            update.message.reply_text("❌ فرمت زمان اشتباهه.")
        context.user_data['step'] = None
    elif step == 'upload_content':
        content = update.message.text or update.message.document.file_id
        content_type = 'text' if update.message.text else 'file'
        upload_id = str(uuid.uuid4())
        cursor.execute("INSERT INTO uploads (id, content, content_type) VALUES (?, ?, ?)", (upload_id, content, content_type))
        conn.commit()
        link = f"https://t.me/{context.bot.username}?start={upload_id}"
        update.message.reply_text(f"✅ لینک فایل: {link}")
        context.user_data['step'] = None

def start(update: Update, context: CallbackContext):
    user_id = update.message.from_user.id
    if user_id == OWNER_ID:
        main_menu(update, context)
    else:
        member = context.bot.get_chat_member(CHANNEL_ID, user_id)
        if member.status in ['member', 'administrator', 'creator']:
            args = context.args
            if args:
                upload_id = args[0]
                cursor.execute("SELECT content, content_type FROM uploads WHERE id=?", (upload_id,))
                result = cursor.fetchone()
                if result:
                    content, content_type = result
                    if content_type == 'text':
                        update.message.reply_text(content)
                    else:
                        update.message.reply_document(content)
                else:
                    update.message.reply_text("❗ محتوا پیدا نشد.")
            else:
                update.message.reply_text("🎶 به ربات موزیک خوش اومدی!")
        else:
            update.message.reply_text("📢 اول باید عضو کانال بشی!")

def main():
    updater = Updater(TOKEN, use_context=True)
    dp = updater.dispatcher

    dp.add_handler(CommandHandler("start", start))
    dp.add_handler(CallbackQueryHandler(button_handler))
    dp.add_handler(MessageHandler(Filters.text | Filters.document, message_handler))

    threading.Thread(target=send_scheduled_posts).start()

    updater.start_polling()
    updater.idle()

if __name__ == '__main__':
    main()
