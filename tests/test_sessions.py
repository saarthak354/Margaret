from backend.sessions import SessionStore, Turn


def test_session_keeps_order_and_version():
    store = SessionStore(ttl=60)
    key = store.create()
    store.append(key, Turn("student", "Hello"), 0)
    store.append(key, Turn("margaret", "Good morning"), 1)
    assert store.history(key) == (
        Turn("student", "Hello"),
        Turn("margaret", "Good morning"),
    )


def test_stale_version_is_rejected():
    store = SessionStore(ttl=60)
    key = store.create()
    store.append(key, Turn("student", "Hello"), 0)
    try:
        store.append(key, Turn("student", "Again"), 0)
    except ValueError as error:
        assert "Stale" in str(error)
    else:
        raise AssertionError("expected stale version to fail")


def test_delete_removes_session():
    store = SessionStore(ttl=60)
    key = store.create()
    store.delete(key)
    try:
        store.history(key)
    except KeyError:
        pass
    else:
        raise AssertionError("expected deleted session to be unavailable")
