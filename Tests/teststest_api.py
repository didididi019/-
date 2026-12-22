def test_register_and_login(client):
    res = client.post("/auth/register", json={"email": "a@b.ru", "password": "123456"})
    assert res.status_code == 201
    assert "access_token" in res.json()

    res = client.post("/auth/login", json={"email": "a@b.ru", "password": "123456"})
    assert res.status_code == 200

    res = client.post("/auth/login", json={"email": "a@b.ru", "password": "wrong-pass"})
    assert res.status_code == 401


def test_message_saves_both_messages(client):
    session_id = client.post("/chat/session").json()["id"]
    res = client.post("/chat/message", json={"session_id": session_id, "text": "Привет"})
    assert res.status_code == 200
    assert res.json()["sender"] == "bot"

    res = client.post("/chat/message", json={"session_id": session_id, "text": ""})
    assert res.status_code == 422  # пустое сообщение отклоняется валидацией

    res = client.post("/chat/message", json={"session_id": 99999, "text": "Привет"})
    assert res.status_code == 404  # несуществующая сессия


def test_history_access(client, auth_headers):
    session_id = client.post("/chat/session", headers=auth_headers).json()["id"]
    client.post("/chat/message", json={"session_id": session_id, "text": "Доставка?"}, headers=auth_headers)

    res = client.get(f"/chat/history/{session_id}", headers=auth_headers)
    assert res.status_code == 200
    messages = res.json()["messages"]
    assert len(messages) == 2  # оба сообщения сохранены
    assert messages[0]["sender"] == "user"
    assert messages[1]["sender"] == "bot"

    # чужой пользователь не видит чужую историю
    other = client.post("/auth/register", json={"email": "x@y.ru", "password": "123456"}).json()
    res = client.get(
        f"/chat/history/{session_id}",
        headers={"Authorization": f"Bearer {other['access_token']}"},
    )
    assert res.status_code == 403

    # без токена история недоступна
    assert client.get(f"/chat/history/{session_id}").status_code == 401