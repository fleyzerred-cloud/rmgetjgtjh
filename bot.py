import json
import logging
import os
from datetime import datetime
from enum import Enum
from typing import List, Dict, Optional, Any
from dataclasses import dataclass, asdict, field
from functools import wraps

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup,
    InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton,
    FSInputFile
)
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Конфигурация
ADMIN_ID = 6020725127  # Замените на ваш ID
DATA_DIR = "data"
ANIME_FILE = os.path.join(DATA_DIR, "anime.json")
EPISODES_FILE = os.path.join(DATA_DIR, "episodes.json")
USERS_FILE = os.path.join(DATA_DIR, "users.json")

# Создаем папку data если не существует
os.makedirs(DATA_DIR, exist_ok=True)

# Списки для валидации
GENRES = [
    "Боевик", "Комедия", "Драма", "Фэнтези", "Приключения",
    "Романтика", "Научная фантастика", "Хоррор", "Повседневность",
    "Мистика", "Сёдзё", "Сёнэн", "Сэйнэн", "Дзёсэй", "Меха"
]

STATUSES = ["онгоинг", "завершен"]
WATCH_STATUSES = ["watching", "completed"]
FILE_TYPES = ["video", "document", "url"]

# Модели данных
@dataclass
class Anime:
    id: int
    title: str
    description: str
    genres: List[str]
    year: int
    status: str
    cover_file_id: Optional[str] = None
    date_added: str = field(default_factory=lambda: datetime.now().isoformat())

@dataclass
class Episode:
    id: int
    anime_id: int
    episode_num: int
    dub_team: str
    file_id: str
    file_type: str
    file_name: Optional[str] = None
    date_added: str = field(default_factory=lambda: datetime.now().isoformat())

@dataclass
class UserData:
    user_id: int
    watched_episodes: Dict[int, List[int]] = field(default_factory=dict)
    watch_status: Dict[int, str] = field(default_factory=dict)
    settings: Dict[str, bool] = field(default_factory=lambda: {
        "notifications": True,
        "auto_next": True
    })
    favorites: List[int] = field(default_factory=list)

# Глобальные хранилища данных
anime_list: List[Anime] = []
episodes_list: List[Episode] = []
users_data: Dict[int, UserData] = {}

# Состояния FSM
class AdminStates(StatesGroup):
    menu = State()
    add_anime_title = State()
    add_anime_description = State()
    add_anime_genres = State()
    add_anime_year = State()
    add_anime_status = State()
    add_anime_cover = State()
    
    add_episode_select_anime = State()
    add_episode_number = State()
    add_episode_dub = State()
    add_episode_content = State()
    add_episode_file_type = State()
    
    statistics = State()

class UserStates(StatesGroup):
    main_menu = State()
    browse_anime = State()
    anime_details = State()
    select_episode = State()
    watching = State()
    search = State()
    settings = State()
    library = State()

class SearchStates(StatesGroup):
    input = State()
    results = State()

# Вспомогательные функции
def save_data():
    """Сохранение всех данных в JSON файлы"""
    try:
        # Сохраняем аниме
        anime_data = [asdict(anime) for anime in anime_list]
        with open(ANIME_FILE, 'w', encoding='utf-8') as f:
            json.dump(anime_data, f, ensure_ascii=False, indent=2)
        
        # Сохраняем серии
        episodes_data = [asdict(episode) for episode in episodes_list]
        with open(EPISODES_FILE, 'w', encoding='utf-8') as f:
            json.dump(episodes_data, f, ensure_ascii=False, indent=2)
        
        # Сохраняем пользователей
        users_data_dict = {uid: asdict(user) for uid, user in users_data.items()}
        with open(USERS_FILE, 'w', encoding='utf-8') as f:
            json.dump(users_data_dict, f, ensure_ascii=False, indent=2)
        
        logger.info("Данные успешно сохранены")
    except Exception as e:
        logger.error(f"Ошибка при сохранении данных: {e}")

def load_data():
    """Загрузка данных из JSON файлов"""
    global anime_list, episodes_list, users_data
    
    try:
        # Загружаем аниме
        if os.path.exists(ANIME_FILE):
            with open(ANIME_FILE, 'r', encoding='utf-8') as f:
                anime_data = json.load(f)
                anime_list = [Anime(**data) for data in anime_data]
        
        # Загружаем серии
        if os.path.exists(EPISODES_FILE):
            with open(EPISODES_FILE, 'r', encoding='utf-8') as f:
                episodes_data = json.load(f)
                episodes_list = [Episode(**data) for data in episodes_data]
        
        # Загружаем пользователей
        if os.path.exists(USERS_FILE):
            with open(USERS_FILE, 'r', encoding='utf-8') as f:
                users_data_dict = json.load(f)
                users_data = {int(uid): UserData(**data) for uid, data in users_data_dict.items()}
        
        logger.info(f"Загружено {len(anime_list)} аниме, {len(episodes_list)} серий, {len(users_data)} пользователей")
    except Exception as e:
        logger.error(f"Ошибка при загрузке данных: {e}")
        anime_list, episodes_list, users_data = [], [], {}

def get_or_create_user(user_id: int) -> UserData:
    """Получение или создание данных пользователя"""
    if user_id not in users_data:
        users_data[user_id] = UserData(user_id=user_id)
        save_data()
    return users_data[user_id]

def get_anime_by_id(anime_id: int) -> Optional[Anime]:
    """Получение аниме по ID"""
    for anime in anime_list:
        if anime.id == anime_id:
            return anime
    return None

def get_episodes_by_anime_id(anime_id: int) -> List[Episode]:
    """Получение всех серий аниме"""
    return [ep for ep in episodes_list if ep.anime_id == anime_id]

def get_next_anime_id() -> int:
    """Генерация следующего ID для аниме"""
    if not anime_list:
        return 1
    return max(anime.id for anime in anime_list) + 1

def get_next_episode_id() -> int:
    """Генерация следующего ID для серии"""
    if not episodes_list:
        return 1
    return max(episode.id for episode in episodes_list) + 1

