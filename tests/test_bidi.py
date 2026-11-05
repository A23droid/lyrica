
import asyncio
import json
import websockets


async def main():
    uri = "ws://127.0.0.1:9222/session"

    async with websockets.connect(uri) as ws:

        async def command(command_id, method, params):
            await ws.send(json.dumps({
                "id": command_id,
                "method": method,
                "params": params
            }))

            while True:
                response = json.loads(await ws.recv())
                if response.get("id") == command_id:
                    return response

        try:
            session = await command(
                1, "session.new",
                {"capabilities": {"alwaysMatch": {}}}
            )

            if session.get("type") != "success":
                print(session)
                return

            print("BiDi connected.")

            tree = await command(
                2, "browsingContext.getTree", {}
            )

            context = tree["result"]["contexts"][0]["context"]

            # Navigate to YouTube Music.
            navigation = await command(
                3,
                "browsingContext.navigate",
                {
                    "context": context,
                    "url": "https://music.youtube.com",
                    "wait": "complete"
                }
            )

            print("Navigation:", json.dumps(navigation, indent=2))

        finally:
            try:
                await command(4, "session.end", {})
                print("BiDi session closed.")
            except Exception:
                pass


if __name__ == "__main__":
    asyncio.run(main())
