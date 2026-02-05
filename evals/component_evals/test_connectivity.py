"""
Simple connectivity tests for OpenAI API.

Run this first to verify your API configuration is working:
    pytest evals/test_connectivity.py -v

This is a quick sanity check before running the full test suite.
"""
import os

import pytest

# Skip if no API key
pytestmark = pytest.mark.skipif(
    not (os.getenv("OPENAI_API_KEY") or os.getenv("MX_OPENAI_API_KEY")),
    reason="OPENAI_API_KEY or MX_OPENAI_API_KEY not set"
)


class TestOpenAIConnectivity:
    """Quick connectivity tests for OpenAI API."""
    
    @pytest.fixture
    def openai_client(self):
        """Create OpenAI client based on configuration."""
        api_key = os.getenv("MX_OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY")
        azure_endpoint = os.getenv("MX_AZURE_OPENAI_ENDPOINT")
        
        if azure_endpoint:
            from openai import AzureOpenAI
            return AzureOpenAI(
                api_key=api_key,
                api_version=os.getenv("MX_AZURE_OPENAI_API_VERSION", "2024-02-15-preview"),
                azure_endpoint=azure_endpoint,
            )
        else:
            from openai import OpenAI
            return OpenAI(api_key=api_key)
    
    @pytest.fixture
    def async_openai_client(self):
        """Create async OpenAI client based on configuration."""
        api_key = os.getenv("MX_OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY")
        azure_endpoint = os.getenv("MX_AZURE_OPENAI_ENDPOINT")
        
        if azure_endpoint:
            from openai import AsyncAzureOpenAI
            return AsyncAzureOpenAI(
                api_key=api_key,
                api_version=os.getenv("MX_AZURE_OPENAI_API_VERSION", "2024-02-15-preview"),
                azure_endpoint=azure_endpoint,
            )
        else:
            from openai import AsyncOpenAI
            return AsyncOpenAI(api_key=api_key)
    
    def test_sync_chat_completion(self, openai_client):
        """Test synchronous chat completion API connectivity."""
        azure_endpoint = os.getenv("MX_AZURE_OPENAI_ENDPOINT")
        
        if azure_endpoint:
            deployment = os.getenv("MX_AZURE_OPENAI_DEPLOYMENT_NAME")
            if not deployment:
                pytest.skip("MX_AZURE_OPENAI_DEPLOYMENT_NAME not set for Azure OpenAI")
            model = deployment
        else:
            model = os.getenv("MX_OPENAI_MODEL", "gpt-4o")
        
        response = openai_client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": "Say 'connected' and nothing else."}],
            max_tokens=10,
        )
        
        assert response is not None
        assert response.choices is not None
        assert len(response.choices) > 0
        assert response.choices[0].message is not None
        assert response.choices[0].message.content is not None
        
        content = response.choices[0].message.content.lower()
        assert "connected" in content or len(content) > 0
        
        print(f"\n✅ OpenAI Chat API connected! Response: {response.choices[0].message.content}")
    
    @pytest.mark.asyncio
    async def test_async_chat_completion(self, async_openai_client):
        """Test asynchronous chat completion API connectivity."""
        azure_endpoint = os.getenv("MX_AZURE_OPENAI_ENDPOINT")
        
        if azure_endpoint:
            deployment = os.getenv("MX_AZURE_OPENAI_DEPLOYMENT_NAME")
            if not deployment:
                pytest.skip("MX_AZURE_OPENAI_DEPLOYMENT_NAME not set for Azure OpenAI")
            model = deployment
        else:
            model = os.getenv("MX_OPENAI_MODEL", "gpt-4o")
        
        response = await async_openai_client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": "Say 'async connected' and nothing else."}],
            max_tokens=10,
        )
        
        assert response is not None
        assert response.choices is not None
        assert len(response.choices) > 0
        
        print(f"\n✅ OpenAI Async Chat API connected! Response: {response.choices[0].message.content}")
    
    def test_embeddings(self, openai_client):
        """Test embeddings API connectivity."""
        azure_endpoint = os.getenv("MX_AZURE_OPENAI_ENDPOINT")
        
        if azure_endpoint:
            deployment = os.getenv("MX_AZURE_OPENAI_EMBEDDING_DEPLOYMENT_NAME")
            if not deployment:
                pytest.skip("MX_AZURE_OPENAI_EMBEDDING_DEPLOYMENT_NAME not set for Azure OpenAI")
            model = deployment
        else:
            model = os.getenv("MX_OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
        
        response = openai_client.embeddings.create(
            model=model,
            input="Test embedding connectivity",
        )
        
        assert response is not None
        assert response.data is not None
        assert len(response.data) > 0
        assert response.data[0].embedding is not None
        assert len(response.data[0].embedding) > 0
        
        print(f"\n✅ OpenAI Embeddings API connected! Vector dimension: {len(response.data[0].embedding)}")


class TestConfigurationInfo:
    """Display current API configuration."""
    
    def test_show_configuration(self):
        """Show current OpenAI configuration (always passes)."""
        api_key = os.getenv("MX_OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY")
        azure_endpoint = os.getenv("MX_AZURE_OPENAI_ENDPOINT")
        
        print("\n" + "=" * 60)
        print("OpenAI Configuration")
        print("=" * 60)
        
        if api_key:
            masked_key = api_key[:8] + "..." + api_key[-4:] if len(api_key) > 12 else "***"
            print(f"API Key: {masked_key}")
        else:
            print("API Key: NOT SET ❌")
        
        if azure_endpoint:
            print(f"Mode: Azure OpenAI")
            print(f"Endpoint: {azure_endpoint}")
            print(f"Chat Deployment: {os.getenv('MX_AZURE_OPENAI_DEPLOYMENT_NAME', 'NOT SET')}")
            print(f"Embedding Deployment: {os.getenv('MX_AZURE_OPENAI_EMBEDDING_DEPLOYMENT_NAME', 'NOT SET')}")
            print(f"API Version: {os.getenv('MX_AZURE_OPENAI_API_VERSION', '2024-02-15-preview')}")
        else:
            print(f"Mode: OpenAI (direct)")
            print(f"Chat Model: {os.getenv('MX_OPENAI_MODEL', 'gpt-4o (default)')}")
            print(f"Embedding Model: {os.getenv('MX_OPENAI_EMBEDDING_MODEL', 'text-embedding-3-small (default)')}")
        
        print("=" * 60)
        
        # This test always passes - it's just for info
        assert True
