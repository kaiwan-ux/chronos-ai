#!/usr/bin/env python3
"""
Quick test script to verify LLM API connection and streaming
Run this to diagnose connection issues: python test_llm_connection.py
"""
import asyncio
import sys
from src.core.config import settings
from src.infrastructure.llm.openai_client import OpenAICompatibleClient


async def test_basic_completion():
    """Test a simple non-streaming completion"""
    print("=" * 60)
    print("Test 1: Basic Completion (Non-Streaming)")
    print("=" * 60)
    
    client = OpenAICompatibleClient()
    
    messages = [
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": "Say 'Hello World' in one sentence."}
    ]
    
    try:
        result = await client.completions(
            messages=messages,
            model=settings.LLM_MODEL,
            temperature=0.0,
            max_tokens=50
        )
        
        content = result.get("choices", [{}])[0].get("message", {}).get("content", "")
        print(f"✅ SUCCESS: {content}")
        return True
        
    except Exception as e:
        print(f"❌ FAILED: {e}")
        return False


async def test_streaming_completion():
    """Test a streaming completion"""
    print("\n" + "=" * 60)
    print("Test 2: Streaming Completion")
    print("=" * 60)
    
    client = OpenAICompatibleClient()
    
    messages = [
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": "Count from 1 to 5."}
    ]
    
    try:
        print("Streaming response: ", end="", flush=True)
        chunks = []
        async for chunk in client.completions_stream(
            messages=messages,
            model=settings.LLM_MODEL,
            temperature=0.0,
            max_tokens=100
        ):
            print(chunk, end="", flush=True)
            chunks.append(chunk)
        
        print("\n✅ SUCCESS: Received {} chunks".format(len(chunks)))
        return True
        
    except Exception as e:
        print(f"\n❌ FAILED: {e}")
        import traceback
        traceback.print_exc()
        return False


async def test_long_context():
    """Test with a longer context (simulating RAG)"""
    print("\n" + "=" * 60)
    print("Test 3: Long Context (Simulating RAG)")
    print("=" * 60)
    
    client = OpenAICompatibleClient()
    
    # Simulate a RAG prompt with document context
    long_context = "\n".join([
        f"--- Document {i}: sample_doc_{i}.pdf (Page {i}) ---\n"
        f"This is sample text for document {i}. " * 50
        for i in range(1, 4)
    ])
    
    messages = [
        {
            "role": "system",
            "content": f"Answer based on these documents:\n{long_context}"
        },
        {"role": "user", "content": "What documents were provided?"}
    ]
    
    print(f"Context size: {len(long_context)} characters")
    
    try:
        print("Streaming response: ", end="", flush=True)
        chunks = []
        async for chunk in client.completions_stream(
            messages=messages,
            model=settings.LLM_MODEL,
            temperature=0.0,
            max_tokens=200
        ):
            print(chunk, end="", flush=True)
            chunks.append(chunk)
        
        print("\n✅ SUCCESS: Handled long context with {} chunks".format(len(chunks)))
        return True
        
    except Exception as e:
        print(f"\n❌ FAILED: {e}")
        import traceback
        traceback.print_exc()
        return False


async def main():
    print("\n🔧 Chronos AI - LLM Connection Test")
    print(f"API URL: {settings.LLM_API_URL}")
    print(f"Model: {settings.LLM_MODEL}")
    print(f"API Key: {settings.LLM_API_KEY[:20]}..." if len(settings.LLM_API_KEY) > 20 else "API Key: (short)")
    print()
    
    results = []
    
    # Run tests
    results.append(await test_basic_completion())
    results.append(await test_streaming_completion())
    results.append(await test_long_context())
    
    # Summary
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    passed = sum(results)
    total = len(results)
    print(f"Tests passed: {passed}/{total}")
    
    if passed == total:
        print("✅ All tests passed! Your LLM connection is working correctly.")
        return 0
    else:
        print("❌ Some tests failed. Check the errors above.")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
