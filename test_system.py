"""
Automated Smoke Test Verification for Multi-Profile Web Automation System.
Verifies Database operations, Proxy parsing, Playwright context initialization,
and FastAPI endpoint responses.
"""

import os
import sys
import shutil
import asyncio
import unittest
from fastapi.testclient import TestClient

# Ensure current directory is on python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import database as db
import browser_engine as engine
from main import app


class TestDatabaseLayer(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await db.init_db()

    async def test_profile_and_queue_lifecycle(self):
        # Create test profile
        test_id = "test_profile_smoke"
        # Cleanup if exists
        await db.delete_profile(test_id)

        profile = await db.create_profile(
            profile_id=test_id,
            label="Smoke Test Profile",
            proxy_url="http://user:pass@127.0.0.1:8080",
            daily_limit=20
        )
        self.assertIsNotNone(profile)
        self.assertEqual(profile["id"], test_id)
        self.assertEqual(profile["daily_limit"], 20)

        # Update status
        await db.update_profile_status(test_id, "running")
        updated = await db.get_profile(test_id)
        self.assertEqual(updated["status"], "running")

        # Add queue items
        item_id1 = await db.add_queue_item(test_id, "https://example.com/profile/1", "Hello there!")
        self.assertGreater(item_id1, 0)

        bulk_items = [
            (test_id, "https://example.com/profile/2", "Note 2"),
            (test_id, "https://example.com/profile/3", None)
        ]
        inserted = await db.add_queue_items_bulk(bulk_items)
        self.assertEqual(inserted, 2)

        # Retrieve pending items
        pending = await db.get_pending_queue_items(test_id, limit=10)
        self.assertEqual(len(pending), 3)

        # Update item status
        await db.update_queue_item_status(item_id1, "completed", error_message="Dispatched")
        items = await db.get_queue_items(profile_id=test_id)
        completed_items = [i for i in items if i["status"] == "completed"]
        self.assertEqual(len(completed_items), 1)

        # Get dashboard stats
        stats = await db.get_dashboard_stats()
        self.assertGreaterEqual(stats["total_profiles"], 1)

        # Test update_profile
        await db.update_profile(test_id, label="Updated Label", proxy_url=None, daily_limit=25)
        prof_updated = await db.get_profile(test_id)
        self.assertEqual(prof_updated["label"], "Updated Label")
        self.assertIsNone(prof_updated["proxy_url"])
        self.assertEqual(prof_updated["daily_limit"], 25)

        # Test add_discovered_target (>100 mutual connections & deduplication)
        disc_url = "https://www.linkedin.com/in/mutual-leader"
        added1 = await db.add_discovered_target(test_id, disc_url, mutual_count=145, name="Mutual Leader")
        self.assertTrue(added1)

        # Duplicate should be ignored
        added2 = await db.add_discovered_target(test_id, disc_url, mutual_count=145, name="Mutual Leader")
        self.assertFalse(added2)

        # Test Auto-Pilot fields and queries
        ap_test_id = "test_ap_profile"
        await db.delete_profile(ap_test_id)
        ap_prof = await db.create_profile(
            profile_id=ap_test_id,
            label="AutoPilot Profile",
            daily_limit=20,
            auto_pilot=1,
            schedule_hour=8
        )
        self.assertEqual(ap_prof["auto_pilot"], 1)
        self.assertEqual(ap_prof["schedule_hour"], 8)
        self.assertIsNone(ap_prof["last_auto_run_date"])

        # Check today sent count initially 0
        today_sent = await db.get_today_sent_count(ap_test_id)
        self.assertEqual(today_sent, 0)

        # Check due profiles
        due = await db.get_auto_pilot_due_profiles(current_hour=10, today_str="2026-10-02")
        self.assertTrue(any(p["id"] == ap_test_id for p in due))

        # Record run completed
        await db.record_daily_auto_run_completed(ap_test_id, "2026-10-02")
        due_after = await db.get_auto_pilot_due_profiles(current_hour=10, today_str="2026-10-02")
        self.assertFalse(any(p["id"] == ap_test_id for p in due_after))

        # Test reset_stale_profile_statuses
        await db.update_profile_status(ap_test_id, "running")
        recovered = await db.reset_stale_profile_statuses()
        self.assertGreaterEqual(recovered, 1)
        prof_st = await db.get_profile(ap_test_id)
        self.assertEqual(prof_st["status"], "idle")

        # Test auto_heal_stuck_profiles watchdog
        import scheduler
        await db.update_profile_status(ap_test_id, "authenticating")
        await scheduler.auto_heal_stuck_profiles()
        prof_healed = await db.get_profile(ap_test_id)
        self.assertEqual(prof_healed["status"], "idle")

        # Toggle auto-pilot off
        await db.update_profile_auto_pilot(ap_test_id, auto_pilot=0)
        due_off = await db.get_auto_pilot_due_profiles(current_hour=10, today_str="2026-10-03")
        self.assertFalse(any(p["id"] == ap_test_id for p in due_off))

        # Test My Network connection method tracking
        net_test_id = "test_net_profile"
        await db.delete_profile(net_test_id)
        await db.create_profile(net_test_id, label="Network Test Profile", daily_limit=30)

        # Record 4 via Network
        await db.record_sent_connection(
            net_test_id, 
            "https://www.linkedin.com/in/vp-eng-stripe", 
            mutual_count=140, 
            name="VP Eng Stripe", 
            role_label="Tech Founder", 
            method="network"
        )
        await db.record_sent_connection(
            net_test_id, 
            "https://www.linkedin.com/in/tech-recruiter-meta", 
            mutual_count=110, 
            name="Recruiter Meta", 
            role_label="HR / Recruiter", 
            method="network"
        )
        await db.record_sent_connection(
            net_test_id, 
            "https://www.linkedin.com/in/founder-ai", 
            mutual_count=130, 
            name="Founder AI", 
            role_label="Tech Founder", 
            method="network"
        )
        await db.record_sent_connection(
            net_test_id, 
            "https://www.linkedin.com/in/staff-swe-google", 
            mutual_count=115, 
            name="Staff SWE Google", 
            role_label="Software Engineer", 
            method="network"
        )

        counts = await db.get_today_method_counts(net_test_id)
        self.assertEqual(counts["total"], 4)
        self.assertEqual(counts["network"], 4)

        # Test recording accepted incoming connection
        await db.record_accepted_connection(net_test_id, sender_name="Incoming John", sender_url="https://www.linkedin.com/in/incoming-john")
        accepted_today = await db.get_today_accepted_count(net_test_id)
        self.assertEqual(accepted_today, 1)

        # Verify today_sent_count is still 4 (accepted invitations do not consume outgoing daily cap)
        sent_today = await db.get_today_sent_count(net_test_id)
        self.assertEqual(sent_today, 4)

        # Check get_all_profiles has today_sent_count and today_accepted_count populated
        all_profs = await db.get_all_profiles()
        net_prof = next((p for p in all_profs if p["id"] == net_test_id), None)
        self.assertIsNotNone(net_prof)
        self.assertEqual(net_prof["today_sent_count"], 4)
        self.assertEqual(net_prof["today_accepted_count"], 1)

        await db.delete_profile(net_test_id)


        # Cleanup
        deleted = await db.delete_profile(test_id)
        self.assertTrue(deleted)



class TestBrowserEngine(unittest.TestCase):
    def test_proxy_parser(self):
        # Test standard http
        p1 = engine.parse_proxy_settings("http://127.0.0.1:8080")
        self.assertEqual(p1["server"], "http://127.0.0.1:8080")
        self.assertNotIn("username", p1)

        # Test auth proxy
        p2 = engine.parse_proxy_settings("http://myuser:mypass@proxy.corp.net:3128")
        self.assertEqual(p2["server"], "http://proxy.corp.net:3128")
        self.assertEqual(p2["username"], "myuser")
        self.assertEqual(p2["password"], "mypass")

        # Test socks5
        p3 = engine.parse_proxy_settings("socks5://10.0.0.1:1080")
        self.assertEqual(p3["server"], "socks5://10.0.0.1:1080")

        # Test None / empty / example placeholder
        self.assertIsNone(engine.parse_proxy_settings(None))
        self.assertIsNone(engine.parse_proxy_settings("   "))
        self.assertIsNone(engine.parse_proxy_settings("http://user:pass@proxy.example.com:8080"))

    def test_playwright_stealth_and_network_script(self):
        async def run_test():
            from playwright.async_api import async_playwright
            async with async_playwright() as pw:
                context = await engine.launch_profile_context(
                    pw,
                    profile_id="smoke_pw_test",
                    headless=True
                )
                page = await context.new_page()
                await page.goto("about:blank")
                # Verify stealth script injected
                webdriver_val = await page.evaluate("() => navigator.webdriver")
                languages_val = await page.evaluate("() => navigator.languages")
                has_chrome = await page.evaluate("() => typeof window.chrome === 'object'")

                self.assertIsNone(webdriver_val)
                self.assertIn("en-US", languages_val)
                self.assertTrue(has_chrome)

                # Set up HTML mock of LinkedIn My Network recommendations
                mock_html = """
                <html><body>
                    <ul class="discover-entity-type-card-container">
                        <li class="discover-entity-type-card">
                            <a class="app-aware-link" href="https://www.linkedin.com/in/alex-founder">
                                <span class="discover-person-card__name">Alex Tech</span>
                            </a>
                            <div class="discover-person-card__occupation">Co-Founder & CTO at AI Startup</div>
                            <span class="member-insights__count">125 mutual connections</span>
                            <button aria-label="Invite Alex to connect">Connect</button>
                        </li>
                        <li class="discover-entity-type-card">
                            <a class="app-aware-link" href="https://www.linkedin.com/in/sarah-recruiter">
                                <span class="discover-person-card__name">Sarah Recruiter</span>
                            </a>
                            <div class="discover-person-card__occupation">Technical Recruiter at Google</div>
                            <span class="member-insights__count">140 mutual connections</span>
                            <button aria-label="Invite Sarah to connect">Connect</button>
                        </li>
                        <li class="discover-entity-type-card">
                            <a class="app-aware-link" href="https://www.linkedin.com/in/david-dev">
                                <span class="discover-person-card__name">David SWE</span>
                            </a>
                            <div class="discover-person-card__occupation">Senior Software Engineer at Meta</div>
                            <span class="member-insights__count">110 mutual connections</span>
                            <button aria-label="Invite David to connect">Connect</button>
                        </li>
                    </ul>
                </body></html>
                """
                await page.set_content(mock_html)

                # Evaluate SCRIPT_SCAN_CANDIDATES
                cands = await page.evaluate(engine.SCRIPT_SCAN_CANDIDATES)
                self.assertEqual(len(cands), 3)
                self.assertTrue(any(c["role_category"] == "TECH_FOUNDER" for c in cands))
                self.assertTrue(any(c["role_category"] == "HR_RECRUITER" for c in cands))
                self.assertTrue(any(c["role_category"] == "SOFTWARE_ENGINEER" for c in cands))
                self.assertTrue(all(c["mutual_count"] >= 100 for c in cands))
                self.assertIsNotNone(cands[0]["btnTag"])

                # Evaluate SCRIPT_SCAN_ACCEPT_BUTTONS on mock received invitations
                mock_invitations_html = """
                <html><body>
                    <ul class="artdeco-list">
                        <li class="invitation-card">
                            <a href="https://www.linkedin.com/in/alice-incoming">
                                <span class="invitation-card__title">Alice Wonder</span>
                            </a>
                            <button aria-label="Accept Alice Wonder's invitation">Accept</button>
                        </li>
                        <li class="invitation-card">
                            <a href="https://www.linkedin.com/in/bob-incoming">
                                <span class="invitation-card__title">Bob Builder</span>
                            </a>
                            <button class="invitation-card__action-btn--accept">Accept</button>
                        </li>
                    </ul>
                </body></html>
                """
                await page.set_content(mock_invitations_html)
                accept_btns = await page.evaluate(engine.SCRIPT_SCAN_ACCEPT_BUTTONS)
                self.assertEqual(len(accept_btns), 2)
                self.assertEqual(accept_btns[0]["name"], "Alice Wonder")
                self.assertEqual(accept_btns[1]["name"], "Bob Builder")
                self.assertIsNotNone(accept_btns[0]["tag"])

                await context.close()

                # Verify profile directory created
                test_dir = os.path.join(engine.PROFILES_DIR, "smoke_pw_test")
                self.assertTrue(os.path.exists(test_dir))
                shutil.rmtree(test_dir, ignore_errors=True)

        asyncio.run(run_test())


class TestFastAPIRoutes(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_dashboard_endpoint(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Profile Orchestrator", response.text)
        self.assertIn("Automation Queue", response.text)

    def test_api_stats_endpoint(self):
        response = self.client.get("/api/stats")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("total_profiles", data)
        self.assertIn("pending_items", data)

    def test_api_profiles_endpoint(self):
        response = self.client.get("/api/profiles")
        self.assertEqual(response.status_code, 200)
        self.assertIn("profiles", response.json())

    def test_api_queue_endpoint(self):
        response = self.client.get("/api/queue")
        self.assertEqual(response.status_code, 200)
        self.assertIn("items", response.json())

    def test_download_sample_csv(self):
        response = self.client.get("/download-sample-csv")
        self.assertEqual(response.status_code, 200)
        self.assertIn("target_url,custom_note", response.text)

    def test_scheduler_status_endpoint(self):
        response = self.client.get("/api/scheduler/status")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("today_date", data)
        self.assertIn("profiles", data)

    def test_reset_profile_endpoint(self):
        # Create a test profile in running status and test the reset endpoint
        test_id = "test_reset_route_prof"
        asyncio.run(db.delete_profile(test_id))
        asyncio.run(db.create_profile(profile_id=test_id, label="Reset Test", daily_limit=10))
        asyncio.run(db.update_profile_status(test_id, "running"))

        # Verify status is running
        p = asyncio.run(db.get_profile(test_id))
        self.assertEqual(p["status"], "running")

        # Test POST /api/profiles/reset/{id}
        resp = self.client.post(f"/api/profiles/reset/{test_id}")
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()["success"])

        # Verify status reset to idle
        p_after = asyncio.run(db.get_profile(test_id))
        self.assertEqual(p_after["status"], "idle")
        asyncio.run(db.delete_profile(test_id))

    def test_api_logs_endpoint(self):
        resp = self.client.get("/api/logs?lines=10")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("logs", data)
        self.assertIsInstance(data["logs"], list)


if __name__ == "__main__":
    unittest.main()

