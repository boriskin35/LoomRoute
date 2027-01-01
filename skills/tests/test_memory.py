"""Cross-agent handoff memory tests, including failure handling and Windows ACL inheritance."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import loomroute_memory as memory


class MemoryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.owner = "work/demo-app"
        self.project = self.root / self.owner
        self.project.mkdir(parents=True)
        self.other = "work/other-app"
        (self.root / self.other).mkdir(parents=True)
        self.logs = self.root / "individual/logs/Active_Projects"
        self.logs.mkdir(parents=True)
        self.file = self.project / "index.html"
        self.file.write_text("v1", encoding="utf-8")
        self.data = dict(
            revision=0,
            agent="OpenCode",
            done="Updated layout",
            checked="Verified manually",
            next="Check mobile view",
            decisions=["Keep existing styles"],
            blockers="Waiting for copy",
            files=["index.html"],
        )

    def save(self, **changes):
        return memory.save(self.root, self.owner, {**self.data, **changes})

    def test_empty_and_legacy_logs_untouched(self):
        old = self.logs / "legacy-project.md"
        old.write_text("keep", encoding="utf-8")
        self.assertEqual(memory.load(self.root, self.owner)["revision"], 0)
        self.assertEqual(memory.recent(self.root), [])
        self.save()
        self.assertEqual(old.read_text(encoding="utf-8"), "keep")

    def test_resume_and_tracked_file_changes(self):
        first = self.save()
        self.assertEqual(first["revision"], 1)
        state = memory.load(self.root, self.owner)
        self.assertEqual(state["changed"], [])
        self.assertEqual(state["done"], self.data["done"])
        self.file.write_text("v2", encoding="utf-8")
        self.assertEqual(memory.load(self.root, self.owner)["changed"], ["index.html"])
        self.file.unlink()
        self.assertEqual(memory.load(self.root, self.owner)["changed"], ["index.html"])

    def test_isolation_history_and_minimal_recent(self):
        self.save()
        snapshot = {p: p.read_bytes() for p in self.logs.rglob("*.json")}
        memory.save(self.root, self.other, {**self.data, "files": [], "done": "Other task"})
        memory.save(self.root, ".", {**self.data, "files": [], "agent": "Codex"})
        self.save(revision=1, agent="Hermes", done="Completed")
        for path, content in snapshot.items():
            self.assertEqual(path.read_bytes(), content)
        recent = memory.recent(self.root)
        self.assertEqual(len(recent), 3)
        self.assertEqual({r["owner"] for r in recent}, {self.owner, self.other, "."})
        for row in recent:
            self.assertEqual(set(row), {"owner", "agent", "revision", "updated"})
        self.assertNotIn("Completed", json.dumps(recent))

    def test_required_fields_and_unknown_keys(self):
        for key in ("agent", "done", "checked", "next", "revision"):
            bad = dict(self.data)
            del bad[key]
            with self.subTest(key=key), self.assertRaises(ValueError):
                memory.save(self.root, self.owner, bad)
        for changes in (
            dict(agent="Bad\nName"),
            dict(checked="   "),
            dict(revision=True),
            dict(revision=-1),
            dict(next=123),
            dict(approved=True),
            dict(files="index.html"),
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.save(**changes)

    def test_rejects_escape_and_secret_paths_and_values(self):
        for bad_path in ("../outside", "/etc/passwd", "C:\\tmp", "NUL", ".git/config"):
            with self.subTest(path=bad_path), self.assertRaises(ValueError):
                memory.load(self.root, bad_path)
            with self.subTest(file=bad_path), self.assertRaises(ValueError):
                self.save(files=[bad_path])
        for secret_file in (".env", ".env.local", "credentials.json", "id_rsa", "api_key.txt", "cert.pem"):
            (self.project / secret_file).write_text("placeholder", encoding="utf-8")
            with self.subTest(secret_file=secret_file), self.assertRaises(ValueError):
                self.save(files=[secret_file])
        for secret_val in (
            "password=secret",
            "Authorization: Bearer abc123",
            "api_key = test",
            "-----BEGIN PRIVATE KEY-----",
            "ghp_" + "A" * 36,
            "sk-" + "A" * 30,
        ):
            with self.subTest(secret_val=secret_val), self.assertRaises(ValueError):
                self.save(decisions=[secret_val])

    def test_stale_revision_and_race(self):
        self.save()
        with self.assertRaisesRegex(ValueError, "revision"):
            self.save()

        # Race on revision 1 -> 2
        barrier = threading.Barrier(2)

        def attempt(agent):
            barrier.wait(timeout=10)
            try:
                return self.save(revision=1, agent=agent)["agent"]
            except ValueError as exc:
                self.assertIn("revision", str(exc))
                return None

        with ThreadPoolExecutor(2) as pool:
            winners = [a for a in pool.map(attempt, ["Claude Code", "Codex"]) if a]
        self.assertEqual(len(winners), 1)
        self.assertEqual(memory.load(self.root, self.owner)["revision"], 2)

    def test_fsync_failure_cleans_staging(self):
        self.save()
        with patch.object(os, "fsync", side_effect=OSError("disk flush failed")):
            with self.assertRaises(OSError):
                self.save(revision=1)
        self.assertEqual(list(self.logs.rglob(".tmp-*")), [])
        self.assertEqual(memory.load(self.root, self.owner)["revision"], 1)

    def test_double_failure_preserves_primary_error_and_attaches_cleanup_note(self):
        with (
            patch.object(os, "fsync", side_effect=OSError("primary fsync failure")),
            patch.object(shutil, "rmtree", side_effect=OSError("cleanup permission failure")),
        ):
            with self.assertRaises(OSError) as ctx:
                self.save()
        self.assertIn("primary fsync failure", str(ctx.exception))
        notes = getattr(ctx.exception, "__notes__", [])
        self.assertTrue(any("cleanup permission failure" in n for n in notes))

    def test_post_publish_cleanup_failure_reports_saved_revision(self):
        with patch.object(shutil, "rmtree", side_effect=OSError("staging locked")):
            with self.assertRaises(OSError) as ctx:
                self.save()
        self.assertIn("Revision 1 was already saved", str(ctx.exception))
        self.assertIn("resume", str(ctx.exception))
        self.assertEqual(memory.load(self.root, self.owner)["revision"], 1)

    def test_link_guard(self):
        link = self.project / "linked.txt"
        outside = self.root / "outside.txt"
        outside.write_text("external", encoding="utf-8")
        try:
            link.hardlink_to(outside)
        except OSError as error:
            self.skipTest(str(error))
        with self.assertRaises(ValueError):
            self.save(files=[link.name])

    def test_tampered_record_detected(self):
        self.save()
        record = next(self.logs.rglob("state.json"))
        body = json.loads(record.read_bytes())
        body["next"] = "Tampered instruction"
        record.write_text(json.dumps(body), encoding="utf-8")
        with self.assertRaises(ValueError):
            memory.load(self.root, self.owner)

    def test_historical_revision_corruption_detected(self):
        self.save(done="Step 1")
        self.save(revision=1, done="Step 2")
        rev1_state = next(p for p in self.logs.rglob("000000000001/state.json"))
        body = json.loads(rev1_state.read_bytes())
        body["done"] = "Corrupted step 1"
        rev1_state.write_text(json.dumps(body), encoding="utf-8")
        with self.assertRaises(ValueError):
            memory.load(self.root, self.owner)
        self.assertTrue(memory.verify_store(self.root))

    def test_silent_rollback_detected_via_head_ledger(self):
        self.save(done="Step 1")
        self.save(revision=1, done="Step 2")
        rev2_dir = next(p for p in self.logs.rglob("000000000002") if p.is_dir())
        shutil.rmtree(rev2_dir)
        with self.assertRaises(ValueError):
            memory.load(self.root, self.owner)
        self.assertTrue(memory.verify_store(self.root))

    def test_m01_failure_before_publish_preserves_previous_revision(self):
        self.save(done="Step 1")
        with patch.object(memory, "_write_txn", side_effect=OSError("txn write failed")):
            with self.assertRaises(OSError):
                self.save(revision=1, done="Step 2")
        self.assertEqual(memory.load(self.root, self.owner)["revision"], 1)
        self.assertEqual(memory.verify_store(self.root), [])

    def test_m02_m03_interrupted_head_update_recovers_without_silent_rollback(self):
        self.save(done="Step 1")
        # Simulate failure right after ready.rename(dest), during _write_head
        with patch.object(memory, "_write_head", side_effect=OSError("head fsync failed")):
            with self.assertRaisesRegex(OSError, "Revision 2 was published"):
                self.save(revision=1, done="Step 2")

        # Audit MUST report interrupted head update (not silently pass)
        self.assertTrue(memory.verify_store(self.root))

        # Saving rev 2 again before resume is blocked
        with self.assertRaisesRegex(ValueError, "Interrupted checkpoint publish"):
            self.save(revision=2, done="Step 3")

        # resume (load) finalizes head recovery unambiguously
        recovered = memory.load(self.root, self.owner)
        self.assertEqual(recovered["revision"], 2)
        self.assertTrue(recovered.get("recovered"))
        self.assertEqual(memory.verify_store(self.root), [])

        # Saving rev 3 after recovery works cleanly
        meta3 = self.save(revision=2, done="Step 3")
        self.assertEqual(meta3["revision"], 3)

        # Deleting rev 3 afterwards is caught (no silent rollback)
        rev3_dir = next(p for p in self.logs.rglob("000000000003") if p.is_dir())
        shutil.rmtree(rev3_dir)
        with self.assertRaises(ValueError):
            memory.load(self.root, self.owner)

    def test_m04_corrupted_head_of_owner_a_does_not_block_owner_b(self):
        self.save(done="Owner A")
        memory.save(self.root, self.other, {**self.data, "files": [], "done": "Owner B v1"})

        # Corrupt Owner A's independent head file with truncated JSON
        head_a = self.logs / "loomroute-v1/_heads" / f"{memory._key(self.owner)}.head"
        head_a.write_text('{"key": "truncated', encoding="utf-8")

        with self.assertRaises(ValueError):
            memory.load(self.root, self.owner)

        # Owner B remains fully readable and writable!
        b_state = memory.load(self.root, self.other)
        self.assertEqual(b_state["revision"], 1)
        b_meta = memory.save(
            self.root, self.other, {**self.data, "revision": 1, "files": [], "done": "Owner B v2"}
        )
        self.assertEqual(b_meta["revision"], 2)

        # recent() surfaces B cleanly and flags A
        rows = memory.recent(self.root)
        healthy = [r for r in rows if "error" not in r]
        broken = [r for r in rows if "error" in r]
        self.assertEqual([r["owner"] for r in healthy], [self.other])
        self.assertEqual(len(broken), 1)

    def test_m06_concurrent_writers_for_different_owners_both_succeed(self):
        barrier = threading.Barrier(2)

        def write_owner(target_owner: str, files: list[str]):
            barrier.wait(timeout=10)
            return memory.save(
                self.root,
                target_owner,
                {**self.data, "files": files, "done": f"Saved {target_owner}"},
            )

        with ThreadPoolExecutor(2) as pool:
            f1 = pool.submit(write_owner, self.owner, ["index.html"])
            f2 = pool.submit(write_owner, self.other, [])
            self.assertEqual(f1.result()["revision"], 1)
            self.assertEqual(f2.result()["revision"], 1)
        self.assertEqual(memory.verify_store(self.root), [])

    def test_m08_m09_missing_v2_head_and_broken_prev_sha_detected(self):
        self.save(done="Step 1")
        self.save(revision=1, done="Step 2")

        # M08: Removing v2 per-owner head file must be detected
        head_path = self.logs / "loomroute-v1/_heads" / f"{memory._key(self.owner)}.head"
        saved_head = head_path.read_bytes()
        head_path.unlink()
        with self.assertRaises(ValueError):
            memory.load(self.root, self.owner)
        self.assertTrue(memory.verify_store(self.root))

        # Restore head, then M09: nulling prev_sha256 on rev 2 must be detected
        head_path.write_bytes(saved_head)
        self.assertEqual(memory.verify_store(self.root), [])
        rev2_sum = next(p for p in self.logs.rglob("000000000002/summary.json"))
        sdata = json.loads(rev2_sum.read_bytes())
        sdata["prev_sha256"] = None
        rev2_sum.write_text(json.dumps(sdata), encoding="utf-8")
        with self.assertRaises(ValueError):
            memory.load(self.root, self.owner)

    def test_m10_deleted_owner_directory_reported_in_recent_and_verify_store(self):
        self.save(done="Owner A")
        memory.save(self.root, self.other, {**self.data, "files": [], "done": "Owner B"})

        shutil.rmtree(self.logs / "loomroute-v1" / memory._key(self.owner))

        rows = memory.recent(self.root)
        healthy = [r for r in rows if "error" not in r]
        broken = [r for r in rows if "error" in r]
        self.assertEqual([r["owner"] for r in healthy], [self.other])
        self.assertEqual(len(broken), 1)
        self.assertEqual(broken[0]["owner"], self.owner)
        self.assertTrue(memory.verify_store(self.root))

    def test_m11_m12_legacy_v200_and_v201_migration_and_failure_retry(self):
        # 1. Legacy v2.0.0 owner (no schema_version, no prev_sha256, no _heads/)
        base = self.logs / "loomroute-v1"
        k_old = memory._key(self.owner)
        v1 = base / k_old / "000000000001"
        v1.mkdir(parents=True)
        st = {
            "done": "Legacy 2.0.0",
            "checked": "OK",
            "next": "Continue",
            "decisions": [],
            "blockers": [],
            "files": [],
            "sha256": {},
        }
        st_sha = memory._write(v1 / "state.json", st)
        memory._write(
            v1 / "summary.json",
            {
                "owner": self.owner,
                "agent": "Codex",
                "revision": 1,
                "updated": "2026-12-27T10:00:00+00:00",
                "state_sha256": st_sha,
            },
        )
        self.assertEqual(memory.load(self.root, self.owner)["done"], "Legacy 2.0.0")
        meta2 = self.save(revision=1, files=[], done="Upgraded to 2.0.2")
        self.assertEqual(meta2["revision"], 2)
        self.assertEqual(memory.verify_store(self.root), [])

        # 2. Legacy v2.0.1 owner with .heads.jsonl + interrupted migration retry (M12)
        k_other = memory._key(self.other)
        v1b = base / k_other / "000000000001"
        v1b.mkdir(parents=True)
        st_sha_b = memory._write(v1b / "state.json", st)
        sum_sha_b = memory._write(
            v1b / "summary.json",
            {
                "schema_version": 1,
                "owner": self.other,
                "agent": "Codex",
                "revision": 1,
                "updated": "2026-12-28T10:00:00+00:00",
                "prev_sha256": None,
                "state_sha256": st_sha_b,
            },
        )
        legacy_ledger = base / ".heads.jsonl"
        legacy_ledger.write_text(
            json.dumps({"key": k_other, "revision": 1, "summary_sha256": sum_sha_b}) + "\n",
            encoding="utf-8",
        )

        # Simulate failure during first migration attempt: legacy ledger MUST stay intact
        with patch.object(memory, "_write_head", side_effect=OSError("disk hiccup")):
            mig_fail = memory.migrate_store(self.root)
        self.assertTrue(mig_fail["errors"])
        self.assertFalse(mig_fail["legacy_removed"])
        self.assertTrue(legacy_ledger.exists())

        # Retry succeeds and is idempotent
        mig_ok = memory.migrate_store(self.root)
        self.assertEqual(mig_ok["errors"], [])
        self.assertTrue(mig_ok["legacy_removed"])
        self.assertFalse(legacy_ledger.exists())
        self.assertEqual(memory.migrate_store(self.root)["errors"], [])
        self.assertEqual(memory.load(self.root, self.other)["revision"], 1)

    def test_m13_per_owner_head_remains_bounded_across_many_revisions(self):
        for rev in range(12):
            self.save(revision=rev, done=f"Step {rev + 1}")
        head = self.logs / "loomroute-v1/_heads" / f"{memory._key(self.owner)}.head"
        self.assertLess(head.stat().st_size, 512)
        self.assertEqual(memory.verify_store(self.root), [])

    def test_k05_failed_txn_cleanup_after_head_update_recovers_cleanly(self):
        self.save(done="Step 1")
        with patch.object(memory, "_remove_txn", side_effect=OSError("txn locked")):
            with self.assertRaisesRegex(OSError, "removing the transaction marker failed"):
                self.save(revision=1, done="Step 2")

        # Audit flags leftover confirmed .txn; saving again before resume is blocked
        self.assertTrue(memory.verify_store(self.root))
        with self.assertRaisesRegex(ValueError, "Interrupted checkpoint publish"):
            self.save(revision=2, done="Step 3")

        # Other owner remains completely unaffected
        self.assertEqual(
            memory.save(self.root, self.other, {**self.data, "files": [], "done": "Other OK"})["revision"],
            1,
        )

        # resume clears the confirmed .txn cleanly; second resume returns same state; next save makes rev 3
        rec1 = memory.load(self.root, self.owner)
        self.assertEqual(rec1["revision"], 2)
        self.assertTrue(rec1.get("recovered"))
        rec2 = memory.load(self.root, self.owner)
        self.assertEqual(rec2["revision"], 2)
        self.assertNotIn("recovered", rec2)
        self.assertEqual(memory.verify_store(self.root), [])
        self.assertEqual(self.save(revision=2, done="Step 3")["revision"], 3)

    def test_k06_interrupted_upgrade_from_v200_recovers_cleanly(self):
        # Build a genuine legacy v2.0.0 revision 1 (no schema_version, no .head)
        base = self.logs / "loomroute-v1"
        k = memory._key(self.owner)
        v1 = base / k / "000000000001"
        v1.mkdir(parents=True)
        st = {
            "done": "Legacy 2.0.0",
            "checked": "OK",
            "next": "Next",
            "decisions": [],
            "blockers": [],
            "files": [],
            "sha256": {},
        }
        st_sha = memory._write(v1 / "state.json", st)
        memory._write(
            v1 / "summary.json",
            {
                "owner": self.owner,
                "agent": "Codex",
                "revision": 1,
                "updated": "2026-12-27T10:00:00+00:00",
                "state_sha256": st_sha,
            },
        )

        # Fail on the 2nd _write_head call (updating to rev 2 after pinning rev 1 & renaming rev 2)
        real_write_head = memory._write_head
        calls = {"n": 0}

        def fail_second_head(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] == 2:
                raise OSError("head update failed on rev 2")
            return real_write_head(*args, **kwargs)

        with patch.object(memory, "_write_head", side_effect=fail_second_head):
            with self.assertRaisesRegex(OSError, "Revision 2 was published"):
                self.save(revision=1, files=[], done="First 2.0.3 save")

        rec = memory.load(self.root, self.owner)
        self.assertEqual(rec["revision"], 2)
        self.assertTrue(rec.get("recovered"))
        self.assertEqual(memory.verify_store(self.root), [])
        self.assertEqual(self.save(revision=2, files=[], done="Rev 3")["revision"], 3)

        # Also test direct recovery if an older interrupted 2.0.0->2.0.2 left NO .head at all (only .txn)
        k2 = memory._key(self.other)
        v1b = base / k2 / "000000000001"
        v1b.mkdir(parents=True)
        st_sha_b = memory._write(v1b / "state.json", st)
        sum1_sha = memory._write(
            v1b / "summary.json",
            {
                "owner": self.other,
                "agent": "Codex",
                "revision": 1,
                "updated": "2026-12-27T10:00:00+00:00",
                "state_sha256": st_sha_b,
            },
        )
        v2b = base / k2 / "000000000002"
        v2b.mkdir(parents=True)
        st2_sha = memory._write(v2b / "state.json", {**st, "done": "Rev 2 without head"})
        sum2_sha = memory._write(
            v2b / "summary.json",
            {
                "schema_version": 2,
                "owner": self.other,
                "agent": "Codex",
                "revision": 2,
                "updated": "2027-01-01T10:00:00+00:00",
                "prev_sha256": sum1_sha,
                "state_sha256": st2_sha,
            },
        )
        memory._write_txn(base, self.other, k2, 2, sum2_sha)
        rec_b = memory.load(self.root, self.other)
        self.assertEqual(rec_b["revision"], 2)
        self.assertTrue(rec_b.get("recovered"))
        self.assertEqual(memory.verify_store(self.root), [])

    def test_k07_os_lock_not_stolen_on_clock_shift_and_released_on_process_exit(self):
        base = self.logs / "loomroute-v1"
        base.mkdir(parents=True, exist_ok=True)
        key = memory._key(self.owner)
        skills_dir = str(Path(__file__).resolve().parents[1])
        ready_flag = self.root / "lock-held.flag"

        holder_code = (
            "import pathlib, sys, time\n"
            f"sys.path.insert(0, {skills_dir!r})\n"
            "import loomroute_memory as m\n"
            f"base = pathlib.Path({str(base)!r})\n"
            f"flag = pathlib.Path({str(ready_flag)!r})\n"
            f"with m._owner_lock(base, {key!r}, shared=False, create=True):\n"
            "    flag.write_text('held', encoding='utf-8')\n"
            "    time.sleep(15)\n"
        )
        proc = subprocess.Popen(
            [sys.executable, "-B", "-X", "utf8", "-c", holder_code],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            # Wait until child holds the OS lock
            for _ in range(100):
                if ready_flag.exists():
                    break
                import time

                time.sleep(0.05)
            self.assertTrue(ready_flag.exists(), "Child process did not acquire lock in time")

            # Shift wall clock by +120s: second writer MUST still be blocked (never steal live lock)
            import time

            real_time = time.time
            with (
                patch.object(time, "time", side_effect=lambda: real_time() + 120.0),
                patch.object(memory, "_LOCK_TIMEOUT_SEC", 0.2),
            ):
                with self.assertRaises(TimeoutError):
                    with memory._owner_lock(base, key, shared=False, create=True):
                        pass
        finally:
            proc.terminate()
            try:
                proc.communicate(timeout=10)
            except OSError:
                pass

        # Immediately after holder exits/terminates, OS releases lock and parent acquires it cleanly
        with memory._owner_lock(base, key, shared=False, create=True) as locked:
            self.assertTrue(locked)

    def test_z09_stress_concurrent_readers_and_writer_zero_false_alarms(self):
        self.save(done="Init")
        stop = threading.Event()
        errors: list[BaseException] = []
        reads = {"count": 0}
        reads_lock = threading.Lock()

        def reader():
            while not stop.is_set():
                try:
                    st = memory.load(self.root, self.owner, recover=False)
                    self.assertGreaterEqual(st["revision"], 1)
                    with reads_lock:
                        reads["count"] += 1
                except BaseException as exc:
                    errors.append(exc)
                    return

        threads = [threading.Thread(target=reader) for _ in range(3)]
        for t in threads:
            t.start()
        try:
            for rev in range(1, 20):
                self.save(revision=rev, done=f"Stress rev {rev + 1}")
        finally:
            stop.set()
            for t in threads:
                t.join(timeout=10)

        self.assertEqual(errors, [], f"Unexpected reader errors during concurrent writes: {errors}")
        self.assertGreater(reads["count"], 10)
        self.assertEqual(memory.load(self.root, self.owner)["revision"], 20)
        self.assertEqual(memory.verify_store(self.root), [])

    def test_z10_readonly_inspection_never_mutates_store_bytes(self):
        base = self.logs / "loomroute-v1"

        def snap():
            return {
                p.relative_to(base).as_posix(): p.read_bytes()
                for p in sorted(base.rglob("*"))
                if p.is_file()
            }

        # Case A: Interrupted .txn on disk -> verify_store / recent / load(recover=False) must NOT mutate disk
        self.save(done="Step 1")
        with patch.object(memory, "_write_head", side_effect=OSError("fail head")):
            with self.assertRaises(OSError):
                self.save(revision=1, done="Step 2")

        before = snap()
        self.assertTrue(memory.verify_store(self.root))
        memory.recent(self.root)
        with self.assertRaises(ValueError):
            memory.load(self.root, self.owner, recover=False)
        self.assertEqual(snap(), before)

        # Case B: Legacy v2.0.1 store with .heads.jsonl and NO _heads/ -> read-only load/verify creates ZERO files
        shutil.rmtree(base)
        k = memory._key(self.owner)
        v1 = base / k / "000000000001"
        v1.mkdir(parents=True)
        st = {
            "done": "Legacy 2.0.1",
            "checked": "OK",
            "next": "Next",
            "decisions": [],
            "blockers": [],
            "files": [],
            "sha256": {},
        }
        st_sha = memory._write(v1 / "state.json", st)
        sum_sha = memory._write(
            v1 / "summary.json",
            {
                "schema_version": 1,
                "owner": self.owner,
                "agent": "Codex",
                "revision": 1,
                "updated": "2026-12-28T10:00:00+00:00",
                "prev_sha256": None,
                "state_sha256": st_sha,
            },
        )
        (base / ".heads.jsonl").write_text(
            json.dumps({"key": k, "revision": 1, "summary_sha256": sum_sha}) + "\n",
            encoding="utf-8",
        )
        before_legacy = snap()
        self.assertEqual(memory.verify_store(self.root), [])
        self.assertEqual(memory.load(self.root, self.owner, recover=False)["revision"], 1)
        memory.recent(self.root)
        self.assertEqual(snap(), before_legacy)
        self.assertFalse((base / "_heads").exists())

    def test_z11_mismatched_owner_in_head_detected(self):
        self.save(done="Step 1")
        head_path = self.logs / "loomroute-v1/_heads" / f"{memory._key(self.owner)}.head"
        data = json.loads(head_path.read_text(encoding="utf-8"))
        data["owner"] = self.other  # Wrong owner inside this key's head
        head_path.write_text(json.dumps(data), encoding="utf-8")

        with self.assertRaises(ValueError):
            memory.load(self.root, self.owner)
        self.assertTrue(memory.verify_store(self.root))
        rows = memory.recent(self.root)
        self.assertTrue(any("error" in r for r in rows))

    def test_z12_corrupted_lock_and_file_instead_of_heads_dir_handled_cleanly(self):
        self.save(done="Step 1")
        lock_path = self.logs / "loomroute-v1/_heads" / f"{memory._key(self.owner)}.lock"
        # Arbitrary garbage in .lock never causes AttributeError / OverflowError
        for junk in ("null", "[]", '{"pid": 99999999999999999999999999999999}'):
            lock_path.write_text(junk, encoding="utf-8")
            self.assertEqual(memory.load(self.root, self.owner)["revision"], 1)

        # File where _heads directory should be -> clean diagnostic, no traceback
        heads_dir = self.logs / "loomroute-v1/_heads"
        shutil.rmtree(heads_dir)
        heads_dir.write_text("not a directory", encoding="utf-8")
        errs = memory.verify_store(self.root)
        self.assertTrue(any("_heads" in e for e in errs))
        rows = memory.recent(self.root)
        self.assertTrue(any("error" in r for r in rows))

    def test_z13_z14_migrate_missing_history_fails_and_legacy_errors_surface(self):
        # Owner A is a healthy v2 owner
        self.save(done="Owner A healthy")
        base = self.logs / "loomroute-v1"
        missing_key = memory._key(self.other)
        # .heads.jsonl has a missing-directory entry for Owner B plus a truncated garbage line
        (base / ".heads.jsonl").write_text(
            json.dumps({"key": missing_key, "revision": 1, "summary_sha256": "a" * 64}) + "\n"
            + '{"key": "truncated\n',
            encoding="utf-8",
        )

        # Z13: migrate_store MUST NOT succeed or delete .heads.jsonl
        mig = memory.migrate_store(self.root)
        self.assertTrue(mig["errors"])
        self.assertFalse(mig["legacy_removed"])
        self.assertTrue((base / ".heads.jsonl").exists())

        # Z14: Owner B (no independent .head) is blocked on load & save; Owner A stays usable with warning
        with self.assertRaisesRegex(ValueError, "Legacy .heads.jsonl"):
            memory.load(self.root, self.other)
        with self.assertRaisesRegex(ValueError, "Legacy .heads.jsonl"):
            memory.save(self.root, self.other, {**self.data, "files": []})

        a_state = memory.load(self.root, self.owner)
        self.assertEqual(a_state["revision"], 1)
        self.assertTrue(a_state.get("warnings"))
        self.assertEqual(self.save(revision=1, done="Owner A still saves")["revision"], 2)

        rows = memory.recent(self.root)
        self.assertTrue(any(r["owner"] == ".heads.jsonl" and "error" in r for r in rows))
        self.assertTrue(any(r["owner"] == self.owner and "error" not in r for r in rows))

    def test_z15_canonical_cross_platform_key_and_legacy_windows_key_fallback(self):
        import hashlib

        # Canonical key ALWAYS uses forward slashes on every OS
        expected_posix_key = hashlib.sha256(b"work/demo-app").hexdigest()
        self.assertEqual(memory._key("work/demo-app"), expected_posix_key)

        # Legacy Windows backslash key (pre-v2.0.3) still opens cleanly as fallback
        win_key = memory._legacy_win_key("work/demo-app")
        self.assertNotEqual(win_key, expected_posix_key)
        base = self.logs / "loomroute-v1"
        v1 = base / win_key / "000000000001"
        v1.mkdir(parents=True)
        st = {
            "done": "Old Windows key record",
            "checked": "OK",
            "next": "Continue",
            "decisions": [],
            "blockers": [],
            "files": [],
            "sha256": {},
        }
        st_sha = memory._write(v1 / "state.json", st)
        memory._write(
            v1 / "summary.json",
            {
                "owner": "work/demo-app",
                "agent": "Codex",
                "revision": 1,
                "updated": "2026-12-27T10:00:00+00:00",
                "state_sha256": st_sha,
            },
        )
        loaded = memory.load(self.root, "work/demo-app")
        self.assertEqual(loaded["revision"], 1)
        self.assertEqual(loaded["done"], "Old Windows key record")
        self.assertEqual(memory.verify_store(self.root), [])

    def test_recent_isolates_corrupted_owner_folder(self):
        self.save(done="Healthy project")
        memory.save(self.root, self.other, {**self.data, "files": [], "done": "To corrupt"})
        other_key = memory._key(self.other)
        bad_summary = self.logs / "loomroute-v1" / other_key / "000000000001" / "summary.json"
        bad_summary.write_text("{corrupt", encoding="utf-8")
        rows = memory.recent(self.root)
        self.assertEqual(len(rows), 2)
        healthy = [r for r in rows if "error" not in r]
        broken = [r for r in rows if "error" in r]
        self.assertEqual(len(healthy), 1)
        self.assertEqual(healthy[0]["owner"], self.owner)
        self.assertEqual(len(broken), 1)
        # N08: Readable owner name is surfaced alongside key in both recent() and verify_store()
        self.assertEqual(broken[0]["owner"], self.other)
        self.assertIn(self.other, broken[0]["error"])
        errs = memory.verify_store(self.root)
        self.assertTrue(any(self.other in e for e in errs), f"Expected readable owner in {errs}")

    def test_n08_unidentifiable_corrupt_key_explains_how_to_inspect(self):
        base = self.logs / "loomroute-v1"
        orphan_key = "b" * 64
        v1 = base / orphan_key / "000000000001"
        v1.mkdir(parents=True)
        (v1 / "summary.json").write_text("{corrupt", encoding="utf-8")
        rows = memory.recent(self.root)
        self.assertEqual(len(rows), 1)
        self.assertIn(orphan_key, rows[0]["error"])
        self.assertIn("loomroute-v1/", rows[0]["error"])
        errs = memory.verify_store(self.root)
        self.assertTrue(any(orphan_key in e and "loomroute-v1/" in e for e in errs))

    def test_z16_z39_owner_bindings_preserves_history_forbids_merge_and_save_returns_files(self):
        meta1 = self.save(done="Before rename")
        # Z39: save() includes tracked files list alongside revision and updated timestamp
        self.assertEqual(meta1["files"], ["index.html"])
        self.assertEqual(meta1["owner"], self.owner)

        # Rename work/demo-app -> work/renamed-app and bind in owner-bindings.json
        old_dir = self.root / self.owner
        new_owner = "work/renamed-app"
        new_dir = self.root / new_owner
        old_dir.rename(new_dir)
        base = self.logs / "loomroute-v1"
        bindings_path = base / "owner-bindings.json"
        bindings_path.write_text(json.dumps({new_owner: self.owner}), encoding="utf-8")

        self.assertEqual(memory.verify_store(self.root), [])
        loaded = memory.load(self.root, new_owner)
        self.assertEqual(loaded["owner"], new_owner)
        self.assertEqual(loaded["revision"], 1)
        self.assertEqual(loaded["changed"], [])

        # Edit tracked file in renamed folder -> detected cleanly via load()
        (new_dir / "index.html").write_text("<h1>v2</h1>", encoding="utf-8")
        loaded_changed = memory.load(self.root, new_owner)
        self.assertEqual(loaded_changed["changed"], ["index.html"])

        # recent() maps old historical owner -> new active name
        rows = memory.recent(self.root)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["owner"], new_owner)

        # save() under new name continues chain as revision 2
        meta2 = memory.save(
            self.root,
            new_owner,
            {**self.data, "revision": 1, "done": "After rename"},
        )
        self.assertEqual(meta2["revision"], 2)
        self.assertEqual(meta2["owner"], new_owner)
        self.assertEqual(meta2["files"], ["index.html"])
        self.assertEqual(memory.verify_store(self.root), [])

        # Forbid merging two separate existing histories
        memory.save(self.root, self.other, {**self.data, "files": [], "done": "Other history"})
        bindings_path.write_text(json.dumps({self.other: self.owner}), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Cannot combine"):
            memory.load(self.root, self.other)
        self.assertTrue(memory.verify_store(self.root))

    def test_secret_filter_avoids_plain_english_token_false_positive(self):
        meta = self.save(done="Token: refreshed successfully")
        self.assertEqual(meta["revision"], 1)
        for real_secret in ("token=abc123", "access_token: ghp_1234567890abcdef"):
            with self.subTest(real_secret=real_secret), self.assertRaises(ValueError):
                self.save(revision=1, done=real_secret)

    def test_staging_cleaned_and_windows_acl_inherited(self):
        self.save()
        self.assertEqual(list(self.logs.rglob(".tmp-*")), [])
        version_dirs = [
            p for p in self.logs.rglob("*") if p.is_dir() and re.fullmatch("[0-9]{12}", p.name)
        ]
        self.assertEqual([p.name for p in version_dirs], ["000000000001"])

        if os.name == "nt":
            version = version_dirs[0]
            control = version.parent / "acl-control"
            control.mkdir()
            (control / "sample.json").write_text("{}", encoding="utf-8")
            script = r"""
