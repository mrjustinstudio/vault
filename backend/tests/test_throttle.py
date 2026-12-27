from thevault.login_throttle import LoginThrottle


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def test_locks_one_address_after_five_wrong_passwords():
    clock = Clock()
    t = LoginThrottle(clock=clock)
    for _ in range(4):
        t.failed("a")
    assert t.retry_after("a") == 0
    t.failed("a")
    assert t.retry_after("a") == 15 * 60
    assert t.retry_after("b") == 0
    clock.t += 15 * 60
    assert t.retry_after("a") == 0


def test_closes_sign_in_for_everyone_after_twenty():
    clock = Clock()
    t = LoginThrottle(clock=clock)
    for i in range(20):
        t.failed(f"10.0.0.{i}")
    assert t.retry_after("somebody-new") > 0


def test_a_right_password_clears_the_count():
    t = LoginThrottle(clock=Clock())
    for _ in range(4):
        t.failed("a")
    t.succeeded("a")
    for _ in range(4):
        t.failed("a")
    assert t.retry_after("a") == 0
