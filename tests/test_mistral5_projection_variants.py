#!/usr/bin/env python3
# sushi-test: tier=live boot=own pack=mistral5 boots=3
"""A local Mistral 5 dual-pack fixture: two served names, one capacity pool, no cross-weight prefix reuse."""
import json
import os
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from lib import sushi_boot as boot


def chat(server, model, text, stream=False):
    body = dict(model=model, messages=[dict(role="user", content=text)], max_tokens=16,
                temperature=0, stream=stream, reasoning_effort="low")
    if stream:
        body["stream_options"] = {"include_usage": True}
    request = urllib.request.Request(server.base + "/v1/chat/completions", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=180) as reply:
        assert reply.headers["X-Sushi-Model"] == model, model
        if stream:
            events = [line[6:].strip() for line in reply if line.startswith(b"data: ")]
            assert events and events[-1] == b"[DONE]", model
            chunks = [json.loads(event) for event in events[:-1]]
            assert all(chunk["model"] == model for chunk in chunks), model
            usage = next(chunk["usage"] for chunk in reversed(chunks) if chunk.get("usage"))
        else:
            data = json.load(reply)
            assert data["model"] == model, data
            usage = data["usage"]
    return usage["prompt_tokens_details"]["cached_tokens"]


def names(server):
    status, listing = boot.request(server.base, "/v1/models")
    assert status == 200, listing
    rows = {row["id"]: row for row in listing["data"] if row["loaded"]}
    primary = "projection-test"
    base = primary + "-base"
    assert set(rows) == {primary, base}, rows.keys()
    for model in rows:
        status, row = boot.request(server.base, "/v1/models/" + urllib.parse.quote(model, safe=""))
        assert status == 200 and row["id"] == model, row
        assert row.get("variant_of") == (primary if model == base else None), row
    return primary, base


def cached_sessions(server):
    status, metrics = boot.request(server.base, "/metrics.json")
    assert status == 200, metrics
    return {row["model"]: row["context_length"] for row in metrics["sessions"] if row["phase"] == "cached"}


def main():
    pack = os.environ.get("MISTRAL5_DUAL_TEST_PACK")
    if not pack or not (Path(pack) / "base" / "consolidated.safetensors.index.json").is_file():
        boot.skip("set MISTRAL5_DUAL_TEST_PACK to a Mistral 5 FAST6-G1 pack with a `base/` variant")
    text = "Read this repeated phrase. " * 750 + "Give the phrase a title."
    common = ("--alias", "projection-test", "--max-resident-models", "1", "--max-concurrent", "2",
              "--ctx-size", "8192", "--no-update-check")
    for tier, flags in (("ram", ("--prefix-cache-mem", "2GB", "--prefix-cache-disk", "off")),
                        ("ssd", ("--prefix-cache-mem", "off", "--prefix-cache-disk", "4GB"))):
        env = boot.private_env("m5-projection-" + tier)
        with boot.Server("m5-projection-" + tier, model=pack, flags=common + flags, env=env) as server:
            server.wait_ready()
            primary, base = names(server)
            assert chat(server, primary, text) == 0, tier
            assert chat(server, base, text) == 0, tier
            with ThreadPoolExecutor(2) as pool:
                results = [pool.submit(chat, server, model, text, True) for model in (primary, base)]
                assert all(result.result() > 0 for result in results), tier
            if tier == "ram":
                assert cached_sessions(server) == {primary: 8192, base: 8192}, cached_sessions(server)
                status, reply = boot.request(server.base, "/v1/unload-model", {"model": primary})
                assert status == 200, reply
                chat(server, base, "The parent is not loaded.")
        if tier == "ssd":
            with boot.Server("m5-projection-restart", model=pack, flags=common + flags, env=env) as server:
                server.wait_ready()
                assert chat(server, primary, text) > 0, "SSD primary restart"
                assert chat(server, base, text) > 0, "SSD base restart"


if __name__ == "__main__":
    main()
