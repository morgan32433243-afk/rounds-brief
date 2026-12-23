import fcntl
import json
import os
import sys
import tempfile
import unittest
from datetime import date, datetime
from email.message import EmailMessage
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["ROUNDS_NO_DISCORD"] = "1"
import rounds_brief as rb  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        rb.DATA = Path(self.tmp.name) / "data"

    def tearDown(self):
        self.tmp.cleanup()


class TestPure(unittest.TestCase):
    def test_brief_date(self):
        self.assertEqual(rb.brief_date_for(datetime(2026, 12, 10, 17, 30)), date(2026, 12, 11))
        self.assertEqual(rb.brief_date_for(datetime(2026, 12, 11, 2, 0)), date(2026, 12, 11))
        self.assertEqual(rb.brief_date_for(datetime(2026, 12, 11, 5, 0)), date(2026, 12, 12))

    def test_subject_tag(self):
        for s in ("[交班] 12/10", "【交班】", "Fwd: ［交班］", "[ 交班 ]", "交班 即時", "交班"):
            self.assertTrue(rb.SUBJECT_TAG.search(s), s)
        self.assertFalse(rb.SUBJECT_TAG.search("明天交班注意事項"))  # 必須以交班開頭

    def test_identifier_guard(self):
        self.assertEqual(rb.identifier_hits("A | 70多歲 M\nDx: CAP\nCr 2.8 K 5.6 WBC 14000"), [])
        self.assertIn("身分證字號", rb.identifier_hits("A123456789 CAP"))
        self.assertIn("病歷號", rb.identifier_hits("病歷號: 12345678"))
        self.assertIn("病歷號", rb.identifier_hits("MRN 0012345"))
        self.assertIn("姓名欄", rb.identifier_hits("姓名：王小明"))
        self.assertEqual(rb.identifier_hits("Drug name: ceftriaxone"), [])

    def test_html_body(self):
        msg = EmailMessage()
        msg.set_content("<p>A | CAP</p><p>Cr&nbsp;2.8</p>", subtype="html")
        self.assertIn("A | CAP\nCr", rb.message_text(msg).replace("\xa0", " "))


    def test_diagnosis_abbreviations(self):
        s = "更新診斷：\n1. AKI on CKD stage 3b (Cr 2.8)\n2. Adenocarcinoma of lung, cT2aN3M1a, stage IV\n3. Hyperkalemia s/p treatment\n- 修改：+AKI"
        self.assertEqual(rb.diagnosis_abbreviations(s), ["AKI", "CKD", "Cr", "s/p"])
        ok = "更新診斷：\n1. Acute kidney injury (creatinine 2.8 mg/dL)\n2. ST elevation myocardial infarction, stage IIIB"
        self.assertEqual(rb.diagnosis_abbreviations(ok), [])

    def test_prompts_include_handbook_examples(self):
        self.assertIn("Child-Pugh class B (Child-Pugh score 7)", rb.SYNTHESIS_PROMPT)
        self.assertNotIn("<<", rb.ANALYSIS_PROMPT)
        for prompt in (rb.ANALYSIS_PROMPT, rb.SYNTHESIS_PROMPT):
            self.assertIn("建議追蹤檢驗／檢查：", prompt)
            self.assertIn("出院條件：", prompt)


    def test_each_bed_has_four_ordered_clinical_sections(self):
        brief = ("# 每日報告 2026-12-11\n\n**今日優先**：\n- A床 x\n\n**A｜CAP**\n更新診斷：\n"
                 "1. Community acquired pneumonia\n2. Acute kidney injury on chronic kidney disease stage 3b,\n"
                 "   suspected prerenal\n- 修改：+AKI\n- 抽血重點：Cr 2.8\n- ⚠️ 注意：A attention\n"
                 "- 建議追蹤檢驗／檢查：A follow-up\n- 出院條件：A discharge\n\n**B｜UGIB**\n更新診斷：\n"
                 "1. Upper gastrointestinal tract bleeding\n- 修改：無\n- ⚠️ 注意：B attention\n"
                 "- 建議追蹤檢驗／檢查：B follow-up\n- 出院條件：B discharge\n\n*AI 整理，需醫師確認*")
        beds, rest = rb.split_diagnoses(brief)
        self.assertEqual([b for b, _ in beds], ["A", "B"])
        self.assertEqual(beds[0][1][1], "*. Acute kidney injury on chronic kidney disease stage 3b, suspected prerenal")
        self.assertNotIn("Community acquired pneumonia", rest)
        self.assertIn("- 修改：+AKI", rest)
        plain, html = rb.compose_report([brief], [], "每日報告 2026-12-11")
        self.assertLess(plain.index(rb.DX_TITLE), plain.index("今日優先"))
        a_start = plain.index("【A】")
        b_start = plain.index("【B】")
        a_block = plain[a_start:b_start]
        self.assertLess(a_block.index("1. 診斷"), a_block.index("2. 該注意事項"))
        self.assertLess(a_block.index("2. 該注意事項"), a_block.index("3. 建議追蹤的檢驗／檢查"))
        self.assertLess(a_block.index("3. 建議追蹤的檢驗／檢查"), a_block.index("4. 出院條件"))
        self.assertIn("A attention", a_block)
        self.assertIn("A follow-up", a_block)
        self.assertIn("A discharge", a_block)
        self.assertNotIn("B attention", a_block)
        self.assertNotIn("## ⚠️ 該注意事項", plain)
        self.assertEqual(plain.count("# 每日報告"), 1)
        html_a = html.index(">A</p>")
        html_b = html.index(">B</p>")
        html_a_block = html[html_a:html_b]
        self.assertLess(html_a_block.index("<strong>1. 診斷</strong>"),
                        html_a_block.index("<strong>2. 該注意事項</strong>"))
        self.assertLess(html_a_block.index("<strong>2. 該注意事項</strong>"),
                        html_a_block.index("<strong>3. 建議追蹤的檢驗／檢查</strong>"))
        self.assertLess(html_a_block.index("<strong>3. 建議追蹤的檢驗／檢查</strong>"),
                        html_a_block.index("<strong>4. 出院條件</strong>"))
        self.assertIn("A follow-up", html_a_block)
        self.assertIn("A discharge", html_a_block)
        self.assertIn("border:2px solid", html)
        self.assertIn("*. Community acquired pneumonia\n*. Acute", html)
        obsidian = rb.dx_obsidian(beds, rb.clinical_summary_entries([brief]))
        obsidian_a = obsidian[obsidian.index("**A**"):obsidian.index("**B**")]
        self.assertLess(obsidian_a.index("1. 診斷"), obsidian_a.index("2. 該注意事項"))
        self.assertLess(obsidian_a.index("2. 該注意事項"), obsidian_a.index("3. 建議追蹤的檢驗／檢查"))
        self.assertLess(obsidian_a.index("3. 建議追蹤的檢驗／檢查"), obsidian_a.index("4. 出院條件"))
        self.assertIn("A attention", obsidian_a)
        self.assertIn("A follow-up", obsidian_a)
        self.assertIn("A discharge", obsidian_a)

    def test_missing_fields_are_explicit_and_not_mismatched(self):
        beds = [("A", ["*. Diagnosis A"]), ("B", ["*. Diagnosis B"])]
        summaries = [("A", {}), ("B", {"attention": "B attention", "follow_up": "B lab", "discharge": "B discharge"})]
        plain = rb.dx_plain(beds, summaries)
        a_start, b_start = plain.index("【A】"), plain.index("【B】")
        self.assertEqual(plain[a_start:b_start].count("未提供"), 3)
        self.assertNotIn("B attention", plain[a_start:b_start])
        self.assertIn("B attention", plain[b_start:])
        self.assertIn("B lab", plain[b_start:])
        self.assertIn("B discharge", plain[b_start:])

    def test_duplicate_beds_preserve_summary_order_when_first_is_missing_fields(self):
        beds = [("A", ["*. First encounter"]), ("A", ["*. Second encounter"])]
        summaries = [("A", {}), ("A", {"attention": "second only"})]
        paired = rb.paired_beds(beds, summaries)
        self.assertEqual(paired[0][2:], ("未提供", "未提供", "未提供"))
        self.assertEqual(paired[1][2:], ("second only", "未提供", "未提供"))


