import asyncio
import unittest
from fastapi.testclient import TestClient
from app.main import app
from app.config import settings
from app.proxy import ProxyManager
from app.services.comments import clean_timeline
from app.services.giveaway import pick_giveaway_winners
from app.schemas import CommentItem
from app.services.channel import parse_youtube_count

class TestYouTubeScraperAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.api_key = settings.API_KEY

    def test_health_check(self):
        """Verify public health endpoint works without auth."""
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "ok")
        self.assertIn("proxy", data)
        self.assertIn("database", data)

    def test_auth_protection(self):
        """Verify protected endpoints reject requests missing or using invalid API keys."""
        # Missing key -> 401
        res_missing = self.client.post("/api/v1/search", json={"query": "test"})
        self.assertEqual(res_missing.status_code, 401)

        # Invalid key -> 401
        res_invalid = self.client.post(
            "/api/v1/search",
            json={"query": "test"},
            headers={"X-API-Key": "wrong_key_123"}
        )
        self.assertEqual(res_invalid.status_code, 401)

        # Valid key via header
        res_valid = self.client.post(
            "/api/v1/video",
            json={"video_id": "invalid_id_format"},
            headers={"X-API-Key": self.api_key}
        )
        # Should authenticate successfully (even if video not found 404, auth passed)
        self.assertNotEqual(res_valid.status_code, 401)

    def test_timeline_cleaning(self):
        """Requirement 1: Test timeline / timestamp removal from comments."""
        sample_text = "Best moment at 01:23! Also check out 12:45 and 1:04:30 for the epic solo."
        cleaned, timestamps = clean_timeline(sample_text)
        
        self.assertIn("01:23", timestamps)
        self.assertIn("12:45", timestamps)
        self.assertIn("1:04:30", timestamps)
        self.assertEqual(len(timestamps), 3)
        self.assertNotIn("01:23", cleaned)
        self.assertNotIn("12:45", cleaned)
        self.assertNotIn("1:04:30", cleaned)
        self.assertEqual(cleaned, "Best moment at ! Also check out and for the epic solo.")

    def test_giveaway_randomizer(self):
        """Requirement 2: Test fair giveaway winner selection with deduplication and keywords."""
        comments = [
            CommentItem(id="1", author="alice", text="I want to win #giveaway", raw_text="I want to win #giveaway", published="1d", like_count="0"),
            CommentItem(id="2", author="alice", text="Spamming comment #giveaway", raw_text="Spamming comment #giveaway", published="1d", like_count="0"),
            CommentItem(id="3", author="bob", text="Great video", raw_text="Great video", published="1d", like_count="0"),
            CommentItem(id="4", author="carol", text="Pick me #giveaway", raw_text="Pick me #giveaway", published="1d", like_count="0"),
            CommentItem(id="5", author="dave", text="#giveaway entry", raw_text="#giveaway entry", published="1d", like_count="0"),
            CommentItem(id="6", author="creator_host", text="Host comment #giveaway", raw_text="Host comment #giveaway", published="1d", like_count="0"),
        ]

        result = pick_giveaway_winners(
            video_id="vid123",
            comments=comments,
            winner_count=2,
            backup_count=1,
            unique_users_only=True,
            keyword_filter="#giveaway",
            exclude_authors=["creator_host"]
        )

        self.assertEqual(result.video_id, "vid123")
        self.assertEqual(result.total_scraped, 6)
        # Eligible: alice, carol, dave (bob lacks hashtag, creator_host excluded, alice deduplicated)
        self.assertEqual(result.eligible_entries, 3)
        self.assertEqual(result.unique_participants, 3)
        self.assertEqual(len(result.winners), 2)
        self.assertEqual(len(result.backups), 1)

        winner_names = {w.author for w in result.winners}
        self.assertNotIn("creator_host", winner_names)
        self.assertNotIn("bob", winner_names)

    def test_youtube_count_parser(self):
        """Test numeric string parsing for YouTube stats."""
        self.assertEqual(parse_youtube_count("21.2M subscribers"), 21_200_000)
        self.assertEqual(parse_youtube_count("1.8K videos"), 1_800)
        self.assertEqual(parse_youtube_count("500 views"), 500)
        self.assertEqual(parse_youtube_count("1.2B views"), 1_200_000_000)
        self.assertIsNone(parse_youtube_count(None))

    def test_proxy_manager_rotation(self):
        """Verify ProxyManager rotation and redaction."""
        pm = ProxyManager()
        pm._proxies = [
            "http://user:secret1@proxy1.com:8080",
            "http://user:secret2@proxy2.com:8080"
        ]
        pm._strategy = "round-robin"
        
        first = pm.get_proxy()
        second = pm.get_proxy()
        third = pm.get_proxy()
        
        self.assertEqual(first, "http://user:secret1@proxy1.com:8080")
        self.assertEqual(second, "http://user:secret2@proxy2.com:8080")
        self.assertEqual(third, "http://user:secret1@proxy1.com:8080")

        # Check redaction info (passwords masked)
        info = pm.get_redacted_info()
        self.assertTrue(info["configured"])
        self.assertEqual(info["total_proxies"], 2)
        self.assertIn("http://user:***@proxy1.com:8080", info["active_proxies"])

    def test_competitor_and_subscriber_endpoints(self):
        """Requirement 3 & 4: Test competitor CRUD and subscriber history endpoints."""
        headers = {"X-API-Key": self.api_key}

        # List competitors (initially empty or existing)
        res_list = self.client.get("/api/v1/competitors", headers=headers)
        self.assertEqual(res_list.status_code, 200)
        data = res_list.json()
        self.assertIn("competitors", data)

        # Check subscriber history endpoint returns valid response structure
        res_hist = self.client.get("/api/v1/subscribers/history/UC_dummy_test_123", headers=headers)
        self.assertEqual(res_hist.status_code, 200)
        hist_data = res_hist.json()
        self.assertEqual(hist_data["channel_id"], "UC_dummy_test_123")
        self.assertEqual(hist_data["total_snapshots"], 0)

    def test_subscriber_delta_calculation(self):
        """Test daily up/down subscriber difference deduction."""
        import asyncio
        from datetime import datetime, timezone
        from app.database import db
        from app.services.subscriber_watch import get_subscriber_history

        test_channel_id = "UC_test_delta_channel"

        async def run_delta_test():
            await db.execute("DELETE FROM subscriber_snapshots WHERE channel_id = ?", test_channel_id)
            now_iso = datetime.now(timezone.utc).isoformat()
            # Insert day 1: 1,000,000 subscribers
            await db.execute(
                "INSERT INTO subscriber_snapshots (channel_id, subscriber_count, subscriber_text, video_count, recorded_at) VALUES (?, ?, ?, ?, ?)",
                test_channel_id, 1000000, "1M subscribers", 50, now_iso
            )
            # Insert day 2: 1,015,000 subscribers (+15,000 up)
            await db.execute(
                "INSERT INTO subscriber_snapshots (channel_id, subscriber_count, subscriber_text, video_count, recorded_at) VALUES (?, ?, ?, ?, ?)",
                test_channel_id, 1015000, "1.01M subscribers", 51, now_iso
            )

            history = await get_subscriber_history(test_channel_id, limit=2)
            self.assertEqual(history.total_snapshots, 2)
            curr = history.snapshots[0].subscriber_count
            prev = history.snapshots[1].subscriber_count
            delta = curr - prev
            direction = "up" if delta > 0 else "down"
            pct = round((delta / prev) * 100, 2)
            
            self.assertEqual(delta, 15000)
            self.assertEqual(direction, "up")
            self.assertEqual(pct, 1.5)

            # Clean up
            await db.execute("DELETE FROM subscriber_snapshots WHERE channel_id = ?", test_channel_id)

        asyncio.run(run_delta_test())

if __name__ == "__main__":
    unittest.main()
