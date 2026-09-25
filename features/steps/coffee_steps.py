from behave import given, when
from app.logic import CoffeeMachine

@given('в кофемашине осталось {milk:d} мл молока')
def step_given_milk(context, milk):
    context.machine = CoffeeMachine(milk)

@when('я заказываю капучино')
def step_when_order_cappuccino(context):
    try:
        context.result = context.machine.make_cappuccino()
        context.error = None
    except ValueError as e:
        context.error = str(e)