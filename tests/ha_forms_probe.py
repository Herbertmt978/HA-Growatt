"""Open every setup and options form through Home Assistant's own web API.

The other probes call the flow manager directly, which never converts a form
for the browser. Run in a Home Assistant Core image with /repo mounted
read-only and an empty, writable /config. Never point it at a live HA config.
"""

import asyncio
import json
import socket
from pathlib import Path

from aiohttp import ClientSession
from homeassistant import bootstrap, loader
from homeassistant.auth.const import GROUP_ID_ADMIN
from homeassistant.core import HomeAssistant

FLOW = "/api/config/config_entries/flow"
OPTIONS = "/api/config/config_entries/options/flow"
GATEWAY = {"host": "127.0.0.1", "port": 1, "identity": "FORM_TEST"}
REJECTED = (
    ({"host": "http://gateway/"}, "host", "invalid_gateway_host"),
    ({"host": "/tmp/tty", "transport": "serial"}, "host", "invalid_serial_path"),
    ({"identity": "not valid"}, "identity", "invalid_identity"),
    ({"fast_power_interval": 2}, "fast_power_interval", "invalid_fast_power_interval"),
    ({"investigation_start": 65535}, "investigation_count", "invalid_investigation_range"),
)


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


async def main():
    port = free_port()
    hass = HomeAssistant("/config")
    loader.async_setup(hass)
    hass.config.skip_pip = True
    assert await bootstrap.async_from_config_dict(
        {"http": {"server_host": "127.0.0.1", "server_port": port}, "config": {}, "sun": {}}, hass
    )
    await hass.async_start()
    user = await hass.auth.async_create_user("Forms probe", group_ids=[GROUP_ID_ADMIN])
    refresh = await hass.auth.async_create_refresh_token(user, "http://127.0.0.1/")
    headers = {"Authorization": f"Bearer {hass.auth.async_create_access_token(refresh)}"}
    drawn, failures = [], []

    async with ClientSession(f"http://127.0.0.1:{port}", headers=headers) as session:

        async def post(url, data):
            async with session.post(url, json=data) as response:
                text = await response.text()
                return response.status, json.loads(text) if response.ok else text[:200]

        async def form(name, url, data):
            status, result = await post(url, data)
            if status == 200 and result["type"] == "form" and result["data_schema"]:
                drawn.append(name)
                return result
            failures.append(f"{name}: {status} {result}")
            return None

        async def start(url, handler, *choices):
            status, result = await post(url, {"handler": handler})
            assert status == 200, result
            for choice in choices[:-1]:
                status, result = await post(f"{url}/{result['flow_id']}", {"next_step_id": choice})
                assert status == 200, result
            if not choices:
                return result
            return await form(
                choices[-1], f"{url}/{result['flow_id']}", {"next_step_id": choices[-1]}
            )

        async def entry(result, data):
            status, result = await post(f"{FLOW}/{result['flow_id']}", data)
            assert status == 200 and result["type"] == "create_entry", (status, result)
            await hass.async_block_till_done()
            return result["result"]["entry_id"]

        shine_port = free_port()
        setup = await start(FLOW, "ha_growatt", "direct")
        shine = await entry(setup, {"port": shine_port, "forward_cloud": False})
        cases = json.loads(
            await asyncio.to_thread(Path("/repo/tests/fixtures/telemetry_cases.json").read_text)
        )
        wire = next(
            case["wire"]
            for case in cases
            if case["profile"] == "classic-6" and not case["include_all"]
        )
        _reader, writer = await asyncio.open_connection("127.0.0.1", shine_port)
        writer.write(bytes.fromhex(wire))
        await writer.drain()
        receiver = hass.config_entries.async_get_entry(shine).runtime_data.receiver
        for _ in range(100):
            if receiver.snapshots:
                break
            await asyncio.sleep(0.1)
        await start(OPTIONS, shine, "receiver")
        for output in ("http_output", "pvoutput_output", "influx_output", "mqtt_output"):
            await start(OPTIONS, shine, "outputs", output)
        if inverter := await start(OPTIONS, shine, "inverter"):
            await form(
                "inverter_model",
                f"{OPTIONS}/{inverter['flow_id']}",
                {"identity": next(iter(receiver.snapshots))},
            )
        writer.close()
        await writer.wait_closed()

        if setup := await start(FLOW, "ha_growatt", "modbus"):
            for change, field, error in REJECTED:
                result = await form(
                    f"modbus {error}", f"{FLOW}/{setup['flow_id']}", GATEWAY | change
                )
                if result and result["errors"] != {field: error}:
                    failures.append(f"modbus {error}: {result['errors']}")
            gateway = await entry(setup, GATEWAY)
            options = await start(OPTIONS, gateway)
            if options["type"] == "form" and options["data_schema"]:
                drawn.append("modbus_options")
            result = await form(
                "modbus_options invalid_fast_power_interval",
                f"{OPTIONS}/{options['flow_id']}",
                {"host": GATEWAY["host"], "fast_power_interval": 2},
            )
            if result and result["errors"] != {
                "fast_power_interval": "invalid_fast_power_interval"
            }:
                failures.append(f"modbus_options: {result['errors']}")
            status, result = await post(
                f"{OPTIONS}/{options['flow_id']}", {"host": GATEWAY["host"], "interval": 45}
            )
            if status != 200 or result["type"] != "create_entry":
                failures.append(f"modbus_options save: {status} {result}")
    await hass.async_stop()
    print(f"Drawn: {', '.join(drawn)}")
    assert not failures, "\n".join(failures)
    print(f"{len(drawn)} forms opened through the web API: passed")


if __name__ == "__main__":
    asyncio.run(main())
