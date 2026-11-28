"""Integration tests for Flask WSGI webhook and Telegram update handlers."""

from __future__ import annotations

from unittest.mock import MagicMock

from telebot.types import Update

from app.models import GameSession, GroupPoll, GroupSettings, PlayerProfile
from app.web import create_app


def _msg_update(
    update_id: int,
    *,
    chat_id: int,
    chat_type: str,
    user_id: int,
    text: str,
    first_name: str = "Sina",
    reply_to_msg_id: int | None = None,
    reply_from_id: int | None = None,
) -> dict:
    msg: dict = {
        "message_id": update_id * 10,
        "date": 1764150000,
        "chat": {"id": chat_id, "type": chat_type, "title": "Friends Group" if chat_type != "private" else None},
        "from": {"id": user_id, "is_bot": False, "first_name": first_name, "username": f"u{user_id}"},
        "text": text,
    }
    if reply_to_msg_id is not None:
        msg["reply_to_message"] = {
            "message_id": reply_to_msg_id,
            "date": 1764150000,
            "chat": msg["chat"],
            "from": {"id": reply_from_id or 999999, "is_bot": True, "first_name": "Hooshang"},
            "text": "bot message",
        }
    return {"update_id": update_id, "message": msg}


def _cb_update(
    update_id: int,
    *,
    chat_id: int,
    message_id: int,
    user_id: int,
    data: str,
    first_name: str = "Sina",
) -> dict:
    return {
        "update_id": update_id,
        "callback_query": {
            "id": f"cb_{update_id}",
            "from": {"id": user_id, "is_bot": False, "first_name": first_name},
            "chat_instance": "inst_1",
            "data": data,
            "message": {
                "message_id": message_id,
                "date": 1764150000,
                "chat": {"id": chat_id, "type": "supergroup", "title": "Friends Group"},
                "text": "interactive",
            },
        },
    }


def test_flask_webhook_security_and_dispatch(settings, db, bot_bundle) -> None:
    bot, _ = bot_bundle
    flask_app = create_app(settings=settings, db=db, bot=bot)
    client = flask_app.test_client()

    health = client.get("/")
    assert health.status_code == 200
    assert health.get_json()["status"] == "ok"

    # Wrong path secret -> 403
    bad_path = client.post("/webhook/wrong-secret", json={"update_id": 1})
    assert bad_path.status_code == 403

    # Correct path secret, missing/wrong Telegram header secret -> 403
    bad_hdr = client.post(f"/webhook/{settings.resolved_webhook_path_secret}", json={"update_id": 1})
    assert bad_hdr.status_code == 403

    # Invalid JSON -> 400
    bad_json = client.post(
        f"/webhook/{settings.resolved_webhook_path_secret}",
        data="not-json",
        headers={"X-Telegram-Bot-Api-Secret-Token": settings.webhook_secret},
    )
    assert bad_json.status_code == 400

    # Valid /start private update -> 200 and sends Add-to-Group welcome button
    payload = _msg_update(1, chat_id=55, chat_type="private", user_id=55, text="/start")
    ok_resp = client.post(
        f"/webhook/{settings.resolved_webhook_path_secret}",
        json=payload,
        headers={"X-Telegram-Bot-Api-Secret-Token": settings.webhook_secret},
    )
    assert ok_resp.status_code == 200
    assert bot.send_message.called
    markup = bot.send_message.call_args.kwargs["reply_markup"]
    btn_urls = [btn.url for row in markup.keyboard for btn in row if btn.url]
    assert any("startgroup=true" in url for url in btn_urls)


