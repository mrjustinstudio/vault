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


def test_guesses_from_the_internet_never_lock_out_home():
    """Part C: the everyone-lock spares home addresses, which keep their own limit."""
    t = LoginThrottle(clock=Clock())
    for i in range(20):
        t.failed(f"203.0.113.{i}")
    assert t.retry_after("198.51.100.7") > 0
    assert t.begin("198.51.100.7") > 0
    assert t.retry_after("192.168.1.10", home=True) == 0
    assert t.begin("192.168.1.10", home=True) == 0
    # Wrong tries at home count only for that address, never for everyone.
    t = LoginThrottle(clock=Clock())
    for _ in range(4):
        t.failed("192.168.1.20", home=True)
    assert t.retry_after("203.0.113.1") == 0


def test_a_try_is_counted_as_it_starts():
    """Tries sent at the same moment can't all get in before one is counted."""
    t = LoginThrottle(clock=Clock())
    assert [t.begin("a") for _ in range(5)] == [0] * 5
    assert t.begin("a") == 15 * 60
    t = LoginThrottle(clock=Clock())
    for _ in range(4):
        assert t.begin("a") == 0
    t.succeeded("a")  # the fourth was right
    assert all(t.begin("a") == 0 for _ in range(5))


def test_only_wrong_tries_count_for_everyone():
    t = LoginThrottle(clock=Clock())
    for i in range(30):  # right passwords, all at once from many places
        assert t.begin(f"1.2.3.{i}") == 0
    assert t.retry_after("somebody-new") == 0
    for i in range(20):
        t.begin(f"5.6.7.{i}")
        t.wrong(f"5.6.7.{i}")
    assert t.retry_after("somebody-new") > 0
    assert t.retry_after("192.168.1.2", home=True) == 0


def test_sign_in_stays_open_at_home_while_the_internet_is_locked_out(app, admin_client):
    from .conftest import ADMIN, client_for

    for i in range(20):
        r = client_for(app, f"1.2.3.{i}").post(
            "/api/auth/login", json={"username": "Boss", "password": "nope nope"}
        )
        assert r.status_code == 401
    r = client_for(app, "1.2.4.9").post("/api/auth/login", json=ADMIN)
    assert r.status_code == 429
    assert client_for(app).post("/api/auth/login", json=ADMIN).status_code == 200
