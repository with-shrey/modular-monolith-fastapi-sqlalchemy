from app.infrastructure.auth.password import hash_password, verify_password


def test_hash_and_verify() -> None:
    hashed = hash_password("secret123")
    assert verify_password("secret123", hashed)


def test_wrong_password_fails() -> None:
    hashed = hash_password("correct")
    assert not verify_password("wrong", hashed)


def test_hash_is_not_plaintext() -> None:
    hashed = hash_password("password")
    assert hashed != "password"
    assert hashed.startswith("$2b$")