def test_group_commands_admin_settings_and_riddle_reply(db, bot_bundle) -> None:
    bot, _ = bot_bundle
    chat_id = -100777

    # /ttt launches a game, non-creator cannot cancel, creator can cancel
    bot.process_new_updates([Update.de_json(_msg_update(1, chat_id=chat_id, chat_type="supergroup", user_id=10, text="/ttt"))])
    with db.session() as session:
        gs = session.query(GameSession).filter_by(chat_id=chat_id, game_type="ttt").one()
        assert gs.status == "lobby"
        game_msg_id = gs.message_id

    # Non-admin non-creator tries /cancelgame
    bot.process_new_updates([Update.de_json(_msg_update(2, chat_id=chat_id, chat_type="supergroup", user_id=99, text="/cancelgame"))])
    with db.session() as session:
        assert session.query(GameSession).filter_by(chat_id=chat_id, status="lobby").count() == 1

    # Creator cancels via /cancelgame
    bot.process_new_updates([Update.de_json(_msg_update(3, chat_id=chat_id, chat_type="supergroup", user_id=10, text="/cancelgame"))])
    with db.session() as session:
        assert session.query(GameSession).filter_by(chat_id=chat_id, status="cancelled").count() == 1
        assert game_msg_id is not None

    # Admin switches group language to English via settings callback
    bot.get_chat_member = MagicMock(return_value=MagicMock(status="administrator"))
    bot.process_new_updates([Update.de_json(_cb_update(4, chat_id=chat_id, message_id=900, user_id=10, data="set:lang"))])
    with db.session() as session:
        cfg = session.get(GroupSettings, chat_id)
        assert cfg is not None
        assert cfg.language == "en"

    # /riddle + direct reply with correct answer awards +30 coins
    bot.process_new_updates([Update.de_json(_msg_update(5, chat_id=chat_id, chat_type="supergroup", user_id=10, text="/riddle"))])
    with db.session() as session:
        riddle = session.query(GroupPoll).filter_by(chat_id=chat_id, poll_type="riddle").one()
        answer = riddle.get_payload()["answer"]
        riddle_msg_id = riddle.message_id

    bot.process_new_updates([
        Update.de_json(
            _msg_update(
                6,
                chat_id=chat_id,
                chat_type="supergroup",
                user_id=20,
                text=answer,
                first_name="Nadia",
                reply_to_msg_id=riddle_msg_id,
            )
        )
    ])
    with db.session() as session:
        riddle_after = session.query(GroupPoll).filter_by(chat_id=chat_id, poll_type="riddle").one()
        assert riddle_after.is_closed is True
        prof = session.query(PlayerProfile).filter_by(chat_id=chat_id, user_id=20).one()
        assert prof.coins == 230  # 200 starter + 30 prize

    # /wyr live poll + voting callback + /tod circle + join & spin
    bot.process_new_updates([Update.de_json(_msg_update(7, chat_id=chat_id, chat_type="supergroup", user_id=10, text="/wyr"))])
    with db.session() as session:
        wyr = session.query(GroupPoll).filter_by(chat_id=chat_id, poll_type="wyr").one()
        wyr_id = wyr.id
        wyr_msg_id = wyr.message_id

    bot.process_new_updates([
        Update.de_json(_cb_update(8, chat_id=chat_id, message_id=wyr_msg_id, user_id=10, data=f"poll:wyr:{wyr_id}:A")),
        Update.de_json(_cb_update(9, chat_id=chat_id, message_id=wyr_msg_id, user_id=20, data=f"poll:wyr:{wyr_id}:B")),
    ])
    with db.session() as session:
        wyr_after = session.get(GroupPoll, wyr_id)
        assert wyr_after is not None
        assert len(wyr_after.votes) == 2

    # /daily & /top smoke check
    bot.process_new_updates([
        Update.de_json(_msg_update(10, chat_id=chat_id, chat_type="supergroup", user_id=20, text="/daily")),
        Update.de_json(_msg_update(11, chat_id=chat_id, chat_type="supergroup", user_id=20, text="/top")),
    ])
    with db.session() as session:
        prof_after = session.query(PlayerProfile).filter_by(chat_id=chat_id, user_id=20).one()
        assert prof_after.coins == 330  # 230 + 100 daily reward
