import os
import json
import asyncio
import pytest

if os.getenv("RUN_PROVIDER_INTEGRATION_TESTS") != "1":
    pytest.skip(
        "Skipping MCP integration tests. Set RUN_PROVIDER_INTEGRATION_TESTS=1 to enable.",
        allow_module_level=True,
    )


def test_mcp_client():
    from fastmcp import Client
    from main import mcp

    def _extract_payload(result):
        if getattr(result, "content", None):
            return json.loads(result.content[0].text)
        structured = getattr(result, "structured_content", None) or {}
        if "result" in structured:
            return structured["result"]
        raise AssertionError("Result has neither text content nor structured result")

    def _assert_envelope(payload):
        assert isinstance(payload, dict), f"payload is not an object: {type(payload)}"
        assert "ok" in payload and "data" in payload and "error" in payload
        return payload["data"], payload["error"], payload["ok"]

    async def _run() -> None:
        # Use FastMCP's testing client which can directly connect to the app instance
        async with Client(mcp) as client:
            print(" Connected to MCP Server (REAL Backend)")

            # 1. List namespaces
            print("\n[1] Testing list_namespaces tool...")
            result = await client.call_tool("list_namespaces", arguments={})

            # Validate result structure
            payload = _extract_payload(result)
            namespaces, err, ok = _assert_envelope(payload)
            assert ok is True
            assert err is None
            assert isinstance(namespaces, list), "namespaces is not a list"

            print(f"Found {len(namespaces)} namespaces: {namespaces}")
            if not namespaces:
                print("⚠️ No namespaces found. Skip namespace-specific checks.")
                return

            namespace = namespaces[0]

            # 2. List skills in namespace
            print(f"\n[2] Testing list_skills_in_namespace tool (namespace={namespace})...")
            result = await client.call_tool(
                "list_skills_in_namespace",
                arguments={"namespace": namespace, "limit": 5},
            )

            payload = _extract_payload(result)
            skills, err, ok = _assert_envelope(payload)
            assert ok is True
            assert err is None
            assert isinstance(skills, list), "skills is not a list"

            print(f"Found {len(skills)} skills:")
            for s in skills:
                print(f" - {s['name']} (ID: {s['id']})")

            if not skills:
                print("⚠️ No skills found in namespace. Skip skill-specific checks.")
                return

            # 3. Search Skills
            print(f"\n[3] Testing search_skills tool (namespace={namespace})...")
            result = await client.call_tool(
                "search_skills",
                arguments={"query": "data processing", "namespace": namespace, "limit": 3},
            )

            payload = _extract_payload(result)
            results, err, ok = _assert_envelope(payload)
            assert ok is True
            assert err is None
            assert isinstance(results, list), "search results is not a list"

            print(f"Search results for 'data processing':")
            for r in results:
                print(f" - {r['name']} (Score: {r.get('score', 'N/A')})")

            # 4. Get Skill Content
            target_id = skills[0]['id']
            print(f"\n[4] Testing get_skill tool for '{target_id}'...")

            result = await client.call_tool(
                "get_skill",
                arguments={"skill_id": target_id, "namespace": namespace},
            )

            payload = _extract_payload(result)
            data, err, ok = _assert_envelope(payload)
            assert ok is True
            assert err is None
            assert isinstance(data, dict), f"get_skill result is not an object: {type(data)}"
            assert data.get("id") == target_id
            assert data.get("namespace") == namespace
            assert isinstance(data.get("content"), str)
            assert isinstance(data.get("resources"), list)
            print("✅ get_skill verification successful")

    asyncio.run(_run())
