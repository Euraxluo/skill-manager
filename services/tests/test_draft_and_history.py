import httpx


async def test_draft_publish(api_test_app):
    transport = httpx.ASGITransport(app=api_test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver", timeout=30.0) as client:
        # Step 1: create draft with 2 attachments
        r = await client.post(
            "/v1/skills/",
            json={
                "id": "test-draft-files",
                "namespace": "test",
                "content": "---\nname: Test Draft Files\n---\nTest content",
                "files": [
                    {"path": "data/sample.csv", "content": "col1,col2\\n1,2"},
                    {"path": "script.py", "content": "print('hello')"},
                ],
            },
        )
        assert r.status_code == 200

        # Step 2: publish from draft without explicit files
        r = await client.post(
            "/v1/skills/publish",
            json={
                "id": "test-draft-files",
                "namespace": "test",
                "version": "v1.0.0",
                "message": "Test auto-copy from draft",
            },
        )
        assert r.status_code == 200
        result = r.json()
        assert result["success"] is True
        assert result["version"] == "v1.0.0"

        # Step 3: verify files
        r = await client.get("/v1/skills/test-draft-files", params={"namespace": "test"})
        assert r.status_code == 200
        skill = r.json()
        files = {f.get("path") for f in skill.get("files", [])}
        assert {"SKILL.md", "data/sample.csv", "script.py"}.issubset(files)


async def test_history(api_test_app):
    transport = httpx.ASGITransport(app=api_test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver", timeout=30.0) as client:
        # Prepare one published version first
        await client.post(
            "/v1/skills/",
            json={
                "id": "history-check-skill",
                "namespace": "test",
                "content": "---\nname: History Check\n---\nBody",
            },
        )
        await client.post(
            "/v1/skills/publish",
            json={
                "id": "history-check-skill",
                "namespace": "test",
                "version": "v1.2.3",
                "message": "init",
            },
        )

        r = await client.get("/v1/skills/history-check-skill/versions", params={"namespace": "test"})
        assert r.status_code == 200
        versions = r.json()
        assert len(versions) >= 1
        assert versions[0]["version"] == "v1.2.3"
