import asyncio
import os
import sys
import time
import traceback
from dataclasses import asdict
from textwrap import shorten
from typing import AsyncIterator

from dotenv import load_dotenv

from okta.tdi.external.api.routes.v1.chat import ChatRequest, ChatResponse
from okta.tdi.external.common.agent.state import ChatAgentState
from okta.tdi.external.common.http import fetch_json, http_client, stream_json
from okta.tdi.external.common.utils import logger, check_true, filter_none, safe_len, none_if_absent, default_if_absent

log = logger(__name__)


class ApiClient:

    def __init__(self, base_url: str, version: str = "v1"):
        self.base_url = base_url
        self.version = version

    async def wait_chat(self, request: ChatRequest) -> ChatResponse:
        body_json = await fetch_json(f"{self.base_url}/{self.version}/chat/wait", payload=asdict(request))
        return ChatResponse(**body_json)

    async def stream_chat(self, request: ChatRequest) -> AsyncIterator[ChatResponse]:
        async for body_json in stream_json(f"{self.base_url}/{self.version}/chat/stream", payload=asdict(request)):
            yield ChatResponse(**body_json)

    async def chat_state(self, session_id: str) -> dict:
        return await fetch_json(f"{self.base_url}/{self.version}/chat/state?session_id={session_id}")


class ApiClientSession:

    def __init__(self, client: ApiClient):
        self.client = client
        self.session_id = None
        self.identity_ref_id = None

    def __checked_response(self, res: ChatResponse) -> ChatResponse:
        check_true(self.session_id is None or self.session_id == res.session_id, "Session ID mismatch")
        if self.session_id is None:
            self.session_id = res.session_id
        if res.metadata is None:
            self.current_intent = None
            self.identity_ref_id = None
        else:
            self.identity_ref_id = res.metadata.get("identity_ref_id")
        return res

    async def wait_chat(self, message: str, verbose: bool = False) -> ChatResponse:
        res = await self.client.wait_chat(ChatRequest(
            message=message,
            session_id=self.session_id,
            metadata=filter_none({
                "verbose": verbose,
                "identity_ref_id": self.identity_ref_id
            })
        ))
        return self.__checked_response(res)

    async def stream_chat(self, message: str, verbose: bool = False) -> AsyncIterator[ChatResponse]:
        async for res in self.client.stream_chat(ChatRequest(message=message,
                                                             session_id=self.session_id,
                                                             metadata=filter_none({
                                                                 "verbose": verbose,
                                                                 "identity_ref_id": self.identity_ref_id
                                                             }))):
            yield self.__checked_response(res)

    async def chat_state(self) -> dict:
        check_true(self.session_id is not None, "Missing session id")
        return await self.client.chat_state(self.session_id)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        pass


def str_message_dict(msg_dict: dict) -> str:
    return f"{msg_dict['type'].upper()}: {shorten(msg_dict['content'], width=64, placeholder='...')}"

def str_message_metadata(res: ChatResponse) -> str:
    if safe_len(res.metadata) == 0 or safe_len(none_if_absent(res.metadata, "message")) == 0:
        return "[no metadata]"
    if safe_len(none_if_absent(res.metadata["message"], "intent")) == 0:
        return "[no intent]"
    intent = res.metadata["message"]["intent"]
    topic = default_if_absent(intent, "topic", "None")
    follow_up = default_if_absent(intent, "is_follow_up", "None")
    return f"Is Follow Up: {follow_up}, TOPIC: {topic}"

async def cli():
    check_true(len(sys.argv) > 1, "CLI .env config path is required as the first argument")
    load_dotenv(sys.argv[1])
    client = ApiClient(base_url=os.getenv("AGENT_API_URL"))
    cmd = ""
    chat_mode = "stream"
    while cmd != "exit":
        print("Starting new session")
        with ApiClientSession(client) as session:
            while True:
                cmd = input("Enter message or command ('help' for help): ")
                if cmd in ["exit", "new"]:
                    break
                if cmd == "help":
                    print("Commands:")
                    print("- help: shows this help message")
                    print("- new: starts a new session")
                    print("- info: shows current session info")
                    print("- state: shows current session state")
                    print("- exit: exits the CLI")
                elif cmd == "info":
                    print(f"- mode: {chat_mode}")
                    print(f"- session ID: {session.session_id}")
                    print(f"- identity ref ID: {session.identity_ref_id}")
                elif cmd == "wait":
                    chat_mode = "wait"
                    print("Switched to wait chat mode")
                elif cmd == "stream":
                    chat_mode = "stream"
                    print("Switched to stream chat mode")
                elif cmd == "state":
                    if session.session_id is None:
                        print("No session")
                    else:
                        state = await session.chat_state()
                        if "values" not in state:
                            print("No State")
                        else:
                            values = state["values"] if isinstance(state["values"], list) else [state["values"]]
                            for val in values:
                                print(f"{ChatAgentState(**val)}\n")
                elif len(cmd.strip()) > 0:
                    try:
                        if chat_mode == "wait":
                            t = time.time()
                            res = await session.wait_chat(cmd, verbose=True)
                            print(f"\nAgent Response ({int(1000 * (time.time() - t))} ms):"
                                  f"\nMetadata: {str_message_metadata(res)}\n"
                                  f"\n{'\n'.join(res.messages)}")
                            print("\n===========END OF RESPONSE===========\n")
                        else:
                            t = time.time()
                            started = False
                            async for res in session.stream_chat(cmd, verbose=True):
                                if not started:
                                    started = True
                                    print(f"\nAgent Response ({int(1000 * (time.time() - t))} ms):"
                                          f"\nMetadata: {str_message_metadata(res)}\n")
                                print("".join(res.messages), end="")
                            print("\n===========END OF RESPONSE===========\n")
                    except Exception:
                        print(traceback.format_exc())
    if http_client.cache_info().currsize > 0:
        if not http_client().closed:
            log.info("Closing cached http client")
            await http_client().close()


if __name__ == "__main__":
    asyncio.run(cli())
