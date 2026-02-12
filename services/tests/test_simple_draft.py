import httpx


async def test_step_by_step(api_test_app):
    transport = httpx.ASGITransport(app=api_test_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver", timeout=30.0) as client:
        # Step 1: create draft without attachments
        r = await client.post(
            "/v1/skills/",
            json={
                "id": "test-simple",
                "namespace": "test",
                "content": "---\nname: Simple\n---\nTest",
            },
        )
        assert r.status_code == 200

        # Step 2: create draft with one attachment
        r = await client.post(
            "/v1/skills/",
            json={
                "id": "test-one-file",
                "namespace": "test",
                "content": "---\nname: One File\n---\nTest",
                "files": [{"path": "test.txt", "content": "hello"}],
            },
        )
        assert r.status_code == 200

        # Step 3: publish from draft only
        r = await client.post(
            "/v1/skills/publish",
            json={
                "id": "test-one-file",
                "namespace": "test",
                "version": "v1.0.0",
                "message": "Test publish",
            },
        )
        assert r.status_code == 200
        payload = r.json()
        assert payload["success"] is True
        assert payload["version"] == "v1.0.0"

        # Step 4: verify skill detail and one-file read endpoint
        r = await client.get("/v1/skills/test-one-file", params={"namespace": "test"})
        assert r.status_code == 200
        skill = r.json()
        file_paths = {f["path"] for f in skill.get("files", [])}
        assert "SKILL.md" in file_paths
        assert "test.txt" in file_paths

        r = await client.get(
            "/v1/skills/test-one-file/files/content",
            params={"namespace": "test", "path": "test.txt"},
        )
        assert r.status_code == 200
        assert r.json()["content"] == "hello"
