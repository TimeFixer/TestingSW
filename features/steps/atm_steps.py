from behave import given, when
from app.logic import ATM

@given('на счету банкомата {balance:d} рублей')
def step_given_atm_balance(context, balance):
    context.atm = ATM(balance)

@when('я пытаюсь снять {amount:d} рублей')
def step_when_withdraw(context, amount):
    try:
        context.atm.withdraw(amount)
        context.error = None
    except ValueError as e:
        context.error = str(e)

@then('баланс должен остаться {balance:d} рублей')
def step_then_balance_unchanged(context, balance):
    assert context.atm.balance == balance