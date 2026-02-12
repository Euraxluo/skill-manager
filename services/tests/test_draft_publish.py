import httpx


TEST_SKILL_ID = "test-draft-attach-publish"
TEST_NAMESPACE = "test"


async def test_draft_publish_with_attachments(api_test_app):
    transport = httpx.ASGITransport(app=api_test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver", timeout=30.0) as client:
        # Step 1: save draft with attachments
        draft_payload = {
            "id": TEST_SKILL_ID,
            "namespace": TEST_NAMESPACE,
            "content": """---
name: Test Skill With Attachments
description: Testing draft file publishing
---

# Test Skill

This skill has attachments.
""",
            "files": [
                {"path": "data/sample.csv", "content": "col1,col2\\n1,2\\n3,4"},
                {"path": "scripts/tool.py", "content": "print('hello from tool')"},
                {"path": "config/settings.json", "content": '{"key": "value"}'},
            ],
        }
        response = await client.post("/v1/skills/", json=draft_payload)
        assert response.status_code == 200

        # Step 2: publish without code/files in request
        publish_payload = {
            "id": TEST_SKILL_ID,
            "namespace": TEST_NAMESPACE,
            "version": "v1.0.0",
            "message": "Testing auto-copy from draft",
            "author": "test-bot",
        }
        response = await client.post("/v1/skills/publish", json=publish_payload)
        assert response.status_code == 200
        result = response.json()
        assert result["success"] is True
        assert result["version"] == "v1.0.0"

        # Step 3: verify version history
        response = await client.get(
            f"/v1/skills/{TEST_SKILL_ID}/versions",
            params={"namespace": TEST_NAMESPACE},
        )
        assert response.status_code == 200
        versions = response.json()
        assert len(versions) >= 1
        assert any(v.get("version") == "v1.0.0" for v in versions)

        # Step 4: verify published skill files exist
        response = await client.get(
            f"/v1/skills/{TEST_SKILL_ID}",
            params={"namespace": TEST_NAMESPACE},
        )
        assert response.status_code == 200
        skill = response.json()
        actual_files = {f.get("path") for f in skill.get("files", [])}

        expected_files = {"SKILL.md", "data/sample.csv", "scripts/tool.py", "config/settings.json"}
        assert expected_files.issubset(actual_files)
