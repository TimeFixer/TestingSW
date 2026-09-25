# app/logic.py

class ATM:
    def __init__(self, balance: float):
        self.balance = balance

    def withdraw(self, amount: float):
        if amount > self.balance:
            raise ValueError("Недостаточно средств")
        self.balance -= amount
        return self.balance


class UserAccount:
    def __init__(self, correct_password: str):
        self.correct_password = correct_password
        self.failed_attempts = 0
        self.is_locked = False

    def login(self, password: str):
        if self.is_locked:
            raise ValueError("Аккаунт заблокирован")
        if password != self.correct_password:
            self.failed_attempts += 1
            if self.failed_attempts >= 3:
                self.is_locked = True
            raise ValueError("Неверный пароль")
        # Успешный вход сбрасывает счетчик попыток
        self.failed_attempts = 0
        return True


class CoffeeMachine:
    def __init__(self, milk_ml: int):
        self.milk_ml = milk_ml

    def make_cappuccino(self):
        required_milk = 150
        if self.milk_ml < required_milk:
            raise ValueError("Нехватка молока")
        self.milk_ml -= required_milk
        return "Капучино готов"