def admin_required(func):
    """Декоратор для проверки прав администратора"""
    @wraps(func)
    async def wrapper(message: Message, *args, **kwargs):
        if message.from_user.id != ADMIN_ID:
            await message.answer("⛔ У вас нет прав для выполнения этой команды!")
            return
        return await func(message, *args, **kwargs)
    return wrapper

# Клавиатуры
def get_main_keyboard() -> ReplyKeyboardMarkup:
    """Основная клавиатура пользователя"""
    builder = ReplyKeyboardBuilder()
    builder.add(
        KeyboardButton(text="🎬 Поиск аниме"),
        KeyboardButton(text="🔥 Популярное"),
        KeyboardButton(text="📚 Моя библиотека"),
        KeyboardButton(text="⚙️ Настройки"),
        KeyboardButton(text="❓ Помощь"),
        KeyboardButton(text="👑 Админ-панель")
    )
    builder.adjust(2, 2, 1, 1)
    return builder.as_markup(resize_keyboard=True)

def get_admin_keyboard() -> InlineKeyboardMarkup:
    """Клавиатура админ-панели"""
    builder = InlineKeyboardBuilder()
    builder.add(
        InlineKeyboardButton(text="➕ Добавить аниме", callback_data="admin_add_anime"),
        InlineKeyboardButton(text="🎞️ Добавить серию", callback_data="admin_add_episode"),
        InlineKeyboardButton(text="📊 Статистика", callback_data="admin_stats"),
        InlineKeyboardButton(text="🔙 В главное меню", callback_data="admin_back")
    )
    builder.adjust(1)
    return builder.as_markup()

def get_anime_list_keyboard(page: int = 0, items_per_page: int = 5) -> InlineKeyboardMarkup:
    """Клавиатура для списка аниме с пагинацией"""
    builder = InlineKeyboardBuilder()
    
    start_idx = page * items_per_page
    end_idx = start_idx + items_per_page
    paginated_anime = anime_list[start_idx:end_idx]
    
    for anime in paginated_anime:
        builder.add(InlineKeyboardButton(
            text=f"{anime.title} ({anime.year})",
            callback_data=f"view_anime_{anime.id}"
        ))
    
    # Навигация
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton(
            text="◀️ Назад",
            callback_data=f"page_{page-1}"
        ))
    if end_idx < len(anime_list):
        nav_buttons.append(InlineKeyboardButton(
            text="Вперед ▶️",
            callback_data=f"page_{page+1}"
        ))
    
    if nav_buttons:
        builder.row(*nav_buttons)
    
    builder.row(InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_main"))
    
    return builder.as_markup()

def get_anime_details_keyboard(anime_id: int, user_id: int) -> InlineKeyboardMarkup:
    """Клавиатура для деталей аниме"""
    user = get_or_create_user(user_id)
    builder = InlineKeyboardBuilder()
    
    # Проверяем, добавлено ли аниме в избранное
    is_favorite = anime_id in user.favorites
    favorite_text = "❌ Убрать из избранного" if is_favorite else "⭐ Добавить в избранное"
    
    builder.add(
        InlineKeyboardButton(text="📺 Смотреть", callback_data=f"watch_{anime_id}"),
        InlineKeyboardButton(text=favorite_text, callback_data=f"toggle_fav_{anime_id}"),
        InlineKeyboardButton(text="📚 В библиотеку", callback_data=f"library_{anime_id}"),
        InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_list")
    )
    builder.adjust(1)
    return builder.as_markup()

def get_episodes_keyboard(anime_id: int, page: int = 0) -> InlineKeyboardMarkup:
    """Клавиатура для выбора серий"""
    episodes = get_episodes_by_anime_id(anime_id)
    if not episodes:
        builder = InlineKeyboardBuilder()
        builder.add(InlineKeyboardButton(text="🔙 Назад", callback_data=f"back_to_anime_{anime_id}"))
        return builder.as_markup()
    
    # Группируем по номерам серий
    episodes_by_num = {}
    for ep in episodes:
        if ep.episode_num not in episodes_by_num:
            episodes_by_num[ep.episode_num] = []
        episodes_by_num[ep.episode_num].append(ep)
    
    sorted_nums = sorted(episodes_by_num.keys())
    start_idx = page * 5
    end_idx = start_idx + 5
    paginated_nums = sorted_nums[start_idx:end_idx]
    
    builder = InlineKeyboardBuilder()
    for num in paginated_nums:
        dub_teams = [ep.dub_team for ep in episodes_by_num[num]]
        button_text = f"Серия {num} ({', '.join(dub_teams)})"
        builder.add(InlineKeyboardButton(
            text=button_text,
            callback_data=f"select_ep_{anime_id}_{num}"
        ))
    
    # Навигация
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton(
            text="◀️ Назад",
            callback_data=f"ep_page_{anime_id}_{page-1}"
        ))
    if end_idx < len(sorted_nums):
        nav_buttons.append(InlineKeyboardButton(
            text="Вперед ▶️",
            callback_data=f"ep_page_{anime_id}_{page+1}"
        ))
    
    if nav_buttons:
        builder.row(*nav_buttons)
    
    builder.row(InlineKeyboardButton(text="🔙 Назад", callback_data=f"back_to_anime_{anime_id}"))
    builder.adjust(1)
    
    return builder.as_markup()

def get_dub_team_keyboard(anime_id: int, episode_num: int) -> InlineKeyboardMarkup:
    """Клавиатура для выбора озвучки"""
    episodes = [ep for ep in get_episodes_by_anime_id(anime_id) if ep.episode_num == episode_num]
    
    builder = InlineKeyboardBuilder()
    for ep in episodes:
        builder.add(InlineKeyboardButton(
            text=f"🎧 {ep.dub_team}",
            callback_data=f"play_ep_{ep.id}"
        ))
    
    builder.row(InlineKeyboardButton(
        text="🔙 Назад",
        callback_data=f"back_to_episodes_{anime_id}"
    ))
    
    return builder.as_markup()

