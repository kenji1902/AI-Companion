import os
import sys
import asyncio
import uvicorn
from dotenv import load_dotenv

# Windows requires ProactorEventLoop for asyncio subprocess support.
# Set it at module level so uvicorn worker processes inherit the policy.
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

load_dotenv()

from ai_companion import create_app

app = create_app()

if __name__ == "__main__":
    host = os.getenv("FLASK_HOST", "0.0.0.0")
    port = int(os.getenv("FLASK_PORT", 5000))
    debug = os.getenv("FLASK_DEBUG", "true").lower() == "true"
    uvicorn.run(
        "ai_companion:create_app",
        host=host,
        port=port,
        reload=debug,
        factory=True,
    )

