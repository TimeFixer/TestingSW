from behave import given, when, then
from app.logic import UserAccount

@given('у пользователя правильный пароль "{password}"')
def step_given_password(context, password):
    context.account = UserAccount(password)

@when('пользователь вводит неверный пароль "{password}"')
def step_when_wrong_password(context, password):
    try:
        context.account.login(password)
        context.error = None
    except ValueError as e:
        context.error = str(e)

@then('аккаунт должен быть заблокирован')
def step_then_locked(context):
    assert context.account.is_locked is True

@then('при следующей попытке входа должна возникнуть ошибка "{error_msg}"')
def step_then_login_error(context, error_msg):
    try:
        context.account.login("any_password")
        context.error = None
    except ValueError as e:
        context.error = str(e)
    assert context.error == error_msg