def get_library_keyboard(user_id: int) -> InlineKeyboardMarkup:
    """Клавиатура для библиотеки пользователя"""
    user = get_or_create_user(user_id)
    builder = InlineKeyboardBuilder()
    
    builder.add(
        InlineKeyboardButton(text="📺 Смотрю", callback_data="library_watching"),
        InlineKeyboardButton(text="✅ Завершено", callback_data="library_completed"),
        InlineKeyboardButton(text="⭐ Избранное", callback_data="library_favorites"),
        InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_main")
    )
    builder.adjust(1)
    return builder.as_markup()

def get_settings_keyboard(user_id: int) -> InlineKeyboardMarkup:
    """Клавиатура настроек"""
    user = get_or_create_user(user_id)
    builder = InlineKeyboardBuilder()
    
    notifications_text = "🔔 Уведомления: ВКЛ" if user.settings["notifications"] else "🔕 Уведомления: ВЫКЛ"
    auto_next_text = "⏭️ Автопереход: ВКЛ" if user.settings["auto_next"] else "⏸️ Автопереход: ВЫКЛ"
    
    builder.add(
        InlineKeyboardButton(text=notifications_text, callback_data="toggle_notifications"),
        InlineKeyboardButton(text=auto_next_text, callback_data="toggle_auto_next"),
        InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_main")
    )
    builder.adjust(1)
    return builder.as_markup()

# Инициализация бота
bot = Bot(token="8204652405:AAF0wo4T2QyS5PUofiEHDGyD5WhR5y4FXws")  # Замените на ваш токен
dp = Dispatcher()

# Загрузка данных при старте
load_data()

# Обработчики команд
@dp.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    """Обработчик команды /start"""
    user = get_or_create_user(message.from_user.id)
    await state.set_state(UserStates.main_menu)
    
    welcome_text = (
        "🎉 Добро пожаловать в AnimeHub Bot!\n\n"
        "Здесь вы можете:\n"
        "• 🎬 Смотреть аниме\n"
        "• 📚 Создать свою библиотеку\n"
        "• ⭐ Добавлять аниме в избранное\n"
        "• ⚙️ Настроить удобный просмотр\n\n"
        "Выберите действие в меню ниже:"
    )
    
    await message.answer(welcome_text, reply_markup=get_main_keyboard())

@dp.message(F.text == "🔙 Назад")
async def handle_back(message: Message, state: FSMContext):
    """Обработчик кнопки Назад"""
    await state.set_state(UserStates.main_menu)
    await message.answer("Главное меню:", reply_markup=get_main_keyboard())

@dp.message(F.text == "🎬 Поиск аниме")
async def handle_search(message: Message, state: FSMContext):
    """Обработчик поиска аниме"""
    await state.set_state(SearchStates.input)
    await message.answer("🔍 Введите название аниме для поиска:")

@dp.message(F.text == "🔥 Популярное")
async def handle_popular(message: Message):
    """Показ популярных аниме"""
    if not anime_list:
        await message.answer("📭 В базе пока нет аниме")
        return
    
    # Сортируем по дате добавления (можно изменить на просмотры в будущем)
    popular_anime = sorted(anime_list, key=lambda x: x.date_added, reverse=True)[:5]
    
    response = "🔥 Самые популярные аниме:\n\n"
    for anime in popular_anime:
        response += f"• {anime.title} ({anime.year})\n"
        response += f"  Жанры: {', '.join(anime.genres[:3])}\n"
        response += f"  Статус: {anime.status}\n\n"
    
    await message.answer(response)

@dp.message(F.text == "📚 Моя библиотека")
async def handle_library(message: Message, state: FSMContext):
    """Обработчик библиотеки"""
    await state.set_state(UserStates.library)
    user = get_or_create_user(message.from_user.id)
    
    watching = [aid for aid, status in user.watch_status.items() if status == "watching"]
    completed = [aid for aid, status in user.watch_status.items() if status == "completed"]
    
    stats_text = (
        f"📊 Ваша библиотека:\n\n"
        f"📺 Смотрю: {len(watching)}\n"
        f"✅ Завершено: {len(completed)}\n"
        f"⭐ Избранное: {len(user.favorites)}\n"
    )
    
    await message.answer(stats_text, reply_markup=get_library_keyboard(message.from_user.id))

@dp.message(F.text == "⚙️ Настройки")
async def handle_settings(message: Message, state: FSMContext):
    """Обработчик настроек"""
    await state.set_state(UserStates.settings)
    user = get_or_create_user(message.from_user.id)
    
    settings_text = (
        "⚙️ Настройки пользователя:\n\n"
        f"🔔 Уведомления: {'ВКЛ' if user.settings['notifications'] else 'ВЫКЛ'}\n"
        f"⏭️ Автопереход к следующей серии: {'ВКЛ' if user.settings['auto_next'] else 'ВЫКЛ'}\n\n"
        "Нажмите на кнопку для изменения:"
    )
    
    await message.answer(settings_text, reply_markup=get_settings_keyboard(message.from_user.id))

@dp.message(F.text == "❓ Помощь")
async def handle_help(message: Message):
    """Обработчик помощи"""
    help_text = (
        "ℹ️ Справка по использованию бота:\n\n"
        "🎬 Поиск аниме - поиск по названию\n"
        "🔥 Популярное - самые новые добавления\n"
        "📚 Моя библиотека - ваши списки просмотра\n"
        "⚙️ Настройки - настройки просмотра\n\n"
        "👑 Админ-панель - доступна только администраторам\n\n"
        "Как смотреть:\n"
        "1. Найдите аниме через поиск\n"
        "2. Нажмите 'Смотреть'\n"
        "3. Выберите серию и озвучку\n\n"
        "Для связи с администратором: @ваш_username"
    )
    
    await message.answer(help_text)

@dp.message(F.text == "👑 Админ-панель")
@admin_required
async def handle_admin(message: Message, state: FSMContext):
    """Обработчик админ-панели"""
    await state.set_state(AdminStates.menu)
    await message.answer("👑 Админ-панель:", reply_markup=get_admin_keyboard())

