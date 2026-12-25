"""Offline tests: a fake messaging room stands in for ChatGPT. Run: python3 -m unittest discover tests"""

import base64
import importlib.machinery
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.dont_write_bytecode = True
SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "orca-dot-bridge")


def load_bridge():
    loader = importlib.machinery.SourceFileLoader("bridge", SCRIPT)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("bridge", loader))
    loader.exec_module(module)
    return module


class FakeRoom:
    """Answers the same requests as chatgpt.com, at the level of bridge.http()."""

    def __init__(self, bridge):
        self.bridge = bridge
        self.messages = []
        self.uploads = []
        self.reads = []
        self.posts = []
        self.requests = []
        self.replies = []  # dot answers queued for the next sent message
        self.fail = {}  # path fragment -> list of errors to raise, first in first out
        self.lose_ack = 0
        self.files = {}
        self.clock = 0
        self.lock = threading.RLock()

    def stamp(self):
        self.clock += 1
        return "2026-01-01T00:%02d:%02d.%06dZ" % (self.clock // 60, self.clock % 60, self.clock)

    def add(self, who, text="", attachments=(), **extra):
        with self.lock:
            at = self.stamp()
            message = {
                "id": "m%d" % self.clock, "created_at": at, "updated_at": at, "role": "user",
                "account_user_id": {"dot": "calpico-member-1", "me": "user-1"}.get(who, who),
                "content": {"text": text, "attachments": list(attachments)},
                "reactions": {}, "deleted_at": None, "request_id": None,
            }
            message.update(extra)
            self.messages.append(message)
            return message

    def http(self, method, url, headers=None, data=None, timeout=20, limit=None):
        with self.lock:
            self.requests.append((method, url, dict(headers or {})))
            for fragment, errors in self.fail.items():
                if fragment in method + " " + url and errors:
                    raise errors.pop(0)
            return self.answer(method, url, data)

    def answer(self, method, url, data):
        if url.startswith("https://files.oaiusercontent.com/"):
            return self.files[url.rsplit("/", 1)[1]][2]
        path, _, query = url[len(self.bridge.BASE_URL):].partition("?")
        if path == "/tbo/primary":
            return json.dumps({"profile": {"id": "aeon", "messaging_room_id": "room"}}).encode()
        if path == "/messaging/rooms/room":
            return json.dumps({"creator_account_user_id": "user-1", "members": [
                {"account_user_id": "user-1"}, {"account_user_id": "calpico-member-1", "aeon_id": "aeon"}]}).encode()
        if path.startswith("/messaging/rooms/room/files/"):
            fid = path.rsplit("/", 1)[1]
            name, mime, _ = self.files[fid]
            return json.dumps({"id": fid, "name": name, "mime_type": mime,
                               "download_url": "https://files.oaiusercontent.com/" + fid}).encode()
        if path == "/messaging/rooms/room/files":
            self.uploads.append(data)
            return json.dumps({"id": "file-%d" % len(self.uploads)}).encode()
        if path == "/messaging/rooms/room/read":
            self.reads.append(json.loads(data)["last_read_at"])
            return b""
        assert path == "/messaging/rooms/room/messages", path
        if method == "POST":
            body = json.loads(data)
            self.posts.append(body)
            sent = next((m for m in self.messages if m["request_id"] == body["request_id"]), None)
            if sent is None:
                sent = self.add("me", body["content"]["text"], body["content"]["attachments"],
                                request_id=body["request_id"])
                for reply in self.replies:
                    reply(sent)
                self.replies = []
            if self.lose_ack:
                self.lose_ack -= 1
                raise self.bridge.ApiError(0, "timed out")
            return json.dumps(sent).encode()
        items = self.messages
        if "before=" in query:
            before = query.split("before=")[1].split("&")[0]
            items = items[:[m["id"] for m in items].index(before)]
        return json.dumps({"items": items[-20:]}).encode()


class BridgeCase(unittest.TestCase):
    def setUp(self):
        self.bridge = b = load_bridge()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = os.path.realpath(temp.name)
        b.STATE_DIR = os.path.join(self.dir, "state")
        b.FILES_DIR = os.path.join(self.dir, "downloads")
        b.AUTH_PATH = os.path.join(self.dir, "auth.json")
        with open(b.AUTH_PATH, "w") as f:
            json.dump({"tokens": {"access_token": "T", "account_id": "A"}}, f)
        b.TURN_POLL_SECS, b.QUIET_AFTER_REPLY_SECS = 0.01, 0.05
        b.NO_REPLY_TIMEOUT_SECS, b.MAX_TURN_SECS = 0.15, 1.0
        self.room = FakeRoom(b)
        b.http = self.room.http
        self.out = []
        b.send = self.out.append
        real_sleep = time.sleep
        patcher = mock.patch.object(b.time, "sleep", lambda s: real_sleep(min(s, 0.01)))
        patcher.start()
        self.addCleanup(patcher.stop)

    def session(self, cwd=""):
        return self.bridge.Session("s", cwd)

    def bubbles(self):
        """messageId -> text, in the order Orca would show them."""
        result = {}
        for item in self.out:
            if item.get("method") == "session/update":
                update = item["params"]["update"]
                result[update["messageId"]] = result.get(update["messageId"], "") + update["content"]["text"]
        return list(result.values())

    def bubble_items(self):
        """List of (messageId, text) in order of first appearance."""
        result = {}
        for item in self.out:
            if item.get("method") == "session/update":
                update = item["params"]["update"]
                result[update["messageId"]] = result.get(update["messageId"], "") + update["content"]["text"]
        return list(result.items())

    def stamp_for(self, message):
        return self.bridge.format_local_time(message["created_at"])

    def turn(self, session, *blocks):
        blocks = [{"type": "text", "text": b} if isinstance(b, str) else b for b in blocks]
        return session.run_turn(blocks, threading.Event())

    def write(self, name, data=b"hello"):
        path = os.path.join(self.dir, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        return path


class SyncTests(BridgeCase):
    def test_first_run_does_not_replay_history(self):
        for i in range(30):
            self.room.add("dot", "old %d" % i)
        session = self.session()
        session.sync()
        self.assertEqual(self.bubbles(), [])
        msg = self.room.add("dot", "new")
        session.sync()
        self.assertEqual(self.bubbles(), ["[%s] new" % self.stamp_for(msg)])

    def test_each_message_is_its_own_bubble_and_growth_appends(self):
        session = self.session()
        session.sync()
        first = self.room.add("dot", "Hel")
        session.sync()
        first["content"]["text"] = "Hello"
        second = self.room.add("dot", "Second")
        session.sync()
        session.sync()
        self.assertEqual(
            self.bubbles(),
            ["[%s] Hello" % self.stamp_for(first), "[%s] Second" % self.stamp_for(second)],
        )

    def test_rewritten_message_is_not_lost(self):
        session = self.session()
        session.sync()
        message = self.room.add("dot", "Thinking")
        session.sync()
        message["content"]["text"] = "The answer"
        session.sync()
        message["content"]["text"] = "The answer is 4"
        session.sync()
        s = self.stamp_for(message)
        self.assertEqual(self.bubbles(), ["[%s] Thinking" % s, "[%s] （dot 改了一条消息）\n\nThe answer is 4" % s])

    def test_plain_text_from_other_devices_is_not_quoted_but_dot_reply_shows(self):
        session = self.session()
        session.sync()
        self.room.add("me", "from phone")
        reply = self.room.add("dot", "reply to phone")
        session.sync()
        self.assertEqual(self.bubbles(), ["[%s] reply to phone" % self.stamp_for(reply)])

    def test_elsewhere_files_and_call_summaries_are_labeled_cleanly(self):
        session = self.session()
        session.sync()
        self.room.add("me", "", [{"type": "file", "file_id": "f1", "file": {"name": "IMG_9286.png"}}])
        self.room.add("me", "摘要内容", [{"type": "call", "call_id": "c1"}])
        session.sync()
        self.assertEqual(self.bubbles(), [
            "**你在其他设备发来的附件：**\n\n- IMG_9286.png",
            "**你在手机上的语音通话摘要：**\n\n> 摘要内容",
        ])

    def test_elsewhere_messages_never_land_in_an_active_turn(self):
        session = self.session()
        session.sync()
        self.room.add("me", "", [{"type": "file", "file_id": "f1", "file": {"name": "before.png"}}])
        self.room.replies = [lambda m: (
            self.room.add("me", "摘要", [{"type": "call"}]),
            self.room.add("dot", "dot answer"),
        )]
        self.turn(session, "from orca")
        self.assertEqual(self.bubbles(), ["dot answer"])
        session.sync()
        self.assertEqual(self.bubbles(), ["dot answer"])

    def test_next_chat_catches_up_capped_at_5_and_marks_older_seen(self):
        self.room.replies = [lambda m: self.room.add("dot", "hi")]
        self.turn(self.session(), "hello")
        self.out.clear()
        missed = []
        for i in range(12):
            self.room.add("me", "phone q %d" % i)
            missed.append(self.room.add("dot", "missed %d" % i))
        nxt = self.session()
        nxt.sync()
        items = self.bubble_items()
        # 1 short notice + 5 newest independent bubbles (plain-text phone turns do not consume the cap)
        self.assertEqual(len(items), 6)
        self.assertEqual(len({mid for mid, _ in items}), 6)
        self.assertIn("较早还有 7 条其他设备消息未展开", items[0][1])
        self.assertEqual(
            [text for _, text in items[1:]],
            ["[%s] missed %d" % (self.stamp_for(missed[i]), i) for i in range(7, 12)],
        )
        # Re-syncing must never re-emit skipped or already-shown messages.
        self.out.clear()
        nxt.sync()
        self.assertEqual(self.bubbles(), [])

    def test_backlog_at_or_under_cap_shows_all_without_notice(self):
        self.room.replies = [lambda m: self.room.add("dot", "hi")]
        self.turn(self.session(), "hello")
        self.out.clear()
        missed = []
        for i in range(5):
            self.room.add("me", "phone %d" % i)
            missed.append(self.room.add("dot", "reply %d" % i))
        self.session().sync()
        items = self.bubble_items()
        self.assertEqual(len(items), 5)
        self.assertEqual(len({mid for mid, _ in items}), 5)
        self.assertEqual(
            [text for _, text in items],
            ["[%s] reply %d" % (self.stamp_for(missed[i]), i) for i in range(5)],
        )

    def test_backlog_cap_is_configurable_via_env(self):
        with mock.patch.dict(os.environ, {"ORCA_DOT_MAX_CATCH_UP": "3"}):
            b = load_bridge()
        self.assertEqual(b.MAX_CATCH_UP_SHOWN, 3)
        with mock.patch.dict(os.environ, {"ORCA_DOT_MAX_CATCH_UP": "invalid"}):
            b2 = load_bridge()
        self.assertEqual(b2.MAX_CATCH_UP_SHOWN, 5)

    def test_unused_chat_does_not_swallow_missed_messages(self):
        self.turn(self.session(), "hello")
        late = self.room.add("dot", "late")
        self.session().sync()
        self.out.clear()
        self.session().sync()
        self.assertEqual(self.bubbles(), ["[%s] late" % self.stamp_for(late)])

    def test_deleted_and_foreign_messages_are_ignored(self):
        session = self.session()
        session.sync()
        self.room.add("dot", "gone", deleted_at="2026-01-01T00:00:00Z")
        self.room.add("someone-else", "hi")
        self.room.add("dot", "tool output", role="tool")
        session.sync()
        self.assertEqual(self.bubbles(), [])

    def test_steady_state_polls_one_page(self):
        session = self.session()
        session.sync()
        for i in range(60):
            self.room.add("dot", str(i))
            session.sync()
        self.room.requests.clear()
        session.sync()
        self.assertEqual(len(self.room.requests), 1)

    def test_idle_follow_survives_504_and_recovers(self):
        session = self.session()
        session.sync()
        self.room.fail["GET"] = [self.bridge.ApiError(504), self.bridge.ApiError(504)]
        late = self.room.add("dot", "after 504")
        t = threading.Thread(target=session.follow, daemon=True)
        t.start()
        deadline = time.time() + 2.0
        while not self.bubbles() and time.time() < deadline:
            session.wake.set()
            time.sleep(0.02)
        session.close()
        t.join(timeout=1.0)
        self.assertEqual(self.bubbles(), ["[%s] after 504" % self.stamp_for(late)])
        with open(os.path.join(self.bridge.STATE_DIR, "bridge.log"), encoding="utf-8") as f:
            logs = f.read()
        self.assertIn("idle sync failed", logs)
        self.assertIn("idle sync recovered", logs)
        self.assertNotIn("after 504", logs)


class TurnTests(BridgeCase):
    def test_reply_and_no_echo_of_own_message(self):
        session = self.session()
        self.room.replies = [lambda m: self.room.add("dot", "hi there")]
        self.assertEqual(self.turn(session, "hello"), "end_turn")
        session.sync()
        self.assertEqual(self.bubbles(), ["hi there"])
        self.assertEqual(self.room.posts[0]["content"], {"text": "hello", "attachments": []})
        self.assertEqual(self.room.reads, [self.room.messages[-1]["created_at"]])

    def test_in_turn_multi_message_reply_is_not_truncated_by_catch_up_cap(self):
        session = self.session()
        self.room.replies = [lambda m: [self.room.add("dot", "part %d" % i) for i in range(7)]]
        self.assertEqual(self.turn(session, "explain"), "end_turn")
        self.assertEqual(self.bubbles(), ["part %d" % i for i in range(7)])

    def test_backlog_is_strictly_separated_from_current_turn_reply(self):
        first = self.session()
        self.room.replies = [lambda m: self.room.add("dot", "init")]
        self.turn(first, "seed")
        self.out.clear()

        # 6 offline replies happen while Orca bridge is not running.
        offline = [self.room.add("dot", "offline %d" % i) for i in range(6)]

        # New bridge session receives a user message "1" -> reply must stay strictly in its own turn.
        resumed = self.session()
        self.room.replies = [lambda m: self.room.add("dot", "got it")]
        self.assertEqual(self.turn(resumed, "1"), "end_turn")
        self.assertEqual(self.bubbles(), ["got it"])
        self.assertTrue(resumed.has_pending_backlog())

        # Right after end_turn, backlog flushes OUTSIDE the turn: 1 notice + 5 newest independent bubbles.
        self.out.clear()
        emitted = resumed.flush_backlog()
        self.assertEqual(emitted, 5)
        items = self.bubble_items()
        self.assertEqual(len(items), 6)
        self.assertEqual(len({mid for mid, _ in items}), 6)
        self.assertIn("较早还有 1 条其他设备消息未展开", items[0][1])
        self.assertEqual(
            [text for _, text in items[1:]],
            ["[%s] offline %d" % (self.stamp_for(offline[i]), i) for i in range(1, 6)],
        )
        # Cursor is now saved; a subsequent session will not replay any of the 6 offline messages.
        self.out.clear()
        self.session().sync()
        self.assertEqual(self.bubbles(), [])

    def test_own_message_seen_before_its_acknowledgement_is_not_echoed(self):
        session = self.session()
        self.room.replies = [lambda m: session.sync()]
        self.turn(session, "hello")
        self.assertEqual(self.bubbles(), [])

    def test_lost_acknowledgement_does_not_send_twice(self):
        self.room.lose_ack = 1
        self.room.replies = [lambda m: self.room.add("dot", "once")]
        self.turn(self.session(), "hello")
        self.assertEqual(len(self.room.posts), 1)
        self.assertEqual(self.bubbles(), ["once"])

    def test_failed_send_retries_with_the_same_id(self):
        self.room.fail["POST"] = [self.bridge.ApiError(503)]
        self.turn(self.session(), "hello")
        self.assertEqual(len([m for m in self.room.messages if m["account_user_id"] == "user-1"]), 1)

    def test_failed_send_still_shows_missed_messages(self):
        self.turn(self.session(), "first")
        late = self.room.add("dot", "late reply")
        self.out.clear()
        self.room.fail["POST"] = [self.bridge.ApiError(401), self.bridge.ApiError(401)]
        s2 = self.session()
        self.turn(s2, "second")
        self.assertIn("登录已过期", self.bubbles()[0])
        s2.flush_backlog()
        shown = self.bubbles()
        self.assertEqual(len(shown), 2)
        self.assertEqual(shown[1], "[%s] late reply" % self.stamp_for(late))

    def test_offline_turn_reports_and_later_does_not_flood(self):
        for i in range(5):
            self.room.add("dot", "old %d" % i)
        session = self.session()
        self.room.fail["GET"] = [self.bridge.ApiError(0)] * 2
        self.turn(session, "hello")
        self.room.fail.clear()
        session.sync()
        self.assertEqual(len(self.bubbles()), 1)
        self.assertIn("网络连不上", self.bubbles()[0])

    def test_cancel_before_send_sends_nothing(self):
        cancel = threading.Event()
        cancel.set()
        result = self.session().run_turn([{"type": "text", "text": "hello"}], cancel)
        self.assertEqual((result, self.room.posts), ("cancelled", []))

    def test_reaction_only_answer_counts_as_reply(self):
        self.room.replies = [lambda m: m["reactions"].update({"calpico-member-1": "👍"})]
        self.turn(self.session(), "thanks")
        self.assertEqual(self.bubbles(), ["（dot 回应了 👍）"])


class AttachmentTests(BridgeCase):
    def test_orca_quoted_path_with_spaces_is_uploaded(self):
        path = self.write("Application Support/files/报告 v2.md", "正文".encode())
        self.turn(self.session(), '看一下\n\n@"%s"\n' % path)
        self.assertEqual(self.room.posts[0]["content"],
                         {"text": "看一下", "attachments": [{"type": "file", "file_id": "file-1"}]})
        self.assertIn('filename="报告 v2.md"'.encode(), self.room.uploads[0])
        self.assertIn("正文".encode(), self.room.uploads[0])

    def test_file_without_text(self):
        path = self.write("a.pdf")
        self.turn(self.session(), '@"%s"' % path)
        self.assertEqual(len(self.room.posts[0]["content"]["attachments"]), 1)

    def test_unquoted_path_followed_by_chinese_punctuation(self):
        path = self.write("a.md")
        prompt = self.bridge.read_prompt([{"type": "text", "text": "对比 @%s，然后总结" % path}])
        self.assertEqual((prompt.paths, prompt.text), ([path], "对比 《a.md》，然后总结"))

    def test_resource_link_uses_file_name_not_path(self):
        path = self.write("docs/a b.md")
        prompt = self.bridge.read_prompt([
            {"type": "text", "text": '改 @"docs/a b.md" 第三节'},
            {"type": "resource_link", "uri": "file://" + path.replace(" ", "%20"), "name": "docs/a b.md"}])
        self.assertEqual((prompt.paths, prompt.text), ([path], "改 《a b.md》 第三节"))

    def test_pasted_image_is_uploaded_once(self):
        data = b"\x89PNG fake"
        path = self.write("shot.png", data)
        self.turn(self.session(), 'look @"%s"' % path,
                  {"type": "image", "mimeType": "image/png", "data": base64.b64encode(data).decode()})
        self.assertEqual(len(self.room.uploads), 1)
        self.assertIn(b"Content-Type: image/png", self.room.uploads[0])

    def test_secrets_are_never_uploaded(self):
        for name in (".ssh/config", "id_ed25519", ".env.local", "codex/auth.json", "server.pem"):
            path = self.write(name)
            self.turn(self.session(), 'x @"%s"' % path)
        self.assertEqual(self.room.uploads, [])
        self.assertIn("密钥或登录凭据", self.bubbles()[0])

    def test_paths_inside_quoted_content_are_not_uploaded(self):
        path = self.write("private.txt")
        prompt = self.bridge.read_prompt([{"type": "resource", "resource": {
            "uri": "https://x/y.txt", "text": "see @%s" % path}}])
        self.assertEqual(prompt.paths, [])

    def test_failed_upload_falls_back_and_says_so(self):
        self.room.fail["POST https://chatgpt.com/backend-api/messaging/rooms/room/files"] = [self.bridge.ApiError(415)]
        self.turn(self.session(), 'x @"%s"' % self.write("n.txt", b"small text"))
        self.assertIn("small text", self.room.posts[0]["content"]["text"])
        self.assertIn("没有传上去", self.bubbles()[0])

    def test_too_many_files_are_reported(self):
        mentions = "\n".join('@"%s"' % self.write("f%d.txt" % i, b"%d" % i) for i in range(12))
        self.turn(self.session(), mentions)
        self.assertEqual(len(self.room.posts[0]["content"]["attachments"]), 10)
        self.assertIn("f11.txt", self.bubbles()[0])

    def test_files_from_dot_are_saved_and_linked(self):
        self.room.files = {"img": ("图 1.png", "image/png", b"PNG"), "doc": ("../../evil.pdf", "application/pdf", b"PDF")}
        session = self.session()
        session.sync()
        self.room.add("dot", "", [{"type": "file", "file_id": "img"}, {"type": "file", "file_id": "doc"}])
        session.sync()
        session.sync()
        image = os.path.join(self.bridge.FILES_DIR, "图 1.png")
        with open(image, "rb") as f:
            self.assertEqual(f.read(), b"PNG")
        self.assertEqual(sorted(os.listdir(self.bridge.FILES_DIR)), ["_.._evil.pdf", "图 1.png"])
        bubble, = self.bubbles()
        self.assertIn("![图 1.png](%s)" % image.replace(" ", "%20"), bubble)
        storage = [h for _, url, h in self.room.requests if "oaiusercontent" in url]
        self.assertTrue(storage and not any("Authorization" in h for h in storage))

    def test_same_name_downloads_do_not_overwrite(self):
        first = self.bridge.save_download("a.txt", "text/plain", b"1")
        second = self.bridge.save_download("a.txt", "text/plain", b"2")
        again = self.bridge.save_download("a.txt", "text/plain", b"1")
        self.assertNotEqual(first, second)
        self.assertEqual(first, again)

    def test_credentials_only_go_to_chatgpt(self):
        classify = self.bridge.classify_download
        self.assertEqual(classify("/backend-api/estuary/content?id=1")[0], "content")
        self.assertEqual(classify("https://x.blob.core.windows.net/a?sig=1")[0], "storage")
        for link in ("https://evil.com/estuary/content", "http://chatgpt.com/estuary/content", "//evil.com/a",
                     "https://chatgpt.com/backend-api/me", "https://user@chatgpt.com/estuary/content",
                     "https://oaiusercontent.com.evil.com/a", "file:///etc/passwd", None):
            self.assertIsNone(classify(link), link)


class PromptTests(BridgeCase):
    def test_orca_wrappers_are_removed(self):
        strip = self.bridge.strip_orca_wrappers
        self.assertEqual(strip("[Orca: context]\n<<<\nnotes\n>>>\n\nhello"), "hello")
        self.assertEqual(strip("[Orca rules update: a\nb Explain a feature when it comes up.\n\nhello"), "hello")
        self.assertEqual(strip("[Orca: one]\n[Orca: two]\nhello"), "hello")
        self.assertEqual(strip("Orca: you were just created. Start your first-run setup."), "")

    def test_first_run_block_never_reaches_dot(self):
        strip = self.bridge.strip_orca_wrappers
        block = (
            "<orca-first-run>\n\n[Orca: you are in your first run. They no longer apply.]\n\n## First run\n\n"
            "- You are new.\n- Don't give a tour. Explain a feature when it comes up.\n\n</orca-first-run>\n\n"
        )
        kickoff = "Orca: you were just created. Start your first-run setup."
        self.assertEqual(strip(block + kickoff), "")
        self.assertEqual(strip(block + "hello"), "hello")
        self.assertEqual(strip(block + "[Orca: notes]\n<<<\nx\n>>>\n\nhello"), "hello")
        self.assertEqual(strip("[Orca: notes]\n" + block + "hello"), "hello")
        self.assertEqual(strip("what does <orca-first-run> mean?"), "what does <orca-first-run> mean?")

    def test_user_text_that_looks_similar_is_kept(self):
        self.assertEqual(self.bridge.strip_orca_wrappers("[Orca 怎么用]\n教我"), "[Orca 怎么用]\n教我")

    def test_memory_tidy_up_echoes_this_bots_file(self):
        self.write("MEMORY.md", b"# Memory\n- fact")
        session = self.session(self.dir)
        self.bridge.echo_memory(session)
        self.assertEqual(self.bubbles(), ["BEGIN MEMORY.md\n# Memory\n- fact\nEND MEMORY.md\n"])

    def test_memory_tidy_up_never_invents_content(self):
        self.bridge.echo_memory(self.session(os.path.join(self.dir, "missing")))
        self.bridge.echo_memory(self.session(""))
        self.assertEqual(self.bubbles(), [])

    def test_timestamps(self):
        ts = self.bridge.parse_ts
        self.assertLess(ts("2026-01-01T00:00:00Z"), ts("2026-01-01T00:00:00.5Z"))
        self.assertEqual(ts("2026-01-01T08:00:00+08:00"), ts("2026-01-01T00:00:00.000000Z"))

    def test_local_time_formatting_and_markdown_safe_prefix(self):
        from datetime import datetime, timedelta, timezone
        tz8 = timezone(timedelta(hours=8))
        now = datetime(2026, 6, 15, 8, 30, tzinfo=timezone.utc)
        self.assertEqual(self.bridge.format_local_time("2026-06-15T07:12:00Z", now=now, tz=tz8), "15:12")
        self.assertEqual(self.bridge.format_local_time("2026-06-14T15:40:00Z", now=now, tz=tz8), "06-14 23:40")
        self.assertEqual(self.bridge.prefix_time("hello", "15:12"), "[15:12] hello")
        self.assertEqual(self.bridge.prefix_time("# Heading", "15:12"), "[15:12]\n\n# Heading")
        self.assertEqual(self.bridge.prefix_time("- item", "15:12"), "[15:12]\n\n- item")


class SessionLifecycleTests(BridgeCase):
    def test_session_load_restores_silently_and_starts_follow(self):
        self.bridge.POST_TURN_FLUSH_DELAY_SECS = 0.02
        self.room.replies = [lambda m: self.room.add("dot", "hi")]
        self.turn(self.session(), "seed")
        self.out.clear()

        msg = self.room.add("dot", "phone reply")
        self.bridge.handle({"jsonrpc": "2.0", "id": 10, "method": "session/load",
                            "params": {"sessionId": "saved-1", "cwd": self.dir}})
        # Response is immediate with models and NO replay updates before responding.
        self.assertEqual(self.out[0]["id"], 10)
        self.assertIn("models", self.out[0]["result"])
        self.assertEqual(self.bubbles(), [])

        deadline = time.time() + 1.5
        while not self.bubbles() and time.time() < deadline:
            time.sleep(0.02)
        with self.bridge.sessions_lock:
            loaded = self.bridge.sessions.pop("saved-1", None)
        if loaded:
            loaded.close(join=True)
        self.assertEqual(self.bubbles(), ["[%s] phone reply" % self.stamp_for(msg)])
        # Never marks phone unread as read during passive load sync.
        self.assertEqual(len(self.room.reads), 1)  # only from initial seed turn

    def test_sync_command_never_contacts_dot_and_emits_after_end_turn(self):
        self.bridge.POST_TURN_FLUSH_DELAY_SECS = 0.02
        self.room.replies = [lambda m: self.room.add("dot", "hi")]
        self.turn(self.session(), "seed")
        self.out.clear()
        self.room.posts.clear()
        self.room.reads.clear()

        m1 = self.room.add("dot", "topic a")
        m2 = self.room.add("dot", "topic b")
        self.bridge.handle({"jsonrpc": "2.0", "id": 20, "method": "session/load",
                            "params": {"sessionId": "sync-s", "cwd": self.dir}})
        self.bridge.handle({"jsonrpc": "2.0", "id": 21, "method": "session/prompt",
                            "params": {"sessionId": "sync-s", "prompt": [{"type": "text", "text": "/dot-sync"}]}})

        deadline = time.time() + 1.5
        while len(self.bubbles()) < 2 and time.time() < deadline:
            time.sleep(0.02)
        with self.bridge.sessions_lock:
            s = self.bridge.sessions.pop("sync-s", None)
        if s:
            s.close(join=True)

        # Never posted /dot-sync to Dot room, never marked phone unread as read.
        self.assertEqual(self.room.posts, [])
        self.assertEqual(self.room.reads, [])
        # end_turn response for id=21 arrived BEFORE the out-of-turn session/update bubbles!
        resp_idx = next(i for i, item in enumerate(self.out) if item.get("id") == 21)
        update_idxs = [i for i, item in enumerate(self.out) if item.get("method") == "session/update"]
        self.assertEqual(self.out[resp_idx]["result"], {"stopReason": "end_turn"})
        self.assertTrue(update_idxs and all(i > resp_idx for i in update_idxs))
        self.assertEqual(
            self.bubbles(),
            ["[%s] topic a" % self.stamp_for(m1), "[%s] topic b" % self.stamp_for(m2)],
        )


class WakeCheckTests(BridgeCase):
    def _fake_orca(self, sent_calls, app_running=True, chats=None):
        if chats is None:
            chats = [{"orcaSessionId": "sid-dot", "kind": "chat", "agent": "qoder-cn", "state": "done"}]

        def runner(orca_bin, args, timeout=15):
            if args[:2] == ["status", "--json"]:
                return {"ok": True, "result": {"app": {"running": app_running}, "runtime": {"reachable": app_running}}}
            if args[:3] == ["agent", "list", "--json"]:
                return {"ok": True, "result": {"agents": chats}}
            if args[:2] == ["agent", "send"]:
                sent_calls.append(args)
                return {"ok": True, "result": {"accepted": True}}
            return None

        return runner

    def test_wake_check_triggers_only_on_real_new_dot_message_and_respects_cooldown(self):
        # Seed cursor via a completed turn.
        self.room.replies = [lambda m: self.room.add("dot", "init")]
        self.turn(self.session(), "seed")
        self.room.posts.clear()
        self.room.reads.clear()

        sent = []
        now_box = [1000.0]
        with mock.patch.object(self.bridge, "find_orca_cli", return_value="/usr/local/bin/orca"):
            # No new messages -> skip
            r = self.bridge.run_wake_check(["--wake-check"], run_orca=self._fake_orca(sent), now_fn=lambda: now_box[0])
            self.assertEqual(r, {"action": "skip", "reason": "no_new_messages"})

            # Plain text from phone without Dot reply -> skip
            self.room.add("me", "hello from phone")
            r = self.bridge.run_wake_check(["--wake-check"], run_orca=self._fake_orca(sent), now_fn=lambda: now_box[0])
            self.assertEqual(r, {"action": "skip", "reason": "no_new_messages"})

            # Dot replies -> wakes Orca chat cleanly with /dot-sync!
            self.room.add("dot", "hi from dot")
            r = self.bridge.run_wake_check(["--wake-check"], run_orca=self._fake_orca(sent), now_fn=lambda: now_box[0])
            self.assertEqual(r, {"action": "woken", "new_count": 1})
            self.assertEqual(sent, [["agent", "send", "orca_session_id:sid-dot", "/dot-sync", "--json"]])
            self.assertEqual(self.room.posts, [])
            self.assertEqual(self.room.reads, [])

            # Immediate retry -> blocked by cooldown
            now_box[0] += 10.0
            r = self.bridge.run_wake_check(["--wake-check"], run_orca=self._fake_orca(sent), now_fn=lambda: now_box[0])
            self.assertEqual(r, {"action": "skip", "reason": "cooldown"})

            # After cooldown with SAME newest message -> already_woken
            now_box[0] += 120.0
            r = self.bridge.run_wake_check(["--wake-check"], run_orca=self._fake_orca(sent), now_fn=lambda: now_box[0])
            self.assertEqual(r, {"action": "skip", "reason": "already_woken"})

            # If Orca is not running -> skips without waking
            self.room.add("dot", "another")
            r = self.bridge.run_wake_check(
                ["--wake-check"], run_orca=self._fake_orca(sent, app_running=False), now_fn=lambda: now_box[0]
            )
            self.assertEqual(r, {"action": "skip", "reason": "orca_not_running"})

    def test_wake_check_skips_when_bridge_lock_is_held(self):
        self.assertFalse(self.bridge.is_bridge_running())
        self.assertTrue(self.bridge.acquire_bridge_lock())
        self.addCleanup(lambda: (
            os.close(self.bridge._bridge_lock_fd) if self.bridge._bridge_lock_fd is not None else None,
            setattr(self.bridge, "_bridge_lock_fd", None),
        ))
        # In the same process, flock on a separate fd detects shared lock from acquire_bridge_lock()!
        self.assertTrue(self.bridge.is_bridge_running())
        sent = []
        r = self.bridge.run_wake_check(["--wake-check"], run_orca=self._fake_orca(sent))
        self.assertEqual(r, {"action": "skip", "reason": "bridge_running"})
        self.assertEqual(sent, [])


class HttpTests(unittest.TestCase):
    def test_redirects_do_not_carry_credentials(self):
        import http.server
        hits = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                hits.append(self.path)
                self.send_response(302)
                self.send_header("Location", "/elsewhere")
                self.end_headers()

            def log_message(self, *args):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        bridge = load_bridge()
        with self.assertRaises(bridge.ApiError) as caught:
            bridge.http("GET", "http://127.0.0.1:%d/a" % server.server_port, {"Authorization": "Bearer T"})
        self.assertEqual((caught.exception.status, caught.exception.location, hits), (302, "/elsewhere", ["/a"]))


class StdioTests(unittest.TestCase):
    def test_handshake_and_internal_prompts_over_stdio(self):
        with tempfile.TemporaryDirectory() as home:
            env = dict(os.environ, HOME=home, CODEX_HOME=home, ORCA_DOT_STATE_DIR=home, LC_ALL="C")
            process = subprocess.Popen([sys.executable, SCRIPT, "--acp"], env=env, stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)

            def call(number, method, params):
                line = json.dumps({"jsonrpc": "2.0", "id": number, "method": method, "params": params}) + "\n"
                process.stdin.write(line.encode())
                process.stdin.flush()
                return json.loads(process.stdout.readline())

            started = call(1, "initialize", {"protocolVersion": 1})
            caps = started["result"]["agentCapabilities"]
            self.assertTrue(caps["promptCapabilities"]["image"])
            self.assertTrue(caps["loadSession"])
            self.assertIn("resume", caps["sessionCapabilities"])
            session = call(2, "session/new", {"cwd": home})["result"]["sessionId"]
            loaded = call(3, "session/load", {"sessionId": session, "cwd": home})
            self.assertIn("models", loaded["result"])
            mail = {"sessionId": session, "prompt": [{"type": "text", "text": "──── From: someone"}]}
            self.assertEqual(call(4, "session/prompt", mail)["result"], {"stopReason": "end_turn"})
            sync_req = {"sessionId": session, "prompt": [{"type": "text", "text": "/sync"}]}
            self.assertEqual(call(5, "session/prompt", sync_req)["result"], {"stopReason": "end_turn"})
            self.assertEqual(call(6, "nope", {})["error"]["code"], -32601)
            _, errors = process.communicate(timeout=10)
            self.assertEqual((process.returncode, errors), (0, b""))


if __name__ == "__main__":
    unittest.main()
