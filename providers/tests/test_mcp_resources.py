import os
import asyncio
import pytest
from fastmcp import Client
from main import mcp

if os.getenv("RUN_PROVIDER_INTEGRATION_TESTS") != "1":
    pytest.skip(
        "Skipping MCP integration tests. Set RUN_PROVIDER_INTEGRATION_TESTS=1 to enable.",
        allow_module_level=True,
    )

@pytest.mark.asyncio
async def test_mcp_resources_via_client():
    """
    Test that resources provided by NamespacedSkillsDirectoryProvider 
    are accessible via the FastMCP Client.
    """
    async with Client(mcp) as client:
        print("\n Connected to MCP Server for Resource Testing")
        
        # 1. List resources
        print("[1] Testing list_resources...")
        resources = await client.list_resources()
        assert isinstance(resources, list), "resources should be a list"
        print(f"Found {len(resources)} resources")
        
        if not resources:
            pytest.skip("No resources found in .skills directory to test against.")
            return
            
        # 2. Inspect a few resources
        for i, res in enumerate(resources[:3]):
            print(f" - Resource {i}: {res.uri} ({res.mimeType})")
            assert str(res.uri).startswith("skill://"), f"Invalid URI: {res.uri}"
            
        # 3. Get resource content
        target_res = resources[0]
        print(f"\n[2] Testing get_resource for '{target_res.uri}'...")
        
        # FastMCP Client read_resource returns a list of contents
        contents = await client.read_resource(target_res.uri)
        
        assert isinstance(contents, list) and len(contents) > 0
        result = contents[0]
        
        assert str(result.uri) == str(target_res.uri)
        
        if hasattr(result, "text") and result.text is not None:
            print(f"✅ Resource is Text. Length: {len(result.text)}")
            assert isinstance(result.text, str)
        elif hasattr(result, "data") and result.data is not None:
            print(f"✅ Resource is Binary. Size: {len(result.data)} bytes")
            assert isinstance(result.data, bytes)
        else:
            pytest.fail(f"Resource result has neither text nor data or is empty: {result}")

if __name__ == "__main__":
    asyncio.run(test_mcp_resources_via_client())