# Обработчики состояний поиска
@dp.message(SearchStates.input)
async def handle_search_input(message: Message, state: FSMContext):
    """Обработка ввода поискового запроса"""
    query = message.text.lower()
    results = [anime for anime in anime_list if query in anime.title.lower()]
    
    if not results:
        await message.answer("😔 По вашему запросу ничего не найдено")
        await state.set_state(UserStates.main_menu)
        return
    
    await state.set_state(SearchStates.results)
    
    # Сохраняем результаты в состоянии
    await state.update_data(search_results=[anime.id for anime in results], search_page=0)
    
    # Показываем первую страницу результатов
    await show_search_results(message, state, page=0)

async def show_search_results(message: Message, state: FSMContext, page: int = 0):
    """Показать страницу результатов поиска"""
    data = await state.get_data()
    result_ids = data.get("search_results", [])
    
    if not result_ids:
        await message.answer("Результаты поиска не найдены")
        return
    
    items_per_page = 5
    start_idx = page * items_per_page
    end_idx = start_idx + items_per_page
    page_ids = result_ids[start_idx:end_idx]
    
    builder = InlineKeyboardBuilder()
    for anime_id in page_ids:
        anime = get_anime_by_id(anime_id)
        if anime:
            builder.add(InlineKeyboardButton(
                text=f"{anime.title} ({anime.year})",
                callback_data=f"view_anime_{anime.id}"
            ))
    
    # Навигация
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton(
            text="◀️ Назад",
            callback_data=f"search_page_{page-1}"
        ))
    if end_idx < len(result_ids):
        nav_buttons.append(InlineKeyboardButton(
            text="Вперед ▶️",
            callback_data=f"search_page_{page+1}"
        ))
    
    if nav_buttons:
        builder.row(*nav_buttons)
    
    builder.row(InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_main"))
    builder.adjust(1)
    
    await message.answer(f"🔍 Найдено {len(result_ids)} аниме:", reply_markup=builder.as_markup())

# Обработчики Callback Query
@dp.callback_query(F.data.startswith("view_anime_"))
async def handle_view_anime(callback: CallbackQuery, state: FSMContext):
    """Просмотр деталей аниме"""
    anime_id = int(callback.data.split("_")[2])
    anime = get_anime_by_id(anime_id)
    
    if not anime:
        await callback.answer("Аниме не найдено")
        return
    
    episodes = get_episodes_by_anime_id(anime_id)
    user = get_or_create_user(callback.from_user.id)
    
    # Проверяем статус просмотра
    status_emoji = ""
    if anime_id in user.watch_status:
        status_emoji = "📺 " if user.watch_status[anime_id] == "watching" else "✅ "
    
    # Формируем сообщение
    message_text = (
        f"{status_emoji}<b>{anime.title}</b> ({anime.year})\n\n"
        f"📝 <b>Описание:</b>\n{anime.description}\n\n"
        f"🏷️ <b>Жанры:</b> {', '.join(anime.genres)}\n"
        f"📊 <b>Статус:</b> {anime.status}\n"
        f"🎬 <b>Серий:</b> {len(episodes)}\n"
        f"📅 <b>Добавлено:</b> {datetime.fromisoformat(anime.date_added).strftime('%d.%m.%Y')}"
    )
    
    # Отправляем обложку если есть
    if anime.cover_file_id:
        try:
            await callback.message.answer_photo(
                anime.cover_file_id,
                caption=message_text,
                parse_mode="HTML",
                reply_markup=get_anime_details_keyboard(anime_id, callback.from_user.id)
            )
            await callback.message.delete()
        except:
            await callback.message.edit_text(
                message_text,
                parse_mode="HTML",
                reply_markup=get_anime_details_keyboard(anime_id, callback.from_user.id)
            )
    else:
        await callback.message.edit_text(
            message_text,
            parse_mode="HTML",
            reply_markup=get_anime_details_keyboard(anime_id, callback.from_user.id)
        )
    
    await callback.answer()

@dp.callback_query(F.data.startswith("watch_"))
async def handle_watch(callback: CallbackQuery, state: FSMContext):
    """Начало просмотра аниме"""
    anime_id = int(callback.data.split("_")[1])
    anime = get_anime_by_id(anime_id)
    
    if not anime:
        await callback.answer("Аниме не найдено")
        return
    
    await state.set_state(UserStates.select_episode)
    await state.update_data(current_anime=anime_id)
    
    episodes = get_episodes_by_anime_id(anime_id)
    if not episodes:
        await callback.message.edit_text(
            f"У аниме <b>{anime.title}</b> пока нет добавленных серий",
            parse_mode="HTML"
        )
        return
    
    await callback.message.edit_text(
        f"🎬 <b>{anime.title}</b>\n\nВыберите серию:",
        parse_mode="HTML",
        reply_markup=get_episodes_keyboard(anime_id, 0)
    )
    
    await callback.answer()

@dp.callback_query(F.data.startswith("select_ep_"))
async def handle_select_episode(callback: CallbackQuery):
    """Выбор серии для просмотра"""
    _, _, anime_id, episode_num = callback.data.split("_")
    anime_id = int(anime_id)
    episode_num = int(episode_num)
    
    anime = get_anime_by_id(anime_id)
    if not anime:
        await callback.answer("Аниме не найдено")
        return
    
    await callback.message.edit_text(
        f"🎬 <b>{anime.title}</b> - Серия {episode_num}\n\nВыберите озвучку:",
        parse_mode="HTML",
        reply_markup=get_dub_team_keyboard(anime_id, episode_num)
    )
    
    await callback.answer()

@dp.callback_query(F.data.startswith("play_ep_"))
async def handle_play_episode(callback: CallbackQuery, state: FSMContext):
    """Воспроизведение серии"""
    episode_id = int(callback.data.split("_")[2])
    
    # Находим эпизод
    episode = next((ep for ep in episodes_list if ep.id == episode_id), None)
    if not episode:
        await callback.answer("Серия не найдена")
        return
    
    anime = get_anime_by_id(episode.anime_id)
    if not anime:
        await callback.answer("Аниме не найдено")
        return
    
    # Обновляем прогресс пользователя
    user = get_or_create_user(callback.from_user.id)
    if episode.anime_id not in user.watched_episodes:
        user.watched_episodes[episode.anime_id] = []
    
    if episode.episode_num not in user.watched_episodes[episode.anime_id]:
        user.watched_episodes[episode.anime_id].append(episode.episode_num)
        save_data()
    
    # Отправляем контент в зависимости от типа
    try:
        if episode.file_type == "video":
            await callback.message.answer_video(
                episode.file_id,
                caption=f"🎬 {anime.title} - Серия {episode.episode_num}\n🎧 {episode.dub_team}"
            )
        elif episode.file_type == "document":
            await callback.message.answer_document(
                episode.file_id,
                caption=f"🎬 {anime.title} - Серия {episode.episode_num}\n🎧 {episode.dub_team}"
            )
        elif episode.file_type == "url":
            await callback.message.answer(
                f"🎬 {anime.title} - Серия {episode.episode_num}\n"
                f"🎧 {episode.dub_team}\n\n"
                f"🔗 Ссылка для просмотра: {episode.file_id}"
            )
        
        await callback.answer()
        
        # Проверяем настройку автоперехода
        if user.settings.get("auto_next", True):
            # Ищем следующую серию
            episodes = get_episodes_by_anime_id(episode.anime_id)
            next_episode = next((ep for ep in episodes if ep.episode_num == episode.episode_num + 1), None)
            
            if next_episode:
                # Создаем кнопку для следующей серии
                builder = InlineKeyboardBuilder()
                builder.add(InlineKeyboardButton(
                    text=f"▶️ Следующая серия ({next_episode.episode_num})",
                    callback_data=f"play_ep_{next_episode.id}"
                ))
                
                await callback.message.answer(
                    "⏭️ Автопереход к следующей серии:",
                    reply_markup=builder.as_markup()
                )
    
    except Exception as e:
        logger.error(f"Ошибка при отправке серии: {e}")
        await callback.answer("Ошибка при отправке серии")

# Обработчики библиотеки
@dp.callback_query(F.data == "library_watching")
async def handle_library_watching(callback: CallbackQuery):
    """Показать аниме в статусе 'смотрю'"""
    user = get_or_create_user(callback.from_user.id)
    watching_ids = [aid for aid, status in user.watch_status.items() if status == "watching"]
    
    if not watching_ids:
        await callback.message.edit_text("📭 Вы ещё не добавили аниме в 'Смотрю'")
        return
    
    builder = InlineKeyboardBuilder()
    for anime_id in watching_ids[:10]:  # Ограничиваем показ
        anime = get_anime_by_id(anime_id)
        if anime:
            builder.add(InlineKeyboardButton(
                text=f"{anime.title}",
                callback_data=f"view_anime_{anime.id}"
            ))
    
    builder.row(InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_library"))
    builder.adjust(1)
    
    await callback.message.edit_text(
        "📺 Вы смотрите:",
        reply_markup=builder.as_markup()
    )
    
    await callback.answer()

@dp.callback_query(F.data == "library_completed")
async def handle_library_completed(callback: CallbackQuery):
    """Показать завершенные аниме"""
    user = get_or_create_user(callback.from_user.id)
    completed_ids = [aid for aid, status in user.watch_status.items() if status == "completed"]
    
    if not completed_ids:
        await callback.message.edit_text("📭 Вы ещё не завершили просмотр ни одного аниме")
        return
    
    builder = InlineKeyboardBuilder()
    for anime_id in completed_ids[:10]:
        anime = get_anime_by_id(anime_id)
        if anime:
            builder.add(InlineKeyboardButton(
                text=f"{anime.title}",
                callback_data=f"view_anime_{anime.id}"
            ))
    
    builder.row(InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_library"))
    builder.adjust(1)
    
    await callback.message.edit_text(
        "✅ Завершённые аниме:",
        reply_markup=builder.as_markup()
    )
    
    await callback.answer()

@dp.callback_query(F.data == "library_favorites")
async def handle_library_favorites(callback: CallbackQuery):
    """Показать избранное"""
    user = get_or_create_user(callback.from_user.id)
    
    if not user.favorites:
        await callback.message.edit_text("⭐ Вы ещё не добавили аниме в избранное")
        return
    
    builder = InlineKeyboardBuilder()
    for anime_id in user.favorites[:10]:
        anime = get_anime_by_id(anime_id)
        if anime:
            builder.add(InlineKeyboardButton(
                text=f"{anime.title}",
                callback_data=f"view_anime_{anime.id}"
            ))
    
    builder.row(InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_library"))
    builder.adjust(1)
    
    await callback.message.edit_text(
        "⭐ Избранное:",
        reply_markup=builder.as_markup()
    )
    
    await callback.answer()

@dp.callback_query(F.data.startswith("toggle_fav_"))
async def handle_toggle_favorite(callback: CallbackQuery):
    """Добавление/удаление из избранного"""
    anime_id = int(callback.data.split("_")[2])
    user = get_or_create_user(callback.from_user.id)
    
    if anime_id in user.favorites:
        user.favorites.remove(anime_id)
        await callback.answer("❌ Убрано из избранного")
    else:
        user.favorites.append(anime_id)
        await callback.answer("⭐ Добавлено в избранное")
    
    save_data()
    
    # Обновляем клавиатуру
    anime = get_anime_by_id(anime_id)
    if anime:
        await callback.message.edit_reply_markup(
            reply_markup=get_anime_details_keyboard(anime_id, callback.from_user.id)
        )

@dp.callback_query(F.data.startswith("library_"))
async def handle_add_to_library(callback: CallbackQuery):
    """Добавление аниме в библиотеку"""
    anime_id = int(callback.data.split("_")[1])
    user = get_or_create_user(callback.from_user.id)
    
    # Создаем клавиатуру для выбора статуса
    builder = InlineKeyboardBuilder()
    builder.add(
        InlineKeyboardButton(text="📺 Смотрю", callback_data=f"set_status_{anime_id}_watching"),
        InlineKeyboardButton(text="✅ Завершено", callback_data=f"set_status_{anime_id}_completed"),
        InlineKeyboardButton(text="🔙 Назад", callback_data=f"back_to_anime_{anime_id}")
    )
    builder.adjust(1)
    
    await callback.message.edit_text(
        "Выберите статус просмотра:",
        reply_markup=builder.as_markup()
    )
    
    await callback.answer()

@dp.callback_query(F.data.startswith("set_status_"))
async def handle_set_status(callback: CallbackQuery):
    """Установка статуса просмотра"""
    _, _, anime_id, status = callback.data.split("_")
    anime_id = int(anime_id)
    
    user = get_or_create_user(callback.from_user.id)
    user.watch_status[anime_id] = status
    
    # Если статус "completed", отмечаем все серии как просмотренные
    if status == "completed":
        episodes = get_episodes_by_anime_id(anime_id)
        user.watched_episodes[anime_id] = [ep.episode_num for ep in episodes]
    
    save_data()
    
    emoji = "📺" if status == "watching" else "✅"
    await callback.answer(f"{emoji} Статус обновлен!")
    
    # Возвращаемся к аниме
    anime = get_anime_by_id(anime_id)
    if anime:
        await callback.message.edit_text(
            f"{emoji} <b>{anime.title}</b> добавлено в библиотеку!",
            parse_mode="HTML",
            reply_markup=get_anime_details_keyboard(anime_id, callback.from_user.id)
        )

# Обработчики настроек
@dp.callback_query(F.data == "toggle_notifications")
async def handle_toggle_notifications(callback: CallbackQuery):
    """Переключение уведомлений"""
    user = get_or_create_user(callback.from_user.id)
    user.settings["notifications"] = not user.settings["notifications"]
    save_data()
    
    await callback.message.edit_reply_markup(
        reply_markup=get_settings_keyboard(callback.from_user.id)
    )
    await callback.answer("Настройки обновлены!")

@dp.callback_query(F.data == "toggle_auto_next")
async def handle_toggle_auto_next(callback: CallbackQuery):
    """Переключение автоперехода"""
    user = get_or_create_user(callback.from_user.id)
    user.settings["auto_next"] = not user.settings["auto_next"]
    save_data()
    
    await callback.message.edit_reply_markup(
        reply_markup=get_settings_keyboard(callback.from_user.id)
    )
    await callback.answer("Настройки обновлены!")

# Навигационные обработчики
@dp.callback_query(F.data.startswith("back_to_"))
async def handle_navigation_back(callback: CallbackQuery, state: FSMContext):
    """Обработчик навигации назад"""
    action = callback.data
    
    if action == "back_to_main":
        await state.set_state(UserStates.main_menu)
        await callback.message.edit_text(
            "Главное меню:",
            reply_markup=None
        )
        await callback.message.answer(
            "Выберите действие:",
            reply_markup=get_main_keyboard()
        )
    
    elif action == "back_to_list":
        await callback.message.edit_text(
            "📚 Все аниме:",
            reply_markup=get_anime_list_keyboard(0)
        )
    
    elif action.startswith("back_to_anime_"):
        anime_id = int(action.split("_")[3])
        anime = get_anime_by_id(anime_id)
        if anime:
            await handle_view_anime(callback, state)
    
    elif action.startswith("back_to_episodes_"):
        anime_id = int(action.split("_")[3])
        anime = get_anime_by_id(anime_id)
        if anime:
            await callback.message.edit_text(
                f"🎬 <b>{anime.title}</b>\n\nВыберите серию:",
                parse_mode="HTML",
                reply_markup=get_episodes_keyboard(anime_id, 0)
            )
    
    elif action == "back_to_library":
        user = get_or_create_user(callback.from_user.id)
        watching = [aid for aid, status in user.watch_status.items() if status == "watching"]
        completed = [aid for aid, status in user.watch_status.items() if status == "completed"]
        
        stats_text = (
            f"📊 Ваша библиотека:\n\n"
            f"📺 Смотрю: {len(watching)}\n"
            f"✅ Завершено: {len(completed)}\n"
            f"⭐ Избранное: {len(user.favorites)}\n"
        )
        
        await callback.message.edit_text(
            stats_text,
            reply_markup=get_library_keyboard(callback.from_user.id)
        )
    
    await callback.answer()

@dp.callback_query(F.data.startswith("page_"))
async def handle_page_navigation(callback: CallbackQuery):
    """Навигация по страницам списка аниме"""
    page = int(callback.data.split("_")[1])
    await callback.message.edit_reply_markup(
        reply_markup=get_anime_list_keyboard(page)
    )
    await callback.answer()

@dp.callback_query(F.data.startswith("ep_page_"))
async def handle_ep_page_navigation(callback: CallbackQuery):
    """Навигация по страницам серий"""
    _, _, anime_id, page = callback.data.split("_")
    anime_id = int(anime_id)
    page = int(page)
    
    anime = get_anime_by_id(anime_id)
    if anime:
        await callback.message.edit_reply_markup(
            reply_markup=get_episodes_keyboard(anime_id, page)
        )
    
    await callback.answer()

@dp.callback_query(F.data.startswith("search_page_"))
async def handle_search_page_navigation(callback: CallbackQuery, state: FSMContext):
    """Навигация по страницам результатов поиска"""
    page = int(callback.data.split("_")[2])
    await show_search_results(callback.message, state, page)
    await callback.answer()

# Админ обработчики
@dp.callback_query(F.data == "admin_add_anime")
async def handle_admin_add_anime(callback: CallbackQuery, state: FSMContext):
    """Начало добавления аниме"""
    await state.set_state(AdminStates.add_anime_title)
    await callback.message.edit_text(
        "👑 Добавление нового аниме\n\nВведите название аниме:"
    )
    await callback.answer()

@dp.message(AdminStates.add_anime_title)
async def handle_anime_title(message: Message, state: FSMContext):
    """Обработка названия аниме"""
    if len(message.text) < 2:
        await message.answer("Название должно содержать минимум 2 символа. Попробуйте еще раз:")
        return
    
    await state.update_data(title=message.text)
    await state.set_state(AdminStates.add_anime_description)
    await message.answer("Введите описание аниме:")

@dp.message(AdminStates.add_anime_description)
async def handle_anime_description(message: Message, state: FSMContext):
    """Обработка описания аниме"""
    if len(message.text) < 10:
        await message.answer("Описание должно содержать минимум 10 символов. Попробуйте еще раз:")
        return
    
    await state.update_data(description=message.text)
    await state.set_state(AdminStates.add_anime_genres)
    
    # Создаем клавиатуру для выбора жанров
    builder = InlineKeyboardBuilder()
    for genre in GENRES:
        builder.add(InlineKeyboardButton(text=genre, callback_data=f"genre_{genre}"))
    builder.add(InlineKeyboardButton(text="✅ Готово", callback_data="genres_done"))
    builder.adjust(2)
    
    await message.answer("Выберите жанры (можно несколько):", reply_markup=builder.as_markup())

@dp.callback_query(F.data.startswith("genre_"), AdminStates.add_anime_genres)
async def handle_genre_selection(callback: CallbackQuery, state: FSMContext):
    """Выбор жанров"""
    genre = callback.data.split("_", 1)[1]
    data = await state.get_data()
    selected_genres = data.get("genres", [])
    
    if genre in selected_genres:
        selected_genres.remove(genre)
        await callback.answer(f"❌ {genre} удален")
    else:
        selected_genres.append(genre)
        await callback.answer(f"✅ {genre} добавлен")
    
    await state.update_data(genres=selected_genres)
    
    # Обновляем сообщение с текущим выбором
    selected_text = f"Выбрано: {', '.join(selected_genres)}" if selected_genres else "Жанры не выбраны"
    await callback.message.edit_text(
        f"Выберите жанры (можно несколько):\n\n{selected_text}",
        reply_markup=callback.message.reply_markup
    )

@dp.callback_query(F.data == "genres_done", AdminStates.add_anime_genres)
async def handle_genres_done(callback: CallbackQuery, state: FSMContext):
    """Завершение выбора жанров"""
    data = await state.get_data()
    if not data.get("genres"):
        await callback.answer("Выберите хотя бы один жанр!")
        return
    
    await state.set_state(AdminStates.add_anime_year)
    await callback.message.edit_text("Введите год выпуска аниме:")
    await callback.answer()

@dp.message(AdminStates.add_anime_year)
async def handle_anime_year(message: Message, state: FSMContext):
    """Обработка года выпуска"""
    try:
        year = int(message.text)
        if year < 1900 or year > datetime.now().year + 1:
            raise ValueError
    except ValueError:
        await message.answer(f"Введите корректный год (1900-{datetime.now().year + 1}):")
        return
    
    await state.update_data(year=year)
    await state.set_state(AdminStates.add_anime_status)
    
    # Клавиатура для выбора статуса
    builder = InlineKeyboardBuilder()
    for status in STATUSES:
        builder.add(InlineKeyboardButton(text=status.capitalize(), callback_data=f"status_{status}"))
    builder.adjust(2)
    
    await message.answer("Выберите статус аниме:", reply_markup=builder.as_markup())

@dp.callback_query(F.data.startswith("status_"), AdminStates.add_anime_status)
async def handle_anime_status(callback: CallbackQuery, state: FSMContext):
    """Выбор статуса аниме"""
    status = callback.data.split("_", 1)[1]
    await state.update_data(status=status)
    await state.set_state(AdminStates.add_anime_cover)
    
    await callback.message.edit_text(
        "Отправьте обложку аниме (фото) или нажмите /skip чтобы пропустить:"
    )
    await callback.answer()

@dp.message(F.photo, AdminStates.add_anime_cover)
async def handle_anime_cover_photo(message: Message, state: FSMContext):
    """Обработка обложки (фото)"""
    cover_file_id = message.photo[-1].file_id
    await state.update_data(cover_file_id=cover_file_id)
    await finish_anime_creation(message, state)

@dp.message(Command("skip"), AdminStates.add_anime_cover)
async def handle_skip_cover(message: Message, state: FSMContext):
    """Пропуск добавления обложки"""
    await finish_anime_creation(message, state)

async def finish_anime_creation(message: Message, state: FSMContext):
    """Завершение создания аниме"""
    data = await state.get_data()
    
    # Создаем новый объект Anime
    new_anime = Anime(
        id=get_next_anime_id(),
        title=data['title'],
        description=data['description'],
        genres=data['genres'],
        year=data['year'],
        status=data['status'],
        cover_file_id=data.get('cover_file_id')
    )
    
    # Добавляем в список
    anime_list.append(new_anime)
    save_data()
    
    # Возвращаемся в админ-панель
    await state.set_state(AdminStates.menu)
    
    success_text = (
        f"✅ Аниме <b>{new_anime.title}</b> успешно добавлено!\n\n"
        f"ID: {new_anime.id}\n"
        f"Жанры: {', '.join(new_anime.genres)}\n"
        f"Год: {new_anime.year}\n"
        f"Статус: {new_anime.status}"
    )
    
    await message.answer(success_text, parse_mode="HTML")
    await message.answer("👑 Админ-панель:", reply_markup=get_admin_keyboard())

# Добавление серий
@dp.callback_query(F.data == "admin_add_episode")
async def handle_admin_add_episode(callback: CallbackQuery, state: FSMContext):
    """Начало добавления серии"""
    if not anime_list:
        await callback.answer("Сначала добавьте аниме!")
        return
    
    await state.set_state(AdminStates.add_episode_select_anime)
    
    # Создаем клавиатуру с аниме
    builder = InlineKeyboardBuilder()
    for anime in anime_list[:10]:  # Ограничиваем показ
        builder.add(InlineKeyboardButton(
            text=f"{anime.title}",
            callback_data=f"select_anime_{anime.id}"
        ))
    
    builder.row(InlineKeyboardButton(text="🔙 Назад", callback_data="admin_back"))
    builder.adjust(1)
    
    await callback.message.edit_text("Выберите аниме:", reply_markup=builder.as_markup())
    await callback.answer()

@dp.callback_query(F.data.startswith("select_anime_"), AdminStates.add_episode_select_anime)
async def handle_select_anime_for_episode(callback: CallbackQuery, state: FSMContext):
    """Выбор аниме для добавления серии"""
    anime_id = int(callback.data.split("_")[2])
    await state.update_data(anime_id=anime_id)
    await state.set_state(AdminStates.add_episode_number)
    
    anime = get_anime_by_id(anime_id)
    await callback.message.edit_text(f"Введите номер серии для аниме <b>{anime.title}</b>:", parse_mode="HTML")
    await callback.answer()

@dp.message(AdminStates.add_episode_number)
async def handle_episode_number(message: Message, state: FSMContext):
    """Обработка номера серии"""
    try:
        episode_num = int(message.text)
        if episode_num < 1:
            raise ValueError
    except ValueError:
        await message.answer("Введите корректный номер серии (целое число больше 0):")
        return
    
    await state.update_data(episode_num=episode_num)
    await state.set_state(AdminStates.add_episode_dub)
    await message.answer("Введите название студии озвучки:")

@dp.message(AdminStates.add_episode_dub)
async def handle_episode_dub(message: Message, state: FSMContext):
    """Обработка студии озвучки"""
    if len(message.text) < 2:
        await message.answer("Название студии должно содержать минимум 2 символа. Попробуйте еще раз:")
        return
    
    await state.update_data(dub_team=message.text)
    await state.set_state(AdminStates.add_episode_file_type)
    
    # Клавиатура для выбора типа файла
    builder = InlineKeyboardBuilder()
    builder.add(
        InlineKeyboardButton(text="🎥 Видео", callback_data="filetype_video"),
        InlineKeyboardButton(text="📄 Документ", callback_data="filetype_document"),
        InlineKeyboardButton(text="🔗 Ссылка", callback_data="filetype_url")
    )
    builder.adjust(1)
    
    await message.answer("Выберите тип контента:", reply_markup=builder.as_markup())

@dp.callback_query(F.data.startswith("filetype_"), AdminStates.add_episode_file_type)
async def handle_file_type(callback: CallbackQuery, state: FSMContext):
    """Выбор типа файла"""
    file_type = callback.data.split("_")[1]
    await state.update_data(file_type=file_type)
    
    instructions = {
        "video": "Отправьте видео файл",
        "document": "Отправьте документ (видео файл)",
        "url": "Отправьте ссылку на видео"
    }
    
    await state.set_state(AdminStates.add_episode_content)
    await callback.message.edit_text(f"{instructions[file_type]}:")
    await callback.answer()

@dp.message(AdminStates.add_episode_content)
async def handle_episode_content(message: Message, state: FSMContext):
    """Обработка контента серии"""
    data = await state.get_data()
    file_type = data['file_type']
    
    file_id = None
    file_name = None
    
    if file_type == "video" and message.video:
        file_id = message.video.file_id
        file_name = message.video.file_name
    elif file_type == "document" and message.document:
        file_id = message.document.file_id
        file_name = message.document.file_name
    elif file_type == "url" and message.text:
        file_id = message.text
        # Простая валидация URL
        if not (file_id.startswith("http://") or file_id.startswith("https://")):
            await message.answer("Введите корректную ссылку (начинающуюся с http:// или https://):")
            return
    else:
        await message.answer(f"Пожалуйста, отправьте {'ссылку' if file_type == 'url' else file_type}:")
        return
    
    # Создаем новый объект Episode
    new_episode = Episode(
        id=get_next_episode_id(),
        anime_id=data['anime_id'],
        episode_num=data['episode_num'],
        dub_team=data['dub_team'],
        file_id=file_id,
        file_type=file_type,
        file_name=file_name
    )
    
    # Добавляем в список
    episodes_list.append(new_episode)
    save_data()
    
    # Возвращаемся в админ-панель
    await state.set_state(AdminStates.menu)
    
    anime = get_anime_by_id(data['anime_id'])
    success_text = (
        f"✅ Серия успешно добавлена!\n\n"
        f"Аниме: <b>{anime.title}</b>\n"
        f"Серия: {data['episode_num']}\n"
        f"Озвучка: {data['dub_team']}\n"
        f"Тип: {file_type}"
    )
    
    await message.answer(success_text, parse_mode="HTML")
    await message.answer("👑 Админ-панель:", reply_markup=get_admin_keyboard())

# Статистика
@dp.callback_query(F.data == "admin_stats")
async def handle_admin_stats(callback: CallbackQuery):
    """Показать статистику"""
    total_episodes = len(episodes_list)
    total_users = len(users_data)
    
    # Распределение по типам файлов
    file_types = {}
    for ep in episodes_list:
        file_types[ep.file_type] = file_types.get(ep.file_type, 0) + 1
    
    stats_text = (
        f"📊 Статистика AnimeHub Bot:\n\n"
        f"🎬 Аниме в базе: {len(anime_list)}\n"
        f"🎞️ Всего серий: {total_episodes}\n"
        f"👥 Пользователей: {total_users}\n\n"
        f"📁 Распределение типов файлов:\n"
    )
    
    for file_type, count in file_types.items():
        stats_text += f"  • {file_type}: {count}\n"
    
    # Последние добавления
    latest_anime = sorted(anime_list, key=lambda x: x.date_added, reverse=True)[:3]
    stats_text += f"\n🆕 Последние добавления:\n"
    for anime in latest_anime:
        stats_text += f"  • {anime.title} ({anime.year})\n"
    
    await callback.message.edit_text(stats_text)
    await callback.answer()

# Навигация в админ-панели
@dp.callback_query(F.data == "admin_back")
async def handle_admin_back(callback: CallbackQuery, state: FSMContext):
    """Возврат в админ-панель"""
    await state.set_state(AdminStates.menu)
    await callback.message.edit_text("👑 Админ-панель:", reply_markup=get_admin_keyboard())
    await callback.answer()

# Запуск бота
async def main():
    logger.info("Запуск бота AnimeHub...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    import asyncio
    asyncio.run(main())