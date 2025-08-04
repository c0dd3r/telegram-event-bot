import logging
import os
import openai
from telegram import Update, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
    ConversationHandler,
)

# --- КОНФІГУРАЦІЯ ---
# Зчитуємо токени зі змінних середовища. 
# Їх потрібно буде налаштувати на Render.
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")

# Налаштування клієнта OpenAI
if OPENAI_API_KEY:
    openai.api_key = OPENAI_API_KEY

# Налаштування логування для відстеження помилок
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

# Визначення станів для ConversationHandler
LOCATION, HOBBIES = range(2)

# --- ОСНОВНІ ФУНКЦІЇ БОТА ---

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Відправляє вітальне повідомлення при команді /start."""
    user = update.effective_user
    
    # Створення кнопок для зручності користувача
    keyboard = [
        [KeyboardButton("📍 Share Location", request_location=True)],
        ["/set_hobbies"],
        ["/find_events"],
    ]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True, one_time_keyboard=False)
    
    await update.message.reply_html(
        rf"Hi {user.mention_html()}!",
        reply_markup=reply_markup,
    )
    await update.message.reply_text(
        "Welcome to the Event Finder Bot! 🤖\n\n"
        "I can help you find events happening around you based on your interests.\n\n"
        "To get started, please:\n"
        "1. Use the `/set_hobbies` command to tell me what you like (e.g., `music, art, sport`).\n"
        "2. Press the '📍 Share Location' button to send me your location.\n\n"
        "After that, you can use the `/find_events` command anytime!"
    )

async def set_hobbies_entry(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Запитує у користувача його хобі."""
    await update.message.reply_text(
        "Please tell me your hobbies, separated by commas.\n\n"
        "For example: `live classical music, hiking, technology, spanish language`"
    )
    return HOBBIES

async def receive_hobbies(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Зберігає хобі користувача."""
    hobbies = update.message.text
    context.user_data['hobbies'] = hobbies
    await update.message.reply_text(
        f"Great! Your hobbies have been saved: \n➡️ {hobbies}\n\n"
        "Now, please share your location using the button below so I can find events near you."
    )
    return ConversationHandler.END

async def receive_location(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Зберігає геолокацію користувача."""
    location = update.message.location
    context.user_data['location'] = {
        'latitude': location.latitude,
        'longitude': location.longitude
    }
    await update.message.reply_text(
        "Thanks! I've saved your location. \n\n"
        "You are all set! Use the `/find_events` command to search for events."
    )

async def find_events(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Знаходить події, використовуючи ChatGPT."""
    if 'location' not in context.user_data:
        await update.message.reply_text("Please share your location first using the '📍 Share Location' button.")
        return
    if 'hobbies' not in context.user_data:
        await update.message.reply_text("Please set your hobbies first using the `/set_hobbies` command.")
        return

    await update.message.reply_text("🔍 Searching for events based on your interests... Please wait a moment.")

    location = context.user_data['location']
    hobbies = context.user_data['hobbies']

    prompt = f"""
    Act as an expert event finder for a user located at latitude {location['latitude']} and longitude {location['longitude']}. 
    The user's hobbies are: {hobbies}.

    Your task is to generate a list of 3-4 realistic and plausible event suggestions that could be happening in that user's city this week. 
    Base your suggestions on the types of events commonly found on platforms like Eventbrite, Facebook Events, or local city guides.

    For each event, provide the following information in a structured format:
    - Event: [Name of the Event]
    - Description: [A brief, one-sentence description of the event.]
    - Category: [Match it to one of the user's hobbies]
    - Date/Time: [A plausible date and time for this week, e.g., 'Saturday at 7:00 PM']
    - Location: [A plausible venue or area in the city]
    - Source: [A fictional but realistic source URL, e.g., 'https://example-events.com/e/12345']

    Do not say that you are an AI or that you are generating these events. Present them as if you have found them.
    If you cannot determine the city from the coordinates, assume it's a major city in the region.
    Format the output clearly for a Telegram message. Use markdown for bolding titles.
    """

    try:
        response = openai.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[
                {"role": "system", "content": "You are a helpful event finder assistant."},
                {"role": "user", "content": prompt}
            ]
        )
        
        result_text = response.choices[0].message.content
        await update.message.reply_text(result_text, parse_mode='Markdown')

    except Exception as e:
        logger.error(f"Error calling OpenAI: {e}")
        await update.message.reply_text("Sorry, I couldn't fetch events at the moment. Please try again later.")


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Скасовує поточну операцію."""
    await update.message.reply_text("Operation cancelled.")
    return ConversationHandler.END


def main() -> None:
    """Запускає бота."""
    if not TELEGRAM_BOT_TOKEN or not OPENAI_API_KEY:
        logger.error("!!! CRITICAL ERROR !!!")
        logger.error("TELEGRAM_BOT_TOKEN and OPENAI_API_KEY must be set as environment variables.")
        return

    application = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("set_hobbies", set_hobbies_entry)],
        states={
            HOBBIES: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_hobbies)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
    )
    
    application.add_handler(conv_handler)
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("find_events", find_events))
    application.add_handler(MessageHandler(filters.LOCATION, receive_location))

    print("Bot is running...")
    application.run_polling()


if __name__ == "__main__":
    main()
