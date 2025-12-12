from telebot import TeleBot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
from logic import *
import schedule
import threading
import time
from config import *
from PIL import Image
import os
bot = TeleBot(API_TOKEN)

def gen_markup(id):
    markup = InlineKeyboardMarkup()
    markup.row_width = 1
    markup.add(InlineKeyboardButton("Получить!", callback_data=id))
    return markup
def create_collage(user_id):
    won_images = manager.get_winners_img(user_id)
    conn = sqlite3.connect(DATABASE)
    cur = conn.cursor()
    cur.execute('SELECT image FROM prizes')
    all_images = [img[0] for img in cur.fetchall()]
    conn.close()
    cols = 3
    rows = (len(all_images) + cols - 1) // cols
    thumb_size = (200, 200)
    collage = Image.new('RGB', (cols * thumb_size[0], rows * thumb_size[1]), 'white')
    for idx, img_name in enumerate(all_images):
        row, col = idx // cols, idx % cols
        x, y = col * thumb_size[0], row * thumb_size[1]
        try:
            img_path = f'img/{img_name}' if img_name in won_images else f'hidden_img/{img_name}'
            img = Image.open(img_path) if os.path.exists(img_path) else Image.new('RGB', thumb_size, (100, 100, 100))
            img.thumbnail(thumb_size)
            collage.paste(img, (x, y))
        except:
            gray_img = Image.new('RGB', thumb_size, (150, 150, 150))
            collage.paste(gray_img, (x, y))
    output_path = f'collages/collage_{user_id}.jpg'
    os.makedirs('collages', exist_ok=True)
    collage.save(output_path)
    return output_path

@bot.message_handler(commands=['get_my_score'])
def get_my_score(message):
    user_id = message.chat.id
    if user_id not in manager.get_users():
        bot.reply_to(message, "Сначала зарегистрируйтесь с помощью команды /start")
        return
    try:
        collage_path = create_collage(user_id)
        with open(collage_path, 'rb') as photo:
            bot.send_photo(user_id, photo, caption="Ваша коллекция картинок")
        os.remove(collage_path)
    except Exception as e:
        bot.reply_to(message, f"Ошибка")
@bot.callback_query_handler(func=lambda call: True)
def callback_query(call):
    prize_id = call.data
    user_id = call.message.chat.id

  
    winners_count = manager.get_winners_count(prize_id)
    
    if winners_count < 3:
        
        result = manager.add_winner(user_id, prize_id)
        if result:
            img = manager.get_prize_img(prize_id)
            with open(f'img/{img}', 'rb') as photo:
                bot.send_photo(user_id, photo, caption="Поздравляем! Ты получил картинку!")
        else:
            bot.send_message(user_id, 'Ты уже получил картинку!')
    else:
        bot.send_message(user_id, "К сожалению, ты не успел получить картинку! Попробуй в следующий раз!)")

@bot.message_handler(commands=['rating'])
def handle_rating(message):
    res = manager.get_rating() 
    if res:
        res = [f'| @{x[0]:<11} | {x[1]:<11}|\n{"_"*26}' for x in res]
        res = '\n'.join(res)
        res = f'|USER_NAME    |COUNT_PRIZE|\n{"_"*26}\n' + res
    else:
        res = "Рейтинг пока пустой!"
    bot.send_message(message.chat.id, f"```\n{res}\n```", parse_mode='Markdown')

def send_message():
    prize_id, img = manager.get_random_prize()[:2]
    manager.mark_prize_used(prize_id)
    hide_img(img)
    for user in manager.get_users():
        with open(f'hidden_img/{img}', 'rb') as photo:
            bot.send_photo(user, photo, reply_markup=gen_markup(id=prize_id))

def schedule_thread():
    schedule.every().minute.do(send_message) 
    while True:
        schedule.run_pending()
        time.sleep(1)

@bot.message_handler(commands=['start'])
def handle_start(message):
    user_id = message.chat.id
    if user_id in manager.get_users():
        bot.reply_to(message, "Ты уже зарегистрирован!")
    else:
        manager.add_user(user_id, message.from_user.username)
        bot.reply_to(message, """Привет! Добро пожаловать! 
Тебя успешно зарегистрировали!
Каждый час тебе будут приходить новые картинки и у тебя будет шанс их получить!
Для этого нужно быстрее всех нажать на кнопку 'Получить!'

Только три первых пользователя получат картинку!)""")

def polling_thread():
    bot.polling(none_stop=True)

@bot.message_handler(commands=['admin'])
def handle_admin(message):
    
    user_id = message.chat.id
    
 
    if user_id not in ADMINS:
        bot.reply_to(message, "У вас нет прав администратора")
        return
    
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(
        InlineKeyboardButton("Добавить картинку", callback_data="admin_add"),
        InlineKeyboardButton("Настройки бота", callback_data="admin_settings"),
        InlineKeyboardButton("Статистика", callback_data="admin_stats"),
        InlineKeyboardButton("Отправить всем", callback_data="admin_broadcast")
    )
    bot.reply_to(message, "Панель администратора:", reply_markup=markup)

@bot.callback_query_handler(func=lambda call: call.data.startswith('admin_'))
def admin_callback(call):
    user_id = call.message.chat.id
    
    if user_id not in ADMINS:
        bot.answer_callback_query(call.id, "Нет прав!")
        return
    
    action = call.data.split('_')[1]
    
    if action == "add":
        msg = bot.send_message(user_id, "Отправьте картинку для добавления в призы")
        bot.register_next_step_handler(msg, process_add_image)
    
    elif action == "settings":
        markup = InlineKeyboardMarkup(row_width=2)
        markup.add(
            InlineKeyboardButton("Каждые 5 мин", callback_data="set_5"),
            InlineKeyboardButton("Каждый час", callback_data="set_60"),
            InlineKeyboardButton("Макс победителей: 3", callback_data="set_winners_3"),
            InlineKeyboardButton("Макс победителей: 5", callback_data="set_winners_5")
        )
        bot.send_message(user_id, "Настройки бота:", reply_markup=markup)
    
    elif action == "stats":
        users = manager.get_users()
        prizes = manager.get_all_prizes()
        bot.send_message(user_id, f"Статистика:\nПользователей: {len(users)}\nПризов: {len(prizes)}")
    elif action == "broadcast":
        msg = bot.send_message(user_id, "Введите сообщение для рассылки:")
        bot.register_next_step_handler(msg, process_broadcast)
def process_add_image(message):
    if message.photo:
        photo = message.photo[-1]
        file_id = photo.file_id
       
        bot.reply_to(message, "Картинка добавлена!")
    else:
        bot.reply_to(message, "Это не картинка!")

def process_broadcast(message):
    text = message.text
    users = manager.get_users()
    for user in users:
        try:
            bot.send_message(user, f"Рассылка:\n{text}")
        except:
            continue
    bot.reply_to(message, f"Рассылка отправлена {len(users)} пользователям")

if __name__ == '__main__':
    manager = DatabaseManager(DATABASE)
    manager.create_tables()
    os.makedirs('collages', exist_ok=True)
    os.makedirs('hidden_img', exist_ok=True)

    polling_thread = threading.Thread(target=polling_thread)
    polling_schedule = threading.Thread(target=schedule_thread)

    polling_thread.start()
    polling_schedule.start()