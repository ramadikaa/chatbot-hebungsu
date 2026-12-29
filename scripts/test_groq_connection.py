
import asyncio

from app.services.ai_service import ai_service


async def main():
    print("Testing Groq AI Service...")
    
    try:
        result = await ai_service.generate_response(
            user_message=(
                "Halo, perkenalkan diri kamu sebagai "
                "asisten virtual travel agent."
            )
        )

        if result["success"]:
            print("\nGROQ CONNECTION SUCCESS")
            print("Model:", "qwen/qwen3.8-27b")
            print("Response:")
            print(result["response"])
        else:
            print("\nGROQ CONNECTION FAILED")
            print("Error:", result["error_code"])

    finally:
        await ai_service.close()


if __name__ == "__main__":
    asyncio.run(main())
