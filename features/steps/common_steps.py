from behave import then

@then('должна возникнуть ошибка "{error_msg}"')
def step_then_error(context, error_msg):
    assert context.error == error_msg, f"Ожидалась ошибка '{error_msg}', но получено '{context.error}'"