$ErrorActionPreference = 'Stop'
$paths = @($env:LR_ACL_CONTROL, ($env:LR_ACL_CONTROL + '/sample.json'),
           $env:LR_ACL_VERSION, ($env:LR_ACL_VERSION + '/summary.json'),
           ($env:LR_ACL_VERSION + '/state.json'))
$result = foreach ($path in $paths) {
    $acl = Get-Acl -LiteralPath $path
    $rules = @($acl.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier]) |
        ForEach-Object {
            "$($_.IdentityReference.Value)|$([int]$_.FileSystemRights)|$($_.AccessControlType)|$($_.InheritanceFlags)|$($_.PropagationFlags)|$($_.IsInherited)"
        } | Sort-Object)
    @{protected=$acl.AreAccessRulesProtected; rules=$rules}
}
[Console]::Write(($result | ConvertTo-Json -Depth 4 -Compress))
"""
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                env={
                    **os.environ,
                    "LR_ACL_CONTROL": str(control),
                    "LR_ACL_VERSION": str(version),
                },
                capture_output=True,
                check=True,
            )
            folder, file_acl, actual, summary, state = json.loads(result.stdout)
            for expected, observed in ((folder, actual), (file_acl, summary), (file_acl, state)):
                self.assertFalse(observed["protected"])
                self.assertTrue(observed["rules"])
                self.assertEqual(expected["rules"], observed["rules"])


if __name__ == "__main__":
    unittest.main()
