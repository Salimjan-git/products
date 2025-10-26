
from aiogram.fsm.state import StatesGroup, State

class RegisterStates(StatesGroup):
    waiting_for_name = State()

class AddDishStates(StatesGroup):
    waiting_for_photo = State()
    waiting_for_info = State()

class UpdateDishStates(StatesGroup):
    waiting_for_info = State()