class TestJobs(Base):
    def test_poll_retries_due_report_after_five(self):
        job = rb.create_job("A | CAP", datetime(2026, 12, 10, 18), "late")
        meta = rb.load_meta(job); meta["status"] = "ready"; rb.save_meta(job, meta)
        class AfterFive(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2026, 12, 11, 5, 10)
        with patch.object(rb, "datetime", AfterFive), patch.object(rb, "fetch_new_handoffs"), \
             patch.object(rb, "send") as send:
            rb.poll()
        send.assert_called_once_with(wait=False, today=date(2026, 12, 11))

    def test_poll_does_not_send_before_five(self):
        job = rb.create_job("A | CAP", datetime(2026, 12, 10, 18), "early")
        meta = rb.load_meta(job); meta["status"] = "ready"; rb.save_meta(job, meta)
        class BeforeFive(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2026, 12, 11, 4, 55)
        with patch.object(rb, "datetime", BeforeFive), patch.object(rb, "fetch_new_handoffs"), \
             patch.object(rb, "send") as send:
            rb.poll()
        send.assert_not_called()

    def test_blocked_job_never_analyzed(self):
        job = rb.create_job("姓名：王小明 CAP", datetime(2026, 12, 10, 18), "m1")
        self.assertEqual(rb.load_meta(job)["status"], "blocked")

    def test_empty_job_sends_safe_failed_notification(self):
        with patch.object(rb, "notify_discord") as notify:
            job = rb.create_job("", datetime(2026, 12, 23, 17, 15), "empty")
        self.assertEqual(rb.load_meta(job)["status"], "failed")
        notify.assert_called_once()
        message = notify.call_args.args[0]
        self.assertIn("無法開始分析", message)
        self.assertIn(".txt 附件", message)
        self.assertNotIn("empty", message)

    def test_analyze_skips_job_when_another_worker_holds_lock(self):
        job = rb.create_job("A | CAP", datetime(2026, 12, 10, 18), "m-lock")
        lock_fh = open(job / ".analyze.lock", "w")
        fcntl.flock(lock_fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            with patch.object(rb, "_analyze_unlocked") as worker:
                rb.analyze(job)
                worker.assert_not_called()
        finally:
            lock_fh.close()

    def test_analyze_with_one_engine_failing(self):
        calls = []

        def ok(prompt):
            calls.append(prompt)
            return "### A：CAP\n分析" if "病人清單：\n" in prompt and "=== A" not in prompt else "# 晨報\n### A：CAP\n整合"

        def bad(prompt):
            raise RuntimeError("down")

        old = dict(rb.ENGINES), rb.run_claude
        rb.ENGINES.update(claude=ok, codex=bad)
        rb.run_claude = ok
        try:
            job = rb.create_job("A | CAP", datetime(2026, 12, 10, 18), "m2")
            rb.analyze(job, vault=Path(self.tmp.name) / "vault")
        finally:
            rb.ENGINES.clear(); rb.ENGINES.update(old[0]); rb.run_claude = old[1]
        meta = rb.load_meta(job)
        self.assertEqual(meta["status"], "ready")
        self.assertIn("codex", meta["engines_failed"])
        self.assertIn("codex 分析失敗", (job / "brief.md").read_text())
        note = Path(self.tmp.name) / "vault/Medicine/Daily_Rounds/2026-12-11.md"
        self.assertIn("交班原文", note.read_text())
        self.assertIn("=== B（GPT）===\n（此引擎分析失敗", calls[-1])

    def test_fetch_via_mail_app(self):
        rec = "\x1f".join
        out = (rec(["<m1>", "2026-12-10T17:30:00", "Me <h@hosp.tw>", "[交班] 12/10", "A | CAP\rCr 2.8", ""]) + "\x1e"
               + rec(["<m2>", "2026-12-10T17:31:00", "Other <x@evil.com>", "[交班]", "spoof", ""]) + "\x1e"
               + rec(["<m3>", "2026-12-10T17:32:00", "h@hosp.tw", "關於交班", "admin", ""]) + "\x1e")

        class R:
            stdout = out
        rb.EMAIL_ENV = Path(self.tmp.name) / "env"; rb.EMAIL_ENV.write_text('EMAIL_ALLOWED_USERS="h@hosp.tw"\n')
        rb.MAIL_CONFIG = Path(self.tmp.name) / "cfg.json"; rb.MAIL_CONFIG.write_text('{"sender": "me@gmail.com"}')
        argv = []
        runner = lambda a, **kw: (argv.append(a), R())[1]
        jobs = rb.fetch_new_handoffs(runner)
        self.assertEqual(len(jobs), 1)
        self.assertEqual(argv[0][3:5], ["me@gmail.com", "h@hosp.tw"])
        self.assertEqual((jobs[0] / "handoff.txt").read_text(), "A | CAP\nCr 2.8")
        self.assertEqual(rb.load_meta(jobs[0])["brief_date"], "2026-12-11")
        self.assertEqual(rb.fetch_new_handoffs(runner), [])  # 不重複

    def test_txt_attachment_read_and_decoded(self):
        rb.LOOKBACK_DAYS = 3

        def runner(argv, **kw):
            d = Path(argv[6])
            (d / "1_1.txt").write_bytes("A｜CAP Cr 2.8".encode("cp950"))
            class R:
                stdout = "\x1f".join(["<m9>", "2026-12-10T17:30:00", "h@hosp.tw", "[交班]", "",
                                      str(d / "1_1.txt") + "\n"]) + "\x1e"
            return R()
        msgs = rb.mail_app_messages("me@gmail.com", "h@hosp.tw", runner)
        self.assertEqual(msgs[0]["body"], "A｜CAP Cr 2.8")

    def test_immediate_sends_only_that_job_today(self):
        old = rb.ENGINES.copy(), rb.run_claude
        fake = lambda prompt: "# 每日報告\n**A｜CAP**\n更新診斷：\n1. Community acquired pneumonia\n- 修改：無"
        rb.ENGINES.update(claude=fake, codex=fake); rb.run_claude = fake
        sent = []
        orig_send = rb.send
        rb.send = lambda **kw: sent.append(kw)
        try:
            other = rb.create_job("B | UTI", datetime(2026, 12, 10, 18), "m-other")
            job = rb.create_job("A | CAP", datetime(2026, 12, 10, 21), "m-now", immediate=True)
            rb.analyze(job, vault=Path(self.tmp.name) / "vault")
        finally:
            rb.ENGINES.clear(); rb.ENGINES.update(old[0]); rb.run_claude = old[1]; rb.send = orig_send
        self.assertEqual(sent, [{"wait": False, "only": [job.name]}])

        class FakeMail:
            calls = []
            def send(self, **kw): self.calls.append(kw)
        rb.MAIL_CONFIG = Path(self.tmp.name) / "cfg.json"
        rb.MAIL_CONFIG.write_text(json.dumps({"recipient": "r@x", "sender": "s@x"}))
        mail = FakeMail()
        rb.send(wait=False, today=date(2026, 12, 10), mail_adapter=mail, only=[job.name])
        self.assertEqual(len(mail.calls), 1)
        self.assertTrue(rb.load_meta(job).get("sent_at"))
        self.assertFalse(rb.load_meta(other).get("sent_at"))

    def test_send_merges_and_marks_sent(self):
        j1 = rb.create_job("A | CAP", datetime(2026, 12, 10, 18), "m3")
        (j1 / "brief.md").write_text("# 每日報告\n**A｜CAP**\n- x\n\n**B｜UTI**\n- y\n")
        (j1 / "claude.md").write_text("full A")
        m = rb.load_meta(j1); m["status"] = "ready"; rb.save_meta(j1, m)
        rb.create_job("姓名：X", datetime(2026, 12, 10, 19), "m4")
        rb.create_job("later", datetime(2026, 12, 11, 18), "m5")  # 明天的晨報，不寄

        class FakeMail:
            sent = []
            def send(self, **kw):
                self.sent.append(kw)

        mail = FakeMail()
        rb.MAIL_CONFIG = Path(self.tmp.name) / "cfg.json"
        rb.MAIL_CONFIG.write_text(json.dumps({"recipient": "r@x", "sender": "s@x"}))
        self.assertEqual(rb.send(wait=False, today=date(2026, 12, 11), mail_adapter=mail), 0)
        self.assertEqual(len(mail.sent), 1)
        self.assertEqual(mail.sent[0]["subject"], "每日報告 2026-12-11（2 床）")
        body = mail.sent[0]["markdown_path"].read_text()
        self.assertIn("疑似含病人識別資料", body)
        self.assertNotIn("full A", mail.sent[0]["html_path"].read_text())  # 信件只放精簡報告
        self.assertEqual(len(rb.due_jobs(date(2026, 12, 11))), 0)
        mail.sent.clear()
        rb.send(wait=False, today=date(2026, 12, 11), mail_adapter=mail)
        self.assertEqual(mail.sent, [])


if __name__ == "__main__":
    unittest